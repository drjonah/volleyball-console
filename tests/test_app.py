"""Exercise the desktop service over HTTP with real recordings and a scripted picker."""

import subprocess
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from fastapi.testclient import TestClient

from console.app import create_app


ORIGIN = "http://127.0.0.1:8765"
MATCHES = "/api/v1/matches"


def generate(path, codec="libx264"):
    subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=160x90:d=2:r=24",
        "-c:v", codec, "-threads", "1", str(path),
    ], check=True)
    return path


class AppTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = self.root / "library"
        self.picker = Mock(return_value=None)

    def client(self):
        app = create_app(self.data, 8765, picker=self.picker)
        return TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN, "X-Volleyball": "1"})

    def register(self, client, path):
        self.picker.return_value = path
        response = client.post(MATCHES)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["id"]

    def test_read_only_duplicate_import_and_seek_after_restart(self):
        folder = self.root / "drive"
        folder.mkdir()
        source = generate(folder / "Game 1.mp4")
        original = source.read_bytes()
        source.chmod(0o444)
        folder.chmod(0o555)
        self.addCleanup(folder.chmod, 0o755)
        with self.client() as client:
            key = self.register(client, source)
            self.assertEqual(self.register(client, source), key)
            self.assertFalse(list(self.data.rglob("*.mp4")))
        with self.client() as client:
            response = client.get(MATCHES)
            self.assertNotIn(str(folder), response.text)
            match, = response.json()
            self.assertEqual(match["id"], key)
            self.assertEqual(match["duration_us"], 2_000_000)
            self.assertTrue(match["native"])
            url = f"/api/v1/media/{key}"
            size = len(original)
            self.assertEqual(client.head(url).headers["content-length"], str(size))
            end = client.get(url, headers={"Range": f"bytes={size - 64}-"})
            self.assertEqual(end.status_code, 206)
            self.assertEqual(end.headers["content-range"], f"bytes {size - 64}-{size - 1}/{size}")
            self.assertEqual(end.content, original[-64:])
            invalid = client.get(url, headers={"Range": f"bytes={size}-"})
            self.assertEqual(invalid.status_code, 416)
            self.assertEqual(source.read_bytes(), original)

    def test_moved_and_replaced_file_requires_matching_fingerprint(self):
        source = generate(self.root / "original.mp4")
        with self.client() as client:
            key = self.register(client, source)
            media = f"/api/v1/media/{key}"
            relink = f"{MATCHES}/{key}/relink"
            moved = source.rename(self.root / "moved.mp4")
            self.assertTrue(client.get(MATCHES).json()[0]["error"])
            self.assertEqual(client.get(media).status_code, 409)
            self.picker.return_value = generate(source, "mpeg4")
            self.assertEqual(client.post(relink).status_code, 409)
            self.assertEqual(client.get(media).status_code, 409)
            self.picker.return_value = moved
            self.assertEqual(client.post(relink).json()["id"], key)
            self.assertEqual(client.get(media).content, moved.read_bytes())
            self.assertIsNone(client.get(MATCHES).json()[0]["error"])

    def test_browser_cannot_choose_a_path_or_invoke_picker_cross_origin(self):
        with self.client() as client:
            for headers in [
                {"Host": "example.org"}, {"Origin": "https://example.org"},
                {"X-Volleyball": ""}, {"Sec-Fetch-Site": "same-site"},
            ]:
                self.assertEqual(client.post(MATCHES, headers=headers).status_code, 403)
            del client.headers["Origin"]
            self.assertEqual(client.post(MATCHES).status_code, 403)
            self.assertEqual(client.get(MATCHES, headers={"Host": "example.org"}).status_code, 403)
            self.assertEqual(client.post(f"{MATCHES}/unknown/relink", headers={"Origin": ORIGIN}).status_code, 404)
            self.picker.assert_not_called()
            client.headers["Origin"] = ORIGIN
            path = self.root / "private.mp4"
            path.write_bytes(b"invalid")
            self.assertIsNone(client.post(MATCHES, json={"path": str(path)}).json()["id"])
            self.picker.assert_called_once()
            self.picker.return_value = path
            bad = client.post(MATCHES)
            self.assertEqual(bad.status_code, 409)
            self.assertNotIn(str(path), bad.text)
            self.assertEqual(client.get(MATCHES).json(), [])
            self.assertEqual(client.get("/api/v1/media/unknown").status_code, 404)

    def test_bookmarks_validate_sort_and_persist(self):
        with self.client() as client:
            key = self.register(client, generate(self.root / "test.mp4"))
            url = f"{MATCHES}/{key}/bookmarks"
            for timestamp, label in [(-1, "x"), (2_000_000, "x"), (1, " ")]:
                result = client.post(url, json={"time_us": timestamp, "label": label})
                self.assertIn(result.status_code, {409, 422})
            client.post(url, json={"time_us": 1_700_000, "label": "Attack"})
            saved = client.post(url, json={"time_us": 0, "label": "Serve"}).json()
            self.assertEqual([entry["label"] for entry in saved], ["Serve", "Attack"])
        with self.client() as client:
            self.assertEqual(client.get(url).json(), saved)
            delete = f"{url}/{saved[0]['id']}"
            self.assertEqual(client.delete(delete).json(), saved[1:])
            self.assertEqual(client.delete(delete).status_code, 404)

    def test_playback_copy_is_served_only_after_conversion(self):
        with self.client() as client:
            key = self.register(client, generate(self.root / "legacy.avi", "mpeg4"))
            match, = client.get(MATCHES).json()
            self.assertFalse(match["native"])
            url = f"/api/v1/media/{key}?proxy=true"
            self.assertEqual(client.get(url).status_code, 404)
            submit = f"{MATCHES}/{key}/proxy"
            job_id = client.post(submit).json()["id"]
            self.assertEqual(client.post(submit).json()["id"], job_id)
            deadline = time.monotonic() + 10
            while True:
                job = client.get(f"/api/v1/jobs/{job_id}").json()
                if job["status"] not in {"queued", "running"} or time.monotonic() >= deadline:
                    break
                time.sleep(0.05)
            self.assertEqual(job["status"], "complete", job)
            proxy = client.get(url)
            self.assertEqual(proxy.headers["content-type"], "video/mp4")
            self.assertEqual(proxy.content[4:8], b"ftyp")
            self.assertLessEqual(len(proxy.content), match["proxy_bytes"])
