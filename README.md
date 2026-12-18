# Volleyball Console

Review indoor volleyball video on your computer. Open a recording, slow it down, step through a contact and save a bookmark. The library and bookmarks survive a restart. Your recordings stay in place.

**Current scope.** The built-in practice rally has synchronized player IDs, a ball trail and a court map. These come from the synthetic animation. Your own recordings support playback and bookmarks. Automatic tracking, rally detection and scoring are still planned.

## Run on your Mac

Use Python 3.11+, Node 22.12+ with npm, and FFmpeg 6.1+ with ffprobe and the libx264 encoder. For example, with Homebrew you can run `brew install python node ffmpeg`. In the repository root on the `development` branch, run the following commands.

```sh
./setup.sh
./run.sh
```

Setup downloads dependencies and builds the web UI. Run it once and again after dependency changes. For subsequent offline sessions use **`./run.sh`**. It opens the local player in your browser. Stop the service with Ctrl+C in that terminal.

1. On a fresh library, wait a few seconds for the 12-second **Practice rally**. Jump to **First attack** and toggle **Player IDs**, **Ball trail** or **Court**.
2. Use **Import recording** to choose a local video. The initial check reads the file to compute its SHA-256 fingerprint. Importing identical footage reuses the same entry. If the browser needs a playback copy, review the storage estimate and choose **Create playback copy**.
3. Press **Space** to play or pause and **←** or **→** to step through frames. Select a speed or loop the recording. Press **B** or **Add bookmark**, name the moment and save. Select a bookmark to jump back.
4. If a recording moves, choose **Relink file** and select the same recording. A different fingerprint will be rejected.

The player binds to the loopback interface. Use a current browser with H.264 support. No account, API key, upload or internet connection is needed for playback. On a Linux desktop the picker uses Tk. You can also register a video directly when starting the app.

```sh
./run.sh --import "/path/to/your match.mp4"
```

The library lives in `~/Library/Application Support/Volleyball Console/` by default. Keep the original recordings separately. Use `--data-dir PATH` for another library, `--port 8766` if the default port is busy, or `--no-browser` to skip opening a window.

## Development

```sh
.venv/bin/python -m unittest discover -v
npm --prefix web run build
```

The test suite uses generated recordings. Rebuild after editing the UI and reload the page. Restart the service after Python edits.

- [MVP handoff, browser checks and API examples](docs/MVP.md)
- [Offline evaluation kit and sample results](evaluation/README.md)
- [Product decisions and quality targets](PLAN.md)
- [Phases and agent assignments](docs/AGENT_TASKS.md)
- [Data contracts and test cases](docs/CONTRACTS.md)

## Check the private Game 5 example

Run `python3 tools/check_game5.py` from the project root. It verifies the exact source and annotation files with the Python standard library. It does not install dependencies, access the network or run a detector.

| File | Purpose |
| --- | --- |
| `~/Downloads/vball-clip-1.mp4` | Original synchronized recording, 779 frames. Read it in place. |
| `.local/game5/Game5-Tracks.json` | Local reference annotations through the first bounce. |
| `example-clipped.mp4` | Visual reference only. Its 1,217 frames include burned-in overlays and repeated slow motion. |

On another machine, point the check at the two original files with `--source PATH --tracks PATH`. The private files are excluded from Git. Use generated examples for automated tests without access to the recording. Record the private playback test as pending until the files are available.
