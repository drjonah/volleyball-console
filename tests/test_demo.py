import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from console.demo import create_demo, reference


class DemoTests(unittest.TestCase):
    def test_reference_tracks(self):
        data = reference()
        self.assertEqual((data["width"], data["height"]), (960, 540))
        frames = data["frames"]
        self.assertEqual(len(frames), 288)
        for i, frame in enumerate(frames):
            self.assertEqual(frame["time_us"], round(i * 1_000_000 / 24))
            self.assertEqual(frame["ball"]["state"], "observed")
            self.assertEqual([p["id"] for p in frame["players"]], list("123456ABCDEF"))
            for sample in [frame["ball"], *frame["players"]]:
                self.assertTrue(0 <= sample["x"] < 960 and 0 <= sample["y"] < 540)
                self.assertTrue(0 <= sample["court_x"] <= 9)

        # Both the ball and the server start behind the end line.
        ball = frames[0]["ball"]
        server = frames[0]["players"][0]
        self.assertAlmostEqual(ball["court_x"], 2.8)
        self.assertAlmostEqual(ball["court_y"], -0.6)
        self.assertAlmostEqual(server["court_y"], -1.11)
        self.assertLess(ball["y"], server["y"])

    def test_silent_seekable_rally(self):
        with tempfile.TemporaryDirectory() as directory:
            clip = Path(directory) / "Practice rally.mp4"
            create_demo(clip)
            probe = subprocess.check_output([
                "ffprobe", "-v", "error", "-count_frames", "-show_streams",
                "-of", "json", clip,
            ])
            video, = json.loads(probe)["streams"]
            self.assertEqual(video["codec_name"], "h264")
            self.assertEqual(video["pix_fmt"], "yuv420p")
            self.assertEqual((video["width"], video["height"]), (960, 540))
            self.assertEqual(video["nb_read_frames"], "288")
            self.assertEqual(float(video["duration"]), 12)

            def frame(t):
                pixels = subprocess.check_output([
                    "ffmpeg", "-v", "error", "-ss", str(t), "-i", clip,
                    "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
                ])
                self.assertEqual(len(pixels), 960 * 540 * 3)
                return pixels

            self.assertNotEqual(frame(0.8), frame(11.9))
            # Verify the reference centres against decoded pixels on both
            # sides of the net, using seeks that land on exact frame times.
            frames = reference()["frames"]
            for t in (0, 2, 5.5, 9):
                image = Image.frombytes("RGB", (960, 540), frame(t))
                ball = frames[int(t * 24)]["ball"]
                x, y = round(ball["x"]), round(ball["y"])
                patch = image.crop((x - 6, y - 6, x + 6, y + 6))
                yellow = sum(r > 190 and g > 160 and b < 100 for r, g, b in patch.get_flattened_data())
                self.assertGreater(yellow, 50)
