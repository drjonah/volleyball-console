"""Local recording inspection and bounded H.264 playback copies."""

import hashlib
import json
import os
import select
import shutil
import stat
import subprocess
from bisect import bisect_left
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path


class MediaError(Exception):
    """Safe to show to the user. Never include a path or subprocess output."""


def _input(path: Path) -> list[str]:
    # Restrict the actual demuxer, not just the file extension. In particular,
    # don't let FFmpeg follow a playlist, concat script or network reference.
    return [
        "-protocol_whitelist", "file",
        "-format_whitelist", "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi",
        "-threads", "2", "-i", str(path.absolute()),
    ]


def _run(command: list[str]) -> bytes:
    try:
        return subprocess.run(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, check=True, timeout=30,
        ).stdout
    except FileNotFoundError:
        raise MediaError("Install FFmpeg with ffprobe to read recordings.") from None
    except (OSError, subprocess.SubprocessError):
        raise MediaError("Cannot read this video. Check its format and file integrity.") from None


def _probe(path: Path) -> dict:
    raw = _run([
        "ffprobe", "-v", "error", "-of", "json", "-show_entries",
        "format=format_name,start_time,duration:"
        "stream=index,codec_type,codec_name,width,height,pix_fmt,sample_aspect_ratio,"
        "time_base,start_pts,start_time,duration_ts,duration,avg_frame_rate,r_frame_rate:"
        "stream_disposition=attached_pic:stream_side_data=rotation",
        *_input(path),
    ])
    try:
        info = json.loads(raw)
        streams = info["streams"]
        fmt = info["format"]
        video = next(s for s in streams if s["codec_type"] == "video"
                     and not s["disposition"]["attached_pic"])
        audio = next((s["codec_name"] for s in streams if s["codec_type"] == "audio"), None)
        duration = round(Fraction(fmt["duration"]) * 1_000_000)
        rotation = next((d["rotation"] for d in video.get("side_data_list", [])
                         if "rotation" in d), 0) % 360
        width, height = video["width"], video["height"]
        if rotation in (90, 270):
            width, height = height, width
        fps = video.get("avg_frame_rate", "0/0")
        if fps in ("0/0", "0/1"):
            fps = video["r_frame_rate"]
        fps = float(Fraction(fps))
        if min(width, height, duration, fps) <= 0 or duration >= 2**63:
            raise ValueError
        native = (
            "mp4" in fmt["format_name"].split(",")
            and video["codec_name"] == "h264"
            and video.get("pix_fmt") in ("yuv420p", "yuvj420p")
            and audio in (None, "aac")
        )
        return {
            "start_us": round(Fraction(fmt.get("start_time", "0")) * 1_000_000),
            "duration_us": duration, "width": width, "height": height,
            "rotation": rotation, "fps": fps, "video_codec": video["codec_name"],
            "audio_codec": audio, "native": native, "streams": streams,
        }
    except (KeyError, ValueError, ArithmeticError, StopIteration):
        raise MediaError("Select a video recording with a known duration and frame rate.") from None


def _window(path: Path, origin: int, start: int, end: int) -> list[int]:
    # ffprobe seeks to an earlier keyframe. Specify an absolute end (not a
    # duration from that keyframe) and read ahead to drain reordered B-frames.
    raw = _run([
        "ffprobe", "-v", "error", "-of", "json", "-select_streams", "V:0",
        "-read_intervals", f"{origin + start}us%{origin + end + 1_000_000}us",
        "-show_entries", "frame=best_effort_timestamp_time", *_input(path),
    ])
    frames = json.loads(raw)["frames"]
    times = {round(Fraction(f["best_effort_timestamp_time"]) * 1_000_000) - origin
             for f in frames if "best_effort_timestamp_time" in f}
    return sorted(t for t in times if start <= t <= end)


def frame_times(path: Path, at_us: int) -> list[int]:
    """Presented frame starts around a playback position, relative to the A/V origin."""
    media = _probe(path)
    duration = media["duration_us"]
    if not 0 <= at_us <= duration:
        raise MediaError("Frame request is outside the recording.")

    # A long VFR hold can put a neighboring frame outside the usual second.
    for radius in (1_000_000, 8_000_000):
        start, end = max(0, at_us - radius), min(duration, at_us + radius)
        window = _window(path, media["start_us"], start, end)
        if window and (not start or window[0] < at_us) and (end == duration or window[-1] > at_us):
            break
    if not window:
        raise MediaError("No timed video frames found near this position.")
    index = bisect_left(window, at_us)
    return window[max(0, index - 64):index + 65]


