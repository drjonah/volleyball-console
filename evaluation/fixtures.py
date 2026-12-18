"""Generate tiny silent recordings, independently specified labels and flawed results."""

import argparse
import hashlib
import json
import subprocess
from copy import deepcopy
from pathlib import Path


def render(path, variant):
    # Draw two players crossing, a ball reversing at the net, then a camera cut.
    # Drop selected frames without renumbering PTS to exercise variable timing.
    frames = bytearray()
    for frame in range(120):
        background = (30 + 30 * variant, 90, 110) if frame < 55 + 3 * variant else (120, 70, 20)
        image = bytearray(bytes(background) * (160 * 90))

        def rect(x, y, w, h, color):
            for line in range(y, y + h):
                offset = (line * 160 + x) * 3
                image[offset:offset + w * 3] = bytes(color) * w

        rect(79, 0, 2, 90, (220, 220, 220))
        t = frame % 60
        drift = variant * 6
        if 10 <= t < 50:
            rect(10 + t + drift, 51, 8, 20, (225, 90, 80))
            rect(70 - t + drift, 57, 8, 20, (70, 120, 240))
            if not 23 <= t <= 26:
                rect(77 + (6 * variant - 3) * abs(t - 30), 21 + abs(t - 30), 6, 6, (255, 225, 20))
        frames.extend(image)

    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", "160x90", "-r", "10", "-i", "-", "-an", "-vf", r"select=not(eq(mod(n\,10)\,7))",
        "-fps_mode", "vfr", "-c:v", "libx264", "-bf", "0", "-threads", "1", "-pix_fmt", "yuv420p", path,
    ], input=frames, check=True)


def labels(variant=0):
    tracks = []
    for t in (15, 25, 30, 35, 45):
        for actor, x, y in (("red", 14 + t, 71), ("blue", 74 - t, 77)):
            x += variant * 6
            tracks.append(dict(time_us=t * 100_000, rally_id="r1", kind="player",
                               id=actor, state="observed", xy=[x, y], court_m=[x / 10, y / 10]))
        ball = dict(time_us=t * 100_000, rally_id="r1", kind="ball", id="b")
        if t == 25:
            ball.update(state="missing")
        else:
            d = abs(t - 30)
            ball.update(state="observed", xy=[80 + (6 * variant - 3) * d, 24 + d], diameter_px=6)
        tracks.append(ball)
    return {
        "verification": "Synthetic positions from the drawing geometry.",
        "cuts_us": [5_500_000 + 300_000 * variant],
        "rallies": [
            dict(id="r1", start_us=1_000_000, end_us=5_000_000, result="A"),
            dict(id="r2", start_us=7_000_000, end_us=11_000_000, result="unresolved"),
        ],
        "events": [
            dict(time_us=1_000_000, action="serve", team="A", actor="red"),
            dict(time_us=3_000_000, action="net"),
            dict(time_us=7_000_000, action="serve", team="B"),
            dict(time_us=9_000_000, action="net"),
        ],
        "tracks": tracks,
    }


def flawed(truth):
    pred = deepcopy(truth)
    pred["rallies"][0]["result"] = "unresolved"
    pred["rallies"].append(pred["rallies"][1] | {"id": "duplicate"})
    pred["events"].pop()
    pred["events"].append(pred["events"][0] | {"time_us": 1_050_000})
    pred["events"][1].update(time_us=3_080_000, action="block")
    for sample in pred["tracks"]:
        if sample["kind"] == "player" and sample["time_us"] > 3_000_000:
            sample["id"] = {"red": "blue", "blue": "red"}[sample["id"]]
        if sample["state"] == "missing":
            sample.update(state="observed", xy=[60, 20])
        elif sample["kind"] == "ball" and sample["time_us"] == 4_500_000:
            sample["xy"][0] += 12
    return pred


def generate(directory):
    directory.mkdir(parents=True, exist_ok=True)

    def save(name, value):
        with (directory / name).open("x", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2)
            stream.write("\n")

    clips = []
    for i, split in enumerate(("development", "held-out")):
        key = f"clip{i}"
        path = directory / f"{key}.mp4"
        render(path, i)
        save(f"{key}.json", labels(i))
        clips.append(dict(id=key, split=split, group=key, revision="synthetic-1",
                          sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                          start_us=0, end_us=12_000_000, labels=f"{key}.json"))
    save("manifest.json", {"clips": clips})
    save("predictions.json", {"run": {"model": "deliberate-errors", "config": "1",
                                      "stage": "automatic"},
                              "clips": {"clip0": flawed(labels())}})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    generate(parser.parse_args().directory)
