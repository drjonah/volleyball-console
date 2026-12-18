"""Render a short, silent example locally, with no footage or model required."""

import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

FPS = 24
SECONDS = 12
SIZE = (960, 540)

# Seconds, player (None for a bounce), and ball position in court metres.
CONTACTS = (
    (0.00, 0, -9.6, 2.8, 1.4),
    (0.80, 0, -9.6, 2.8, 2.6),
    (2.15, 7, 6.6, 5.3, 1.0),
    (3.50, 10, 1.8, 4.2, 2.1),
    (4.70, 11, 0.9, 7.1, 3.05),
    (5.40, 2, -5.9, 6.1, 0.94),
    (6.85, 4, -1.9, 4.25, 2.1),
    (8.05, 3, -1.1, 2.4, 3.05),
    (8.64, 6, 5.6, 2.1, 0.8),
    (10.35, None, -3.9, 4.5, 0.16),
    (11.35, None, -6.5, 5.3, 0.16),
    (12.05, None, -8.0, 5.8, 0.16),
)

# The blockers jump for the attacks but miss. The last defender arrives late.
MOVES = CONTACTS + (
    (4.79, 5, 0, 7.25, 2.71),
    (8.15, 9, 0, 2.7, 2.75),
    (10.46, 1, -4.7, 4.4, 0.7),
)


def _project(x, y, z=0):
    """Fixed sideline camera, far-left corner at (-9, 0, 0)."""
    depth = 1 - 0.025 * y
    return 444 + (34 * x + 6 * y) / depth, 158 + (25.6 * y - 29 * z) / depth


def _court():
    image = Image.new("RGB", SIZE, "#147e86")
    draw = ImageDraw.Draw(image)
    for row in range(4):
        y = row * 18
        draw.rectangle((0, y, 960, y + 18), "#13273c")
        for x in range(-12, 960, 28):
            draw.rounded_rectangle((x + row * 5, y + 2, x + row * 5 + 24, y + 14), 4, "#23425c")
    draw.rectangle((0, 72, 960, 110), "#102135")
    for x in range(0, 960, 160):
        draw.rectangle((x + 2, 74, x + 158, 106), "#244760")
        for offset in (54, 68, 82):
            draw.line([(x + offset, 97), (x + offset + 12, 83)], "#80e2d4", 6)

    wood = ("#f4bd82", "#f3b97b", "#f6c087", "#f2b678", "#f4bc7f")
    for y in range(24):
        for x in range(-9 - y % 2, 9, 2):
            left, right = max(-9, x), min(9, x + 2)
            top, bottom = y * 0.375, (y + 1) * 0.375
            draw.polygon([_project(left, top), _project(right, top),
                          _project(right, bottom), _project(left, bottom)], wood[(x + y * y) % 5])
    for x in (-9, -3, 0, 3, 9):
        draw.line([_project(x, 0), _project(x, 9)], "white", 3)
    for y in (0, 9):
        draw.line([_project(-9, y), _project(9, y)], "white", 3)

    for i in range(61):
        y = i / 6 - 0.5
        draw.line([_project(0, y, 1.43), _project(0, y, 2.43)], "#695c57")
    for i in range(7):
        z = 1.43 + i / 6
        draw.line([_project(0, -0.5, z), _project(0, 9.5, z)], "#695c57")
    draw.line([_project(0, -0.5, 2.43), _project(0, 9.5, 2.43)], "white", 4)
    for y in (-0.5, 9.5):
        draw.line([_project(0, y), _project(0, y, 3.1)], "#ed4c37", 3)
        draw.line([_project(0, y), _project(0, y, 2.5)], "#162d52", 11)
        draw.line([_project(0, y), _project(0, y, 2.4)], "#29558b", 6)
    return image


def _ball(t):
    for (start, _, x, y, z), (end, _, u, v, w) in zip(CONTACTS, CONTACTS[1:]):
        if t <= end:
            f = (t - start) / (end - start)
            rise = 4.905 * (t - start) * (end - t)
            return x + f * (u - x), y + f * (v - y), z + f * (w - z) + rise


def _pose(player, t, ball):
    # Mirror two formations, shifting cover with the ball. Move the next
    # receiver underneath the contact and reach out or jump for the hit.
    side = 1 if player < 6 else -1
    row, lane = divmod(player % 6, 3)
    x = -side * (6.4 - 4.1 * row + 0.6 * (lane == 1))
    y = 1.6 + lane * 2.9 + (ball[1] - 4.5) * 0.16
    hit, _, hx, hy, hz = min((c for c in MOVES if c[1] == player),
                             key=lambda c: abs(t - c[0]), default=(math.inf, None, 0, 0, 1))
    delta = abs(t - hit)
    approach = 1 if player == 0 and t < 0.8 else max(0, 1 - delta / 1.3)
    approach = approach * approach * (3 - 2 * approach)
    x += approach * (hx - 0.51 * side - x)
    y += approach * (hy - y)
    return x, y, side, delta, hz


