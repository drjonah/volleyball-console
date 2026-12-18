"""Exercise the same local FFmpeg executables as the application."""

import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from console.media import MediaError, frame_times, inspect_media, make_proxy, proxy_limit


def decoded_times(path):
    data = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "frame=pts_time", "-of", "json", path,
    ])
    return [round(float(frame["pts_time"]) * 1_000_000) for frame in json.loads(data)["frames"]]


class MediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        cls.recording = cls.root / "Set 1.mp4"
        cls.proxy_source = cls.root / "variable.mkv"
        ffmpeg = ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi",
                  "-i", "testsrc2=size=192x108:rate=24:duration=2"]
        subprocess.run([*ffmpeg, "-threads", "2", "-c:v", "libx264", cls.recording], check=True)
        subprocess.run([
            *ffmpeg, "-itsoffset", "0.25", "-f", "lavfi", "-i", "sine=d=1.75",
            "-vf", "select='not(eq(mod(n,5),3))'", "-fps_mode", "passthrough",
            "-threads", "2", "-c:v", "ffv1", "-c:a", "pcm_s16le", cls.proxy_source,
        ], check=True)

    def test_silent_read_only(self):
        self.recording.chmod(0o444)
        expected = hashlib.sha256(self.recording.read_bytes()).hexdigest()
        info = inspect_media(self.recording)
        self.assertEqual(info["fingerprint"], expected)
        self.assertEqual(info["duration_us"], 2_000_000)
        self.assertEqual(info["fps"], 24)
        self.assertTrue(info["native"])
        self.assertIsNone(info["audio_codec"])
        self.assertEqual(info["size"], self.recording.stat().st_size)
        self.assertEqual(info["mtime_ns"], self.recording.stat().st_mtime_ns)
        self.assertIn("time_base", info["streams"][0])
        self.assertEqual(info["streams"][0]["start_pts"], 0)

    def test_display_rotation(self):
        upright = self.root / "portrait.mp4"
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-display_rotation:v:0", "90",
            "-i", self.recording, "-c", "copy", upright,
        ], check=True)
        info = inspect_media(upright)
        self.assertEqual((info["width"], info["height"], info["rotation"]), (108, 192, 90))

    def test_reject_bad_file_and_disguised_playlist(self):
        bad = self.root / "bad.mp4"
        playlist = self.root / "playlist.mp4"
        bad.write_bytes(b"not a video")
        playlist.write_text("ffconcat version 1.0\nfile variable.mkv\n")
        for path in (self.root, self.root / "missing", bad, playlist):
            with self.subTest(path=path), self.assertRaises(MediaError) as error:
                inspect_media(path)
            self.assertNotIn(str(self.root), str(error.exception))

    def test_proxy_preserves_variable_frame_clock_and_audio_offset(self):
        info = inspect_media(self.proxy_source)
        self.assertFalse(info["native"])
        proxy = self.root / "copy.mp4"
        progress = []
        make_proxy(self.proxy_source, proxy, info["duration_us"], lambda: False, progress.append)
        self.assertEqual(progress[-1], 1)
        self.assertTrue(all(0 <= p <= 1 for p in progress))
        self.assertLessEqual(proxy.stat().st_size, proxy_limit(info["duration_us"]))
        result = inspect_media(proxy)
        self.assertTrue(result["native"])
        self.assertEqual(result["audio_codec"], "aac")
        # AAC adds up to a packet of encoder delay.
        self.assertAlmostEqual(float(result["streams"][1]["start_time"]), .25, delta=.025)
        self.assertEqual(decoded_times(proxy), decoded_times(self.proxy_source))

    def test_frame_step_accounts_for_variable_intervals(self):
        expected = decoded_times(self.proxy_source)
        self.assertGreater(max(b - a for a, b in zip(expected, expected[1:])), 80_000)
        self.assertEqual(frame_times(self.proxy_source, 1_000_000), expected)
        self.assertEqual(frame_times(self.proxy_source, 0)[:2], expected[:2])
        self.assertEqual(frame_times(self.proxy_source, 2_000_000)[-2:], expected[-2:])

    def test_seek_across_keyframe_in_shifted_b_frame_source(self):
        shifted = self.root / "shifted.mp4"
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi",
            "-i", "testsrc2=size=128x96:rate=24:duration=8",
            "-threads", "2", "-c:v", "libx264", "-bf", "3", "-g", "24",
            "-output_ts_offset", "4", shifted,
        ], check=True)
        frames = decoded_times(shifted)
        self.assertEqual(frames[0], 4_000_000)
        self.assertEqual(frame_times(shifted, 5_000_000),
                         [t - frames[0] for t in frames if 8_000_000 <= t <= 10_000_000])

    def test_step_across_long_variable_frame_hold(self):
        held = self.root / "held.mp4"
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi",
            "-i", "testsrc2=size=128x96:rate=20:duration=5",
            "-vf", "select='not(between(t,2,4))'", "-fps_mode", "passthrough",
            "-threads", "2", "-c:v", "libx264", held,
        ], check=True)
        window = frame_times(held, 3_000_000)
        self.assertEqual(max(t for t in window if t < 3_000_000), 1_950_000)
        self.assertEqual(min(t for t in window if t > 3_000_000), 4_050_000)

    @patch("console.media.shutil.disk_usage", return_value=Mock(free=0))
    def test_disk_preflight(self, _):
        path = self.root / "full.mp4"
        with self.assertRaisesRegex(MediaError, "disk space"):
            make_proxy(self.recording, path, 2_000_000, lambda: False, self.fail)
        self.assertFalse(path.exists())

    def test_cancel_running_encoder(self):
        cancelled = Mock(side_effect=[False, True])
        with self.assertRaises(InterruptedError):
            make_proxy(self.recording, self.root / "cancel.mp4", 2_000_000, cancelled, self.fail)

    @patch("console.media.proxy_limit", return_value=4096)
    def test_reject_truncated_proxy(self, _):
        progress = []
        with self.assertRaises(MediaError):
            make_proxy(self.recording, self.root / "short.mp4", 2_000_000,
                       lambda: False, progress.append)
        self.assertNotIn(1.0, progress)

    def test_refuse_to_overwrite(self):
        path = self.root / "existing.mp4"
        path.write_bytes(b"existing")
        with self.assertRaises(MediaError):
            make_proxy(self.recording, path, 2_000_000, lambda: False, self.fail)
        self.assertEqual(path.read_bytes(), b"existing")
