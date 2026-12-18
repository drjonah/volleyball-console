"""Run from the project root with python3 -m unittest discover -s evaluation."""

import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from evaluation.fixtures import generate, labels
from evaluation.score import load, match, score, validate_manifest


class EvaluationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.root = Path(directory.name)
        generate(cls.root)
        cls.manifest = cls.root / "manifest.json"

    def evaluate(self, predictions):
        path = self.root / "saved.json"
        path.write_text(json.dumps({"clips": predictions}), encoding="utf-8")
        return score(self.manifest, path, "development")

    def test_generated_media(self):
        for clip in load(self.manifest)["clips"]:
            path = self.root / (clip["id"] + ".mp4")
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), clip["sha256"])
            probe = json.loads(subprocess.check_output([
                "ffprobe", "-v", "error", "-of", "json", "-show_entries",
                "stream=codec_type:frame=pts_time", path,
            ]))
            self.assertEqual([s["codec_type"] for s in probe["streams"]], ["video"])
            times = [round(float(f["pts_time"]) * 1_000_000) for f in probe["frames"]]
            self.assertEqual(len(times), 108)
            self.assertEqual({b - a for a, b in zip(times, times[1:])}, {100_000, 200_000})
            truth = load(self.root / clip["labels"])
            for sample in truth["events"] + truth["tracks"]:
                self.assertIn(sample["time_us"], times)

    def test_deliberate_errors(self):
        result = score(self.manifest, self.root / "predictions.json", "development")
        self.assertEqual(result["rallies"]["precision"], 0.666667)
        self.assertEqual(result["events"]["precision"], 0.75)
        self.assertEqual(result["events"]["recall"], 0.75)
        self.assertEqual(result["events"]["action_correct"], 2)
        self.assertEqual(result["events"]["absolute_error_us"], 80_000)
        self.assertEqual(result["players"]["id_switches"], 2)
        self.assertEqual(result["players"]["switch_free_rate"], 0)
        self.assertEqual(result["ball"]["occluded_with_track"], 1)
        self.assertEqual(result["ball"]["accuracy"], 0.75)
        self.assertEqual(result["points"]["coverage"], 0)
        self.assertEqual(result["points"]["abstentions"], 1)
        self.assertIsNone(result["points"]["accuracy"])

    def test_perfect_and_blank(self):
        perfect = self.evaluate({"clip0": labels()})
        blank = self.evaluate({})
        for k in ("rallies", "events", "players"):
            self.assertEqual(perfect[k]["precision"], 1)
            self.assertEqual(perfect[k]["recall"], 1)
            self.assertIsNone(blank[k]["precision"])
            self.assertEqual(blank[k]["recall"], 0)
        self.assertEqual(perfect["points"]["coverage"], 1)
        self.assertEqual(perfect["points"]["unscorable"], 1)
        self.assertEqual(perfect["players"]["id_switches"], 0)
        self.assertEqual(perfect["players"]["switch_free_rate"], 1)
        self.assertIsNone(blank["players"]["switch_free_rate"])
        self.assertEqual(blank["ball"]["missed"], 4)
        self.assertEqual(blank["ball"]["accuracy"], 0)
        self.assertEqual(blank["points"]["coverage"], 0)

    def test_tolerance_boundaries(self):
        predictions = labels()
        predictions["events"][0]["time_us"] += 100_000
        predictions["events"][1]["time_us"] += 100_001
        predictions["rallies"][0]["end_us"] += 1_000_001
        predictions["rallies"][1]["start_us"] -= 1_000_000
        result = self.evaluate({"clip0": predictions})
        self.assertEqual(result["events"]["matched"], 3)
        self.assertEqual(result["rallies"]["matched"], 1)
        self.assertEqual(result["points"]["abstentions"], 1)

    def test_ambiguous_matches(self):
        pairs = match([1, 2, 3], [0, 1, 2], lambda a, b: abs(a - b), 1)
        self.assertEqual(sorted(pairs), [(1, 0), (2, 1), (3, 2)])

    def test_anonymous_ids_across_gaps(self):
        pred = labels()
        for sample in pred["tracks"]:
            if sample["kind"] == "player":
                sample["id"] += "-anonymous"
                if sample["time_us"] == 3_000_000:
                    sample.pop("xy")
                    sample.pop("court_m")
                    sample["state"] = "missing"
        stats = self.evaluate({"clip0": pred})["players"]
        self.assertEqual(stats["id_switches"], 0)
        self.assertEqual(stats["recall"], 0.8)

    def test_held_out_results(self):
        path = self.root / "held-out.json"
        path.write_text(json.dumps({"clips": {"clip1": labels(1)}}), encoding="utf-8")
        result = score(self.manifest, path, "held-out")
        self.assertEqual(result["clip_count"], 1)
        self.assertEqual(result["ball"]["accuracy"], 1)

    def test_reject_leakage(self):
        first, other = load(self.manifest)["clips"]
        for changes in ({"sha256": first["sha256"]}, {"group": first["group"]}):
            with self.assertRaisesRegex(ValueError, "across splits"):
                validate_manifest([first, other | changes])
        validate_manifest([first, other | dict(sha256=first["sha256"],
                                               start_us=first["end_us"], end_us=24_000_000)])
        with self.assertRaisesRegex(ValueError, "outside"):
            self.evaluate({"clip1": labels()})

    def test_reject_bad_timestamp_and_missing_sample_with_position(self):
        pred = labels()
        pred["events"][0]["time_us"] = 12_000_000
        with self.assertRaisesRegex(ValueError, "timestamp"):
            self.evaluate({"clip0": pred})
        pred = labels()
        pred["tracks"][0]["state"] = "missing"
        with self.assertRaisesRegex(ValueError, "coordinates"):
            self.evaluate({"clip0": pred})
