"""Check the local Game 5 reference pair without running any analysis."""

import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = "f32be0125abf08f3f4d0dab41426b9e1a9c67991e738aa0ff179825ee8b87196"
TRACKS = "028485cfe3b8f057cd1fdea3a6b871fd2229648285bdfcb98d01bcc417ddda0e"


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path.home() / "Downloads/vball-clip-1.mp4")
    parser.add_argument("--tracks", type=Path, default=ROOT / ".local/game5/Game5-Tracks.json")
    args = parser.parse_args()
    try:
        if digest(args.source) != SOURCE:
            parser.error("Expected the original synced vball-clip-1.mp4. The edited replay is unsuitable.")
        if digest(args.tracks) != TRACKS:
            parser.error("Expected the original Game5-Tracks.json. Keep corrections in a separate layer.")
        data = json.loads(args.tracks.read_text(encoding="utf-8"))
    except OSError as error:
        parser.error(str(error))
    print(f"Game 5 reference verified. {len(data['frames'])} annotated frames, "
          f"{len(data['events'])} events, {data['fps']} fps.")
    for event in data["events"]:
        if event["frame"] in {65, 216, 509, 621}:
            print(f"{event['frame']:>3}  {event['seconds']:>6.3f}s  {event['label']}")


if __name__ == "__main__":
    main()
