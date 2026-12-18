import subprocess
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from console.jobs import Jobs
from console.library import Library
from console.media import MediaError, inspect_media


class JobTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.data = Path(directory.name)
        self.library = Library(self.data)
        self.info = {"duration_us": 500_000, "fingerprint": "a" * 64}
        self.jobs = Jobs(self.data, self.library.connect, lambda key: (self.data / key, self.info))
        self.jobs.start()
        self.addCleanup(self.jobs.stop)

    def wait_status(self, job_id, status):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            job = self.jobs.get(job_id)
            if job["status"] == status:
                return job
            time.sleep(0.01)
        self.fail(f"Expected {status}, got {self.jobs.get(job_id)}")

    def test_real_copy_survives_restart_and_cache_loss_allows_retry(self):
        original = self.data / "recording.avi"
        subprocess.run([
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=160x90:d=0.5:r=24",
            "-c:v", "mpeg4", str(original),
        ], check=True)
        media_id = self.library.register(original)
        self.jobs.resolve = self.library.resolve
        job = self.jobs.submit(media_id)
        result = self.wait_status(job["id"], "complete")
        self.assertEqual(result["progress"], 1)
        self.jobs.stop()
        self.jobs.start()
        self.assertEqual(self.jobs.submit(media_id), result)
        copy = self.jobs.artifact(media_id)
        self.assertTrue(inspect_media(copy)["native"])
        copy.write_bytes(b"truncated")
        self.assertIsNone(self.jobs.artifact(media_id))
        self.assertEqual(self.jobs.latest(media_id)["status"], "failed")
        retry = self.jobs.submit(media_id)
        self.assertNotEqual(retry["id"], job["id"])
        self.wait_status(retry["id"], "complete")
        self.assertEqual(self.jobs.cancel(retry["id"])["status"], "complete")

    def test_concurrent_submit_and_cancel(self):
        started, release = threading.Event(), threading.Event()

        def encode(source, output, duration, cancelled, progress):
            output.write_bytes(b"partial")
            progress(0.5)
            started.set()
            release.wait(5)
            # Even an encoder that finishes after cancellation cannot publish.
            progress(1)

        with patch("console.jobs.make_proxy", side_effect=encode) as proxy:
            try:
                with ThreadPoolExecutor(max_workers=5) as pool:
                    submitted = list(pool.map(self.jobs.submit, ["a"] * 8))
                self.assertEqual(len({job["id"] for job in submitted}), 1)
                self.assertTrue(started.wait(3))
                self.assertEqual(self.jobs.latest("a")["progress"], 0.5)
                self.assertIsNone(self.jobs.artifact("a"))
                second = self.jobs.submit("b")
                self.assertEqual(second["status"], "queued")
                self.assertEqual(self.jobs.cancel(second["id"])["status"], "canceled")
                self.assertEqual(self.jobs.cancel(submitted[0]["id"])["status"], "canceled")
            finally:
                release.set()
                self.jobs.stop()
            proxy.assert_called_once()
        self.assertFalse(list(self.jobs.folder.glob("*.mp4")))
        self.assertIsNone(self.jobs.latest("unknown"))
        for action in (self.jobs.cancel, self.jobs.get):
            with self.assertRaises(KeyError):
                action("unknown")

    def test_interrupted_job_restarts_as_one_unit(self):
        started = threading.Event()

        def interrupted(source, output, duration, cancelled, progress):
            output.write_bytes(b"partial")
            started.set()
            while not cancelled():
                time.sleep(0.01)
            raise InterruptedError

        with patch("console.jobs.make_proxy", side_effect=interrupted):
            job = self.jobs.submit("a")
            self.assertTrue(started.wait(3))
            self.jobs.stop()
        # Simulate a hard exit in between renaming and committing a result.
        final = self.jobs.folder / (job["id"] + ".mp4")
        final.write_bytes(b"unpublished")
        self.assertIsNone(self.jobs.artifact("a"))

        def retry(source, output, *args):
            self.assertFalse(final.exists())
            self.assertFalse(output.exists())
            output.write_bytes(b"ok")

        with patch("console.jobs.make_proxy", side_effect=retry):
            self.jobs.start()
            self.assertEqual(self.wait_status(job["id"], "complete")["attempt"], 2)
        self.assertEqual(self.jobs.artifact("a").read_bytes(), b"ok")

    def test_failures_and_late_results_stay_private(self):
        def changed(source, output, *args):
            output.write_bytes(b"old")
            self.info["fingerprint"] = "b" * 64

        for failure, expected in (
            (MediaError("Out of space."), "Out of space."),
            (OSError("/private/path"), "Could not create"),
            (changed, "Source changed"),
        ):
            with patch("console.jobs.make_proxy", side_effect=failure):
                job = self.jobs.submit("a")
                result = self.wait_status(job["id"], "failed")
                self.assertIn(expected, result["error"])
                self.assertNotIn("/private/path", result["error"])
                self.assertIsNone(self.jobs.artifact("a"))

    def test_exclusive_recovery(self):
        another = Jobs(self.data, self.library.connect, self.library.resolve)
        with self.assertRaises(BlockingIOError):
            another.start()
