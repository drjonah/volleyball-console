"""Run separately with Playwright and a local Chromium supporting H.264."""

import shutil
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def server(data, port, *options):
    address = f"http://127.0.0.1:{port}"
    process = subprocess.Popen([
        ROOT / "run.sh", "--data-dir", data, "--no-browser", "--port", str(port), *options,
    ])
    try:
        deadline = time.monotonic() + 30
        while True:
            if process.poll() is not None:
                raise RuntimeError("Server startup failed")
            try:
                with urlopen(address + "/api/v1/matches", timeout=1):
                    break
            except OSError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.1)
        yield address
    finally:
        process.terminate()
        process.wait(timeout=10)


def check(page, folder):
    page.set_default_timeout(10000)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    data = folder / "library"
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.on("request", lambda request: errors.append(request.url)
            if not request.url.startswith(f"http://127.0.0.1:{port}/") else None)

    def button(label):
        return page.get_by_role("button", name=label, exact=True)

    def wait_for(condition):
        deadline = time.monotonic() + 10
        while not page.evaluate(condition):
            if time.monotonic() >= deadline:
                raise AssertionError((condition, errors, page.locator('body').inner_text()))
            page.wait_for_timeout(50)

    def wait_video():
        wait_for("document.querySelector('video')?.readyState >= 2")

    with server(data, port) as address:
        page.goto(address)
        wait_video()
        video = page.locator("video")
        overlay = page.locator(".overlay")
        button("Player IDs").click()
        button("Court").click()
        expect(overlay.locator("text")).to_have_count(12)
        expect(overlay.locator("polyline")).to_have_count(2)
        button("Ball trail").click()
        expect(overlay.locator("polyline")).to_have_count(0)
        button("Ball trail").click()

        for label, index in [("Ball down", 248), ("First attack", 112),
                             ("Serve", 19), ("Counterattack", 193)]:
            page.get_by_text(label, exact=True).click()
            expect(overlay).to_have_attribute("data-time-us", str(round(index * 1e6 / 24)))
        for label, index in [("Step forward", 194), ("Step back", 193)]:
            button(label).click()
            expect(overlay).to_have_attribute("data-time-us", str(round(index * 1e6 / 24)))

        page.get_by_label("Playback speed").select_option("0.5")
        expect(video).to_have_js_property("playbackRate", 0.5)
        button("Loop").click()
        expect(video).to_have_js_property("loop", True)
        button("Play").click()
        wait_for("document.querySelector('video').currentTime > 8.3")
        button("Pause").click()
        button("Add bookmark").click()
        page.get_by_label("Bookmark name").fill("Check block")
        button("Save").click()
        expect(page.get_by_text("Check block")).to_be_visible()
        for width in (375, 900, 1440):
            page.set_viewport_size({"width": width, "height": 800})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert overlay.bounding_box() == video.bounding_box()
        button("Fullscreen").click()
        wait_for("!!document.fullscreenElement")
        assert overlay.bounding_box() == video.bounding_box()
        button("Fullscreen").click()
        wait_for("!document.fullscreenElement")
        page.goto("about:blank")

    # The evaluation fixture deliberately drops the frame at 0.7 s.
    subprocess.run([ROOT / ".venv/bin/python", "-m", "evaluation.fixtures", folder / "vfr"],
                   cwd=ROOT, check=True)
    with server(data, port, "--import", folder / "vfr/clip0.mp4") as address:
        page.goto(address)
        page.locator(".library").get_by_text("clip0.mp4", exact=True).click()
        wait_video()
        for target in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8):
            button("Step forward").click()
            wait_for(f"Math.abs(document.querySelector('video').currentTime - {target}) < 0.001")
        button("Step back").click()
        wait_for("Math.abs(document.querySelector('video').currentTime - 0.6) < 0.001")
        page.goto("about:blank")

    source = folder / "legacy.avi"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=192x108:r=24:d=3",
                    "-c:v", "mpeg4", "-threads", "1", source], check=True)
    with server(data, port, "--import", source) as address:
        page.goto(address)
        page.locator(".library").get_by_text("Practice rally", exact=True).click()
        page.get_by_text("Check block", exact=True).click()
        page.once("dialog", lambda dialog: dialog.accept())
        button("Delete Check block").click()
        expect(page.get_by_text("Check block")).to_have_count(0)
        page.get_by_text(source.name, exact=True).click()
        button("Create playback copy").click()
        wait_video()
        expect(overlay).to_have_count(0)
        button("Play").click()
        wait_for("document.querySelector('video').currentTime > 0.1")
        button("Pause").click()
        source.rename(folder / "moved.avi")
        page.reload()
        expect(page.get_by_text("Recording unavailable.", exact=False)).to_be_visible()
        page.goto("about:blank")
    assert not errors, errors


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium") or shutil.which("google-chrome"))
        try:
            check(browser.new_page(), Path(temp))
        finally:
            browser.close()
    print("Browser smoke test passed")
