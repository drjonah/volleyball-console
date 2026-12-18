"""One match per recording. The original is always owned by the user."""

import json
import sqlite3
import stat
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from .media import inspect_media, proxy_limit


class SourceError(Exception):
    pass


def check_source(info, metadata):
    if not stat.S_ISREG(info.st_mode) or any(
        info_value != metadata[key]
        for key, info_value in (
            ("size", info.st_size), ("mtime_ns", info.st_mtime_ns),
            ("inode", info.st_ino), ("device", info.st_dev),
        )
    ):
        raise SourceError("The recording has changed. Relink the original to continue.")


class Library:
    def __init__(self, data: Path):
        data.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = data / "library.sqlite3"
        with closing(self.connect()) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > 1:
                raise RuntimeError("This library requires a newer version of Volleyball Console.")
            if version == 0:
                db.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE recordings (
                        id TEXT PRIMARY KEY,
                        fingerprint TEXT UNIQUE NOT NULL,
                        path TEXT NOT NULL,
                        metadata TEXT NOT NULL,
                        demo INTEGER NOT NULL
                    );
                    CREATE TABLE bookmarks (
                        id TEXT PRIMARY KEY,
                        media_id TEXT NOT NULL REFERENCES recordings(id),
                        time_us INTEGER NOT NULL CHECK(time_us >= 0),
                        label TEXT NOT NULL
                    );
                    CREATE INDEX by_recording ON bookmarks(media_id, time_us);
                    PRAGMA user_version = 1;
                    COMMIT;
                """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def lookup(self, media_id):
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM recordings WHERE id=?", (media_id,)).fetchone()
        if row is None:
            raise KeyError(media_id)
        return row

    @staticmethod
    def source(row):
        path, metadata = Path(row["path"]), json.loads(row["metadata"])
        try:
            check_source(path.stat(), metadata)
        except OSError:
            raise SourceError("Recording unavailable. Reconnect the drive or relink the file.") from None
        return path, metadata

    def resolve(self, media_id):
        return self.source(self.lookup(media_id))

    def register(self, path: Path, relink=None, *, demo=False):
        previous = self.lookup(relink) if relink else None
        try:
            path = path.resolve(strict=True)
            before = path.stat()
            if not stat.S_ISREG(before.st_mode):
                raise SourceError("Choose a video file.")
            metadata = inspect_media(path)
            metadata.update(inode=before.st_ino, device=before.st_dev)
            check_source(before, metadata)
            check_source(path.stat(), metadata)
        except OSError:
            raise SourceError("Could not read this file. Check access and try again.") from None
        fingerprint = metadata["fingerprint"]
        if previous and previous["fingerprint"] != fingerprint:
            raise SourceError("Fingerprint mismatch. Select the original recording.")
        with closing(self.connect()) as db, db:
            # Concurrent imports of identical content share the same ID and bookmarks.
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT * FROM recordings WHERE fingerprint=?", (fingerprint,)
            ).fetchone()
            if existing:
                if not relink:
                    try:
                        self.source(existing)
                        return existing["id"]
                    except SourceError:
                        pass
                db.execute("UPDATE recordings SET path=?,metadata=? WHERE id=?",
                           (str(path), json.dumps(metadata), existing["id"]))
                return existing["id"]
            media_id = uuid4().hex
            db.execute("INSERT INTO recordings VALUES (?, ?, ?, ?, ?)",
                       (media_id, fingerprint, str(path), json.dumps(metadata), demo))
            return media_id

    def matches(self):
        with closing(self.connect()) as db:
            rows = db.execute("SELECT * FROM recordings ORDER BY demo, rowid DESC").fetchall()
        result = []
        for row in rows:
            metadata = json.loads(row["metadata"])
            error = None
            try:
                self.source(row)
            except SourceError as exc:
                error = str(exc)
            result.append({
                "id": row["id"], "name": "Practice rally" if row["demo"] else Path(row["path"]).name,
                "demo": bool(row["demo"]), "error": error,
                "proxy_bytes": proxy_limit(metadata["duration_us"]),
                **{key: metadata[key] for key in (
                    "duration_us", "width", "height", "fps", "video_codec", "audio_codec", "native"
                )},
            })
        return result

    def bookmarks(self, media_id):
        self.lookup(media_id)
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(
                "SELECT id, time_us, label FROM bookmarks WHERE media_id=? ORDER BY time_us, rowid",
                (media_id,)
            )]

    def add_bookmark(self, media_id, time_us, label):
        duration = json.loads(self.lookup(media_id)["metadata"])["duration_us"]
        if not 0 <= time_us < duration:
            raise SourceError("Bookmark is outside the recording.")
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO bookmarks VALUES (?, ?, ?, ?)",
                       (uuid4().hex, media_id, time_us, label))

    def delete_bookmark(self, media_id, bookmark_id):
        with closing(self.connect()) as db, db:
            if not db.execute("DELETE FROM bookmarks WHERE id=? AND media_id=?",
                              (bookmark_id, media_id)).rowcount:
                raise KeyError(bookmark_id)
