import argparse
import shutil
import subprocess
import webbrowser
from pathlib import Path
from uuid import uuid4

import uvicorn

from .app import DIST, create_app
from .demo import CONTACTS, create_demo
from .library import Library, SourceError
from .media import MediaError


def seed_demo(library, data):
    if library.matches():
        return
    path = data / f"demo-{uuid4().hex}.mp4"
    try:
        create_demo(path)
        media_id = library.register(path, demo=True)
    except (OSError, subprocess.SubprocessError, MediaError, SourceError) as exc:
        path.unlink(missing_ok=True)
        print(f"Demo unavailable ({exc}). You can still import a recording.")
        return
    for index, name in [(1, "Serve"), (4, "First attack"), (7, "Counterattack"), (9, "Ball down")]:
        library.add_bookmark(media_id, round(CONTACTS[index][0] * 1_000_000), name)


def main():
    parser = argparse.ArgumentParser(description="Start Volleyball Console on this computer.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data-dir", type=Path,
                         default=Path.home() / "Library/Application Support/Volleyball Console")
    parser.add_argument("--import", dest="recording", type=Path)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Choose a port between 1 and 65535.")
    if not (DIST / "index.html").exists():
        parser.error("Run ./setup.sh to build the player.")
    if not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")):
        parser.error("Install FFmpeg with ffprobe before starting.")
    data = args.data_dir.expanduser().resolve()
    library = Library(data)
    if args.recording:
        try:
            library.register(args.recording.expanduser())
        except (SourceError, MediaError) as exc:
            parser.error(str(exc))
    else:
        seed_demo(library, data)

    class LocalServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets)
            if self.started and not args.no_browser:
                webbrowser.open(f"http://127.0.0.1:{args.port}/")

    app = create_app(data, args.port)
    LocalServer(uvicorn.Config(app, host="127.0.0.1", port=args.port,
                               proxy_headers=False, access_log=False)).run()


if __name__ == "__main__":
    main()
