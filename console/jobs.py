"""A single local worker for durable, whole-recording playback proxies."""

import fcntl
import logging
import sqlite3
import stat
import threading
from collections.abc import Callable
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4

from .media import MediaError, make_proxy


# Bump when the encoder settings or source-to-playback mapping change.
PROXY_VERSION = 1


class Jobs:
    def __init__(
        self,
        data: Path,
        connect: Callable[[], sqlite3.Connection],
        resolve: Callable[[str], tuple[Path, dict]],
    ):
        self.folder = data / "proxies"
        self.connect = connect
        self.resolve = resolve
        self._wake = threading.Event()
        self._stopping = threading.Event()
        self._worker = None

    @contextmanager
    def _db(self, *, write=False):
        with closing(self.connect()) as db, db:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db

    def start(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        # Recovery must not reclaim another running console's encoder.
        lock = (self.folder / ".lock").open("a")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self._db(write=True) as db:
                # A proxy has one checkpoint and one artifact. Its input revision
                # is the source fingerprint, with interval [0, duration_us).
                db.execute("""
                    CREATE TABLE IF NOT EXISTS jobs (
                        id TEXT PRIMARY KEY, media_id TEXT NOT NULL,
                        stage TEXT NOT NULL, version INTEGER NOT NULL,
                        fingerprint TEXT NOT NULL, duration_us INTEGER NOT NULL,
                        status TEXT NOT NULL, attempt INTEGER NOT NULL DEFAULT 0,
                        progress REAL NOT NULL DEFAULT 0, error TEXT,
                        artifact_id TEXT, artifact_bytes INTEGER
                    )
                """)
                db.execute("CREATE INDEX IF NOT EXISTS jobs_media ON jobs(media_id)")
                db.execute("""
                    UPDATE jobs SET status='failed', error='Proxy settings changed. Retry.'
                    WHERE stage='proxy' AND version<>? AND status IN ('queued','running')
                """, (PROXY_VERSION,))
            self._stopping.clear()
            self._worker = threading.Thread(target=self._run, name="proxy-worker")
            self._worker.start()
        except BaseException:
            lock.close()
            raise
        self._lock = lock

    def stop(self):
        if self._worker:
            self._stopping.set()
            self._wake.set()
            self._worker.join()
            self._worker = None
            self._lock.close()

    def _public(self, row):
        if row is None:
            raise KeyError("Unknown job")
        job = {k: row[k] for k in (
            "id", "media_id", "stage", "status", "attempt", "progress", "error", "artifact_id"
        )}
        if job["status"] == "complete":
            path = self.folder / (job["artifact_id"] + ".mp4")
            try:
                info = path.lstat()
                valid = stat.S_ISREG(info.st_mode) and info.st_size == row["artifact_bytes"]
            except OSError:
                valid = False
            if not valid:
                job.update(status="failed", artifact_id=None,
                           error="Playback copy unavailable. Retry.")
        return job

    @staticmethod
    def _latest(db, media_id):
        return db.execute("""
            SELECT * FROM jobs WHERE media_id=? AND stage='proxy' AND version=?
            ORDER BY rowid DESC LIMIT 1
        """, (media_id, PROXY_VERSION)).fetchone()

    def latest(self, media_id: str) -> dict | None:
        with self._db() as db:
            row = self._latest(db, media_id)
            return self._public(row) if row else None

    def artifact(self, media_id: str) -> Path | None:
        job = self.latest(media_id)
        if job and job["status"] == "complete":
            return self.folder / (job["artifact_id"] + ".mp4")
        return None

    def get(self, job_id: str) -> dict:
        with self._db() as db:
            return self._public(db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone())

    def submit(self, media_id: str) -> dict:
        _, info = self.resolve(media_id)
        with self._db(write=True) as db:
            row = self._latest(db, media_id)
            if row and self._same_source(row, info):
                existing = self._public(row)
                if existing["status"] in ("queued", "running", "complete"):
                    return existing
            job_id = uuid4().hex
            db.execute("""
                INSERT INTO jobs(id, media_id, stage, version, fingerprint, duration_us, status)
                VALUES (?, ?, 'proxy', ?, ?, ?, 'queued')
            """, (job_id, media_id, PROXY_VERSION, info["fingerprint"], info["duration_us"]))
        self._wake.set()
        return self.get(job_id)

    def cancel(self, job_id: str) -> dict:
        with self._db(write=True) as db:
            db.execute("""
                UPDATE jobs SET status='canceled' WHERE id=? AND status IN ('queued','running')
            """, (job_id,))
        return self.get(job_id)

    @staticmethod
    def _same_source(row, info):
        return all(row[key] == info[key] for key in ("fingerprint", "duration_us"))

    def _claim(self):
        with self._db(write=True) as db:
            # Only this thread owns the lock. A running row here was abandoned
            # by a previous session or interrupted before its final commit.
            row = db.execute("""
                SELECT * FROM jobs WHERE stage='proxy' AND status IN ('queued','running')
                ORDER BY rowid LIMIT 1
            """).fetchone()
            if row:
                db.execute("""
                    UPDATE jobs SET status='running', progress=0, attempt=attempt+1 WHERE id=?
                """, (row["id"],))
            return row

    def _run(self):
        while not self._stopping.is_set():
            self._wake.clear()
            try:
                row = self._claim()
                if row:
                    self._encode(row)
                elif not self._stopping.is_set():
                    self._wake.wait()
            except sqlite3.Error:
                logging.exception("Proxy queue temporarily unavailable")
                self._stopping.wait(1)

    def _encode(self, row):
        job_id = row["id"]
        temp = self.folder / f"{job_id}.part.mp4"
        final = self.folder / f"{job_id}.mp4"

        def cancelled():
            return self._stopping.is_set() or self.get(job_id)["status"] != "running"

        def progress(fraction):
            with self._db(write=True) as db:
                db.execute("""
                    UPDATE jobs SET progress=? WHERE id=? AND status='running'
                """, (min(0.99, max(0, fraction)), job_id))

        def source():
            path, info = self.resolve(row["media_id"])
            if not self._same_source(row, info):
                raise MediaError("Source changed. Check the original recording.")
            return path

        try:
            # An interrupted run may have left a temporary or unpublished file.
            if row["attempt"]:
                temp.unlink(missing_ok=True)
                final.unlink(missing_ok=True)
            make_proxy(source(), temp, row["duration_us"], cancelled, progress)
            # make_proxy validates the encoded streams. Recheck the original
            # before publishing, in case it changed during a long encode.
            source()
            size = temp.stat().st_size
            if not size:
                raise MediaError("Empty playback copy.")
            with self._db(write=True) as db:
                # Serialize cancellation with the rename and commit.
                status = db.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()[0]
                if status == "running" and not self._stopping.is_set():
                    temp.replace(final)
                    db.execute("""
                        UPDATE jobs SET status='complete', progress=1,
                            artifact_id=?, artifact_bytes=? WHERE id=?
                    """, (job_id, size, job_id))
        except Exception as exc:
            # On shutdown leave interrupted jobs for recovery. Explicitly
            # canceled jobs already have a terminal state.
            if not self._stopping.is_set():
                error = (str(exc) if isinstance(exc, MediaError) else
                         "Could not create playback copy. Check the original and available storage.")
                with self._db(write=True) as db:
                    db.execute("""
                        UPDATE jobs SET status='failed', error=? WHERE id=? AND status='running'
                    """, (error, job_id))
        finally:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                logging.warning("Could not remove unfinished playback copy %s", job_id)