def _player(draw, player, t, ball):
    x, y, side, delta, hz = _pose(player, t, ball)
    reach = max(0, 1 - delta / 0.32)
    jump = max(0, hz - 2.28 - 4.905 * delta**2)
    crouch = max(0, 1.25 - hz) * reach + 0.045 * math.sin(t * 6 + player)
    px, py = _project(x, y)
    draw.ellipse((px - 17, py - 4, px + 20, py + 5), "#cd905e")

    def point(dx, height):
        return _project(x + dx * side, y, height + jump)

    shirt = "#1861c3" if side == 1 else "#e23a36"
    if player % 6 == 1:  # contrasting libero jersey
        shirt = "#133672" if side == 1 else "#9b183b"
    skin = ("#b46138", "#e19165", "#87452e", "#d67a4c")[player % 4]
    shorts = "#13243e"
    hip = 0.84 - crouch
    for foot in (-1, 1):
        ankle = point(0.24 * foot, 0.06)
        knee = point(0.19 * foot + 0.08 + crouch / 2, hip / 2)
        draw.line([point(0, hip), knee, ankle], skin, 7)
        draw.line([knee, point(0.23 * foot, 0.26)], shorts, 8)
        draw.line([ankle, point(0.24 * foot + 0.24, 0.06)], "white", 6)
    draw.line([point(0, hip - 0.21), point(0, hip + 0.08)], shorts, 18)
    shoulder = point(0.11, hip + 0.57)
    draw.line([point(0, hip), shoulder], shirt, 20)
    draw.line([point(-0.18, hip + 0.12), point(0.22, hip + 0.12)], "white", 3)
    for arm in (-1, 1):
        hand = point((0.18 + 0.34 * arm) * (1 - reach) + 0.51 * reach,
                     (hip + 0.04) * (1 - reach) + (hz - jump - 0.12) * reach)
        draw.line([point(0.13 + 0.22 * arm, hip + 0.52), hand], skin, 6)
        h, k = hand
        draw.ellipse((h - 3, k - 3, h + 3, k + 3), skin)
    a, b = point(0.14, hip + 0.82)
    draw.ellipse((a - 8, b - 9, a + 8, b + 9), skin)
    draw.pieslice((a - 9, b - 10, a + 9, b + 6), 180, 360, "#302633")
    draw.ellipse((a + side * 4 - 1, b, a + side * 4 + 1, b + 2), "#302633")


def _frame(court, t):
    image = court.copy()
    draw = ImageDraw.Draw(image)
    ball = _ball(t)
    x, y = _project(*ball[:2])
    draw.ellipse((x - 7, y - 2, x + 7, y + 2), "#b98154")
    for player in range(12):
        _player(draw, player, t, ball)
    x, y = _project(*ball)
    bounds = (x - 9, y - 9, x + 9, y + 9)
    draw.ellipse(bounds, "#ffed13", outline="#513923", width=2)
    draw.pieslice((x - 7, y - 7, x + 7, y + 7), t * 500, t * 500 + 85, "#285999")
    draw.ellipse((x - 4, y - 5, x, y - 2), "#fffac4")
    return image


def _sample(x, y, z=0):
    # The renderer centres the 18 m axis on the net. The map starts at the
    # far-left corner and uses its 9 m axis first. Keep off-court positions.
    px, py = _project(x, y, z)
    return {"x": px, "y": py, "court_x": y, "court_y": x + 9}


def reference() -> dict:
    """Exact synthetic positions at each presentation timestamp, without inference."""
    frames = []
    for index in range(SECONDS * FPS):
        t = index / FPS
        ball = _ball(t)
        players = []
        for player, label in enumerate("123456ABCDEF"):
            x, y, *_ = _pose(player, t, ball)
            players.append({"id": label, **_sample(x, y)})
        frames.append({
            "time_us": round(index * 1_000_000 / FPS),
            "ball": {"state": "observed", **_sample(*ball)},
            "players": players,
        })
    return {"width": SIZE[0], "height": SIZE[1], "frames": frames}


def create_demo(output: Path) -> None:
    """Stream a generated rally into a caller-owned temporary MP4."""
    court = _court()
    command = [
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{SIZE[0]}x{SIZE[1]}", "-r", str(FPS), "-i", "pipe:0",
        "-an", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast",
        "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for index in range(SECONDS * FPS):
            encoder.stdin.write(_frame(court, index / FPS).tobytes())
    if encoder.returncode:
        raise subprocess.CalledProcessError(encoder.returncode, command)