def _decode(path: Path, seconds: float) -> None:
    _run([
        "ffmpeg", "-v", "error", "-nostdin", "-xerror", "-abort_on", "empty_output",
        "-ss", f"{seconds:.6f}", *_input(path), "-map", "0:V:0", "-frames:v", "1",
        "-f", "null", "-",
    ])


def inspect_media(path: Path) -> dict:
    """Verify a stable local file and retain stream clocks for later frame indexing."""
    try:
        before = path.stat()
        if not stat.S_ISREG(before.st_mode):
            raise MediaError("Choose a local video file.")
        media = _probe(path)
        _decode(path, 0)
        if media["duration_us"] > 1_000_000:
            _decode(path, media["duration_us"] / 1_000_000 - 1)
        with path.open("rb") as stream:
            fingerprint = hashlib.file_digest(stream, "sha256").hexdigest()
        after = path.stat()
        if (not os.path.samestat(before, after) or before.st_size != after.st_size
                or before.st_mtime_ns != after.st_mtime_ns):
            raise MediaError("The recording changed during import. Try again.")
        return dict(media, fingerprint=fingerprint, size=after.st_size, mtime_ns=after.st_mtime_ns)
    except OSError:
        raise MediaError("Recording unavailable. Check the file and its read permissions.") from None


def proxy_limit(duration_us: int) -> int:
    """4 Mbit/s including container overhead, plus space for headers and bursts."""
    return duration_us // 2 + 8 * 1024 * 1024


def _encode(command, duration_us, cancelled, progress):
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as process:
        pending = b""
        try:
            while True:
                if cancelled():
                    raise InterruptedError
                # Continue to honor cancellation when the encoder is silent.
                if not select.select([process.stdout], [], [], 0.25)[0]:
                    continue
                chunk = os.read(process.stdout.fileno(), 8192)
                if not chunk:
                    break
                *lines, pending = (pending + chunk).split(b"\n")
                for line in lines:
                    field, _, value = line.partition(b"=")
                    if field == b"out_time_us" and value.isdigit():
                        progress(min(0.99, int(value) / duration_us))
            if process.wait():
                raise MediaError("Playback conversion failed. Check FFmpeg with libx264 and free disk space.")
        finally:
            if process.poll() is None:
                process.kill()


def make_proxy(source: Path, output: Path, duration_us: int,
               cancelled: Callable[[], bool], progress: Callable[[float], None]) -> None:
    """Write to a fresh temporary MP4. Caller owns publication and cleanup."""
    if cancelled():
        raise InterruptedError
    limit = proxy_limit(duration_us)
    try:
        if shutil.disk_usage(output.parent).free < limit:
            raise MediaError("Not enough free disk space for the playback copy.")
        # Do not resample to a nominal frame rate. Both streams share one
        # playback origin, so a source timestamp also locates its proxy frame.
        _encode([
            "ffmpeg", "-v", "error", "-nostdin", "-n", "-xerror", "-abort_on", "empty_output",
            "-progress", "pipe:1", "-filter_threads", "2",
            "-copyts", "-start_at_zero", *_input(source),
            "-map", "0:V:0", "-map", "0:a:0?", "-map_metadata", "-1", "-map_chapters", "-1",
            "-vf", "scale='min(1280,iw)':'min(720,ih)':"
                   "force_original_aspect_ratio=decrease:force_divisible_by=2",
            "-fps_mode", "passthrough", "-enc_time_base:v", "filter",
            "-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-crf", "22", "-maxrate", "3200k", "-bufsize", "6400k",
            "-c:a", "aac", "-ac", "2", "-b:a", "128k", "-fs", str(limit), str(output.absolute()),
        ], duration_us, cancelled, progress)
        if cancelled():
            raise InterruptedError
        proxy = _probe(output)
        # -fs can stop early with a successful exit and file finalization
        # can exceed its target. Never publish either incomplete result.
        if (output.stat().st_size > limit or not proxy["native"]
                or abs(proxy["duration_us"] - duration_us) > 100_000):
            raise MediaError("Playback copy exceeded its size limit or failed validation.")
        _decode(output, max(0, duration_us / 1_000_000 - 1))
        progress(1.0)
    except InterruptedError:
        raise
    except OSError:
        raise MediaError("Cannot create playback copy. Check FFmpeg and storage permissions.") from None
