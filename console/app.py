"""Loopback-only application. The UI and media share one origin."""

from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from .demo import reference
from .jobs import Jobs
from .library import Library, SourceError
from .media import MediaError, frame_times
from .picker import pick_recording

DIST = Path(__file__).resolve().parents[1] / "web" / "dist"


class Bookmark(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    time_us: int = Field(strict=True, ge=0)
    label: str = Field(min_length=1, max_length=100)


def create_app(data: Path, port: int, picker=pick_recording):
    library = Library(data)
    jobs = Jobs(data, library.connect, library.resolve)
    picker_lock = Lock()
    authority = f"127.0.0.1:{port}"

    @asynccontextmanager
    async def lifespan(app):
        jobs.start()
        try:
            yield
        finally:
            jobs.stop()

    app = FastAPI(lifespan=lifespan, openapi_url=None)

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        headers = request.headers
        origin = headers.get("origin")
        writing = request.method not in {"GET", "HEAD"}
        if (headers.getlist("host") != [authority]
                or (origin is not None or writing) and origin != f"http://{authority}"
                or writing and headers.get("x-volleyball") != "1"
                or headers.get("sec-fetch-site") in {"cross-site", "same-site"}):
            return JSONResponse({"detail": "Open the console from its local address."}, 403)
        response = await call_next(request)
        response.headers.update({
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
            "Cross-Origin-Resource-Policy": "same-origin",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
        })
        return response

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        return JSONResponse({"detail": "Unknown recording, job or bookmark."}, 404)

    @app.exception_handler(MediaError)
    @app.exception_handler(SourceError)
    async def unavailable(request, exc):
        return JSONResponse({"detail": str(exc)}, 409)

    @app.get("/api/v1/matches")
    def matches():
        return [dict(row, job=jobs.latest(row["id"])) for row in library.matches()]

    def choose(relink=None):
        if not picker_lock.acquire(blocking=False):
            raise HTTPException(409, "Finish the open file selection first.")
        try:
            path = picker()
            return {"id": library.register(path, relink) if path else None}
        finally:
            picker_lock.release()

    @app.post("/api/v1/matches")
    def register():
        return choose()

    @app.post("/api/v1/matches/{media_id}/relink")
    def relink(media_id: str):
        library.lookup(media_id)
        return choose(media_id)

    def playback_file(media_id, proxy):
        path, info = library.resolve(media_id)
        if proxy:
            path = jobs.artifact(media_id)
            if not path:
                raise HTTPException(404, "No playback copy available.")
        return path, info

    @app.api_route("/api/v1/media/{media_id}", methods=["GET", "HEAD"])
    def stream(media_id: str, proxy: bool = False):
        path, info = playback_file(media_id, proxy)
        return FileResponse(path, media_type="video/mp4" if proxy or info["native"] else "application/octet-stream")

    @app.get("/api/v1/media/{media_id}/frames")
    def frames(media_id: str, at_us: int, proxy: bool = False):
        path, info = playback_file(media_id, proxy)
        if not 0 <= at_us <= info["duration_us"]:
            raise HTTPException(422, "Frame time outside this recording.")
        return frame_times(path, at_us)

    @app.get("/api/v1/media/{media_id}/reference")
    def tracks(media_id: str):
        row = library.lookup(media_id)
        if not row["demo"]:
            raise HTTPException(404, "No reference tracks for this recording.")
        library.source(row)
        return reference()

    @app.post("/api/v1/matches/{media_id}/proxy")
    def submit(media_id: str):
        return jobs.submit(media_id)

    @app.get("/api/v1/jobs/{job_id}")
    def status(job_id: str):
        return jobs.get(job_id)

    @app.post("/api/v1/jobs/{job_id}/cancel")
    def cancel(job_id: str):
        return jobs.cancel(job_id)

    @app.get("/api/v1/matches/{media_id}/bookmarks")
    def bookmarks(media_id: str):
        return library.bookmarks(media_id)

    @app.post("/api/v1/matches/{media_id}/bookmarks")
    def save(media_id: str, bookmark: Bookmark):
        library.add_bookmark(media_id, bookmark.time_us, bookmark.label)
        return library.bookmarks(media_id)

    @app.delete("/api/v1/matches/{media_id}/bookmarks/{bookmark_id}")
    def delete(media_id: str, bookmark_id: str):
        library.delete_bookmark(media_id, bookmark_id)
        return library.bookmarks(media_id)

    if DIST.is_dir():
        app.mount("/", StaticFiles(directory=DIST, html=True))
    return app
