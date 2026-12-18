# Volleyball Console

Local match review for indoor 6v6. Open a single recording, jump to any rally, inspect synchronized tracks and trace team statistics back to the film.

**Status** — Planning and a manually assisted reference replay. The web app and automatic analysis engine are still to be built.

- [Product decisions and quality targets](PLAN.md)
- [Phases and agent assignments](docs/AGENT_TASKS.md)
- [Data contracts and test cases](docs/CONTRACTS.md)

## Start here

The first implementation assignment is **01 — Local import and playback**. Agents can use the following prompt with any numbered task.

> Read PLAN.md, docs/AGENT_TASKS.md and docs/CONTRACTS.md. Implement task 01 only. Check its prerequisites, run its acceptance tests, and return the handoff described in the task guide. Preserve unrelated work and private media.

## Check the private Game 5 example

Run `python3 tools/check_game5.py` from the project root. It verifies the exact source and annotation files with the Python standard library. It does not install dependencies, access the network or run a detector.

| File | Purpose |
| --- | --- |
| `~/Downloads/vball-clip-1.mp4` | Original synchronized recording, 779 frames. Read it in place. |
| `.local/game5/Game5-Tracks.json` | Local reference annotations through the first bounce. |
| `example-clipped.mp4` | Visual reference only. Its 1,217 frames include burned-in overlays and repeated slow motion. |

On another machine or worktree, point the check at the two original files with `--source PATH --tracks PATH`. The private files are excluded from Git. Use generated examples for automated tests without access to the recording. Record the private playback test as pending until the files are available.
