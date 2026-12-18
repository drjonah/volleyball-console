# Playback MVP handoff

Start with [the launch instructions](../README.md). The first run creates a synthetic rally when the library is empty and no recording was supplied. The app runs one FastAPI process on 127.0.0.1, a single local conversion worker and a locally built React player.

## What works

| Task | Result | Remaining check |
| --- | --- | --- |
| 01 · Import and playback | Register by reference, deduplicate, stream byte ranges, create a bounded playback copy, reopen and relink. Store named bookmarks per recording. | Native picker on macOS, a mounted read-only drive and an offline session on the target Mac. |
| 02 · Evaluation | Generate silent variable-rate MP4s, validate split separation and score saved predictions. See [commands and sample report](../evaluation/README.md). | Independently reviewed real footage for any future accuracy claim. |
| 03 · Synchronized replay | Step through actual timestamps, loop, change speed, jump to bookmarks, view independent synthetic player IDs, trail and map. | Private annotation adapter, revision comparison and Game 5 checks at frames 65, 216, 509 and 621. |

The generated positions come from the same scene as the synthetic video. The viewer uses the browser's presented media timestamp when supported. Its fallback uses playback time. The reference endpoint is available only for the generated sample. Importing real video does not attach demo positions to it. The private recording and annotation file were unavailable in Cloud. Keep the phase exit open.

## Storage and migration

The data directory contains `library.sqlite3`, the generated demo when used, and `proxies/`. The first launch creates schema version 1 and initializes the job table. No manual migration is needed from the planning checkout. A newer schema version is rejected. Stop the process before copying the directory. Keep the source recordings with their original contents. A database copy alone cannot restore the original film.

The library stores the local path, file identity, SHA-256, dimensions, orientation and stream clocks. It verifies the fingerprint on import and relink, and checks file identity, size and modification time before serving media. A proxy job is scoped to a recording, fingerprint, duration and encoder version. Its only checkpoint is the whole recording. An interrupted encode restarts on launch. The worker checks disk space first, validates the temporary file and publishes it atomically. The size bound is 500,000 bytes per second plus 8 MiB.

## Local API

All paths below are relative to `/api/v1`. The app checks the exact loopback host and origin. Writes require the same origin and the header `X-Volleyball: 1`. The picker runs on the host. The browser never submits a local path. Each recording is one match in this version, so both use the same opaque ID.

| Operation | Example result |
| --- | --- |
| `POST /matches` or `POST /matches/{id}/relink` | `{"id":"…"}` or `{"id":null}` on picker cancellation |
| `GET /matches` | Array of entries including name, duration_us, dimensions, codecs, availability error, proxy_bytes and latest job |
| `GET` or `HEAD /media/{id}` | Original bytes, or the completed MP4 with `?proxy=true`. A satisfiable byte range returns 206. |
| `GET /media/{id}/frames?at_us=500000` | Sorted window of presentation times in integer microseconds. Add `&proxy=true` for the copy. |
| `GET /media/{id}/reference` | Demo width, height and timestamped synthetic samples in source pixels and court meters |
| `POST /matches/{id}/proxy`, `GET /jobs/{job}`, `POST /jobs/{job}/cancel` | Job including id, media_id, status, progress from 0 to 1, attempt, error and artifact_id |
| `GET` or `POST /matches/{id}/bookmarks` | Ordered array of bookmarks. Example POST body is `{"time_us":4700000,"label":"First attack"}`. |
| `DELETE /matches/{id}/bookmarks/{bookmark}` | Updated bookmark list |

Unknown IDs return 404. A moved source, failed fingerprint check or unreadable video returns 409. Back-to-back frame steps reuse a small window of timestamps from ffprobe. Holds longer than eight seconds may lack a neighboring frame in that window.

## Checks and reproduction

- A clean source export passed `./setup.sh`, including TypeScript and the Vite build. On Linux with Python 3.12, Node 24 and FFmpeg 7.1, `.venv/bin/python -m unittest discover -v` passed 32 tests across the app and evaluation kit.
- Tested generated H.264 MP4, rotated and silent video, MPEG-4 Part 2 AVI conversion and variable-rate FFV1/PCM MKV conversion to H.264/AAC. The latter retained video timestamps and a 250 ms audio offset within one AAC packet. Read-only tests used file and directory permissions. API tests injected a picker and exercised actual media files.
- The separate browser test requires Python Playwright and a local Chromium or Chrome build with H.264 support. Run `python3 tests/browser_smoke.py` after setup from a Python environment with Playwright installed. It starts and stops the built app with a fresh temporary library. It passed in Chromium across three launches. Checks include four synthetic event jumps in both directions, fullscreen and resized overlays, bookmark persistence, stepping from 0.6 to 0.8 seconds and back, playback after conversion, a moved file and no external page requests.
- The deliberately flawed development predictions produced 2/3 rally precision, 3/4 event recall, two player identity switches and 0/1 point coverage. These numbers test the scorer.

## Next work

Complete 03 with the original pair on the Mac. Run the [identity check](../README.md#check-the-private-game-5-example) before inspecting the legacy schema. Compare reviewed track revisions at the same source timestamps and verify that the overlay stops after frame 621 while playback continues. Tasks 04 and 05 can reuse the evaluation fixtures, media metadata and job lifecycle. No match analysis is performed by the current worker.
