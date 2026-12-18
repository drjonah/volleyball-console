# Agent assignments

Use one numbered task per assignment. The [product plan](../PLAN.md) defines the outcome. The [contracts](CONTRACTS.md) define the boundaries between assignments. Schedule tasks by their prerequisites.

**Current state** — The [MVP handoff](MVP.md) covers local playback (01), offline evaluation (02) and synthetic replay (03). The native Mac checks and private Game 5 viewer integration are pending. Complete those checks before closing Phase 1.

## Dispatch order

| When ready | Assign | Demonstration |
| --- | --- | --- |
| Starting point | 01 app and 02 evaluation in parallel | Open a local video and score a deliberately flawed prediction file. |
| After 01 and 02 | 03 viewer, 04 indexing and 05 geometry | Seek to a rally, inspect a reference contact and check the court lines. |
| After 03 | 09 ball tracking, plus 06 editor when 04 is ready and 07 players when 05 is ready | Play an unseen rally and compare predictions with reviewed footage. |
| After 06 | 08 scoring | Correct a missed point without waiting for full tracking. |
| After 04, 05, 07 and 09 | 10 events | Explain a ball deflection and show the evidence. |
| After 10 | 12 rendering and, once 08 is ready, 11 analytics | Click a stat, inspect the underlying play and export it. |
| After 08, 11 and 12 | 13 integration | Process and restore a full match offline. |

The film room can ship for testing independently of advanced analysis. X is an opt-in experiment outside this sequence.

## Working agreement

- Read existing work and the handoff from each prerequisite. Reuse working components. Keep changes inside the owner's area, including tests. The service owner integrates shared routes and migrations. Agree on any contract change before another agent depends on it.
- Each assignment delivers running code, tests, a reproducible command and a short handoff. Test with generated fixtures first. Private footage, model weights, local databases and machine-specific paths stay out of Git.
- A task can pass functional checks while its accuracy is still experimental. Mark an unavailable real-footage test **pending**. Never count reference playback, mocked inference or a hand-labeled clip as proof of automation.
- Keep development and evaluation data separate. No hard-coded Game 5 times, shirt colors, coordinates or identities in production logic. Test the offline path without credentials.
- When tasks run concurrently, keep feature code and tests separate. One integration owner merges shared changes and runs the phase checks. Run performance measurements alone on the target Mac.

## Phase 0 — Reference and scope

**Ready locally.** Run `python3 tools/check_game5.py` per the [setup guide](../README.md). The original video is the only analysis input. The annotation file is a viewer reference. The rendered replay is a visual comparison. The check verifies file identity. Tracking quality requires separate evaluation.

## Phase 1 — First playable result

### 01 — Local import and playback · Application agent

**Needs** Phase 0 setup instructions. **Owns** app shell, server, SQLite migrations, media access and local launch scripts.

- Provide one local start command. Open a system file picker on the Mac, register a recording by reference, probe it, and add it to a persistent match list. Serve seekable media by ID. Implement the minimal job and artifact interfaces in the contracts.
- Show playback, source duration, import failures and missing files. Detect incompatible source decoding and offer a bounded playback proxy with a storage estimate.
- **Pass** with network disconnected after setup. Import twice without duplicating footage, seek near the end, restart and reopen. Move a test file and relink it. Reject a fingerprint mismatch and an unregistered media request. Test a read-only source volume.
- **Handoff** launch command, local data location, supported codecs tested, example API responses and migration instructions.

### 02 — Evaluation kit · QA agent

**Needs** Phase 0 setup instructions. **Owns** evaluation tools, synthetic fixtures and test data manifest format.

- Create tiny deterministic examples for a silent clip, variable timestamps, missing tracks, overlaps, a net deflection, a camera cut and an unresolved ending. Supply a label template for independently reviewed footage. Implement one-to-one interval and event matching, track errors, abstentions and timing measurements.
- **Pass** with deliberate errors. Duplicate detections lower precision, missing events lower recall, an ID swap is counted and a skipped point lowers coverage. Blank predictions cannot score as a perfect run. Reject train/test overlap by source and time range.
- **Handoff** one command to score saved predictions, a sample report with denominators and a manifest separating development from held-out material.

### 03 — Synchronized replay · Viewer agent

**Needs** 01, 02. **Owns** replay UI, reference adapter and frontend synchronization tests.

- Implement play, pause, speed, frame stepping, loop, event jump and independent toggles for IDs, trails and map. Use the presented frame's media time. Handle letterboxing, resizing and fullscreen. Distinguish reference from predicted results.
- **Pass** the four Game 5 checks in the contracts within one source frame after seeking in both directions. After frame 621, keep playing without inventing positions. Check silent playback and variable timestamps with synthetic media.
- **Handoff** a working reference viewer and a procedure for comparing two track revisions.

**Phase exit** — Demonstrate a fresh local launch, persistent import and frame-accurate reference playback. A synthetic demonstration may proceed without the private source, but keep the Game 5 check open.

## Phase 2 — Indexing and calibration

Tasks 04 and 05 can proceed together after 01 and 02. Use 03 for visual verification before closing the phase.

### 04 — Find rallies · Media agent

**Needs** 01, 02. **Owns** media indexing, bounded worker execution and rally segmentation.

- Scan low-resolution frames and optional audio. Retain candidate starts, ends, nearby setup, uncertain gaps and possible camera changes. Save time ranges against the original. Support cancellation, restart and priority for the selected rally.
- **Pass** by preserving a short ace, separating two close rallies, ignoring an isolated clap and handling an off-screen server. Kill and restart the worker without duplicate rallies. Measure precision, recall, false splits and merges on an unedited set before edits.
- **Handoff** rally proposals, coverage gaps, runtime and storage report. Continue on generated cases if the full set is unavailable.

### 05 — Court geometry · Calibration agent

**Needs** 01, 02. **Owns** calibration backend and court alignment editor.

- Estimate court alignment per stable camera interval. Let the user correct visible line intersections once. Detect movement and invalidate only the affected mapping. Provide both image and court coordinates for floor points.
- **Pass** on held-back line intersections, partial views and a changed camera. Report projection errors, suppress an unreliable map, and preserve ordinary playback and image-space tracks.
- **Handoff** calibration revision, validity intervals, quality diagnostics and test coordinates.

**Phase exit** — Play a proposed rally directly from the source and inspect a court preview. A calibration failure must leave the rally index usable.

## Phase 3 — Film room and tracking

The scoring path 06 → 08 and vision path 07 + 09 → 10 can run independently. The first two tracking tasks can share a decoder interface but each owns its own detector and outputs.

### 06 — Rally and set editor · Review agent

**Needs** 03, 04. **Owns** film room, timeline editing and side assignment.

- Build set navigation, continuous-play and skip-downtime modes. Add, trim, split, merge and undo rallies. Mark breaks, side switches and score checkpoints separately. Preserve access to all skipped footage.
- **Pass** by recovering a missed rally from a gap, splitting a merge, moving a set boundary and undoing changes after restart. A stale track artifact must never appear on the wrong rally.
- **Handoff** reviewed interval revisions and team-to-side history for the scoring agent.

### 07 — Anonymous players · Player tracking agent

**Needs** 02, 03, 05. **Owns** person detection and tracking.

- Track visible participants within each rally. Filter spectators, handle players off court, maintain continuity through crossings and distinguish image position from projected floor position. Test a local detector on CPU and available acceleration. Document weights, license, size and setup.
- **Pass** by displaying predicted IDs independently of the reference. Report visible-player recall, location error, false positives and identity swaps on crossings, dives, jumps and crowded net plays. Mark unresolved identities.
- **Handoff** time-indexed tracks, known failure clips and measured memory use.

### 08 — Score reconciliation · Scoring agent

**Needs** 06. **Owns** result proposals, review queue, running score and basic team statistics.

- Establish an editable serving team per rally. Use service setup and direction when available, request review when unknown. Check the next serve against continuity, sides and observed outcome. Show ending and next setup together. Support Team A, Team B, no point and unresolved.
- **Pass** the scoring cases in the contracts and trace each number to its contributing clips. Score edits must update dependent totals without invoking a detector. On real footage compare with an independent tally before and after review.
- **Handoff** a usable film room even if advanced tracking is unavailable. Publish assignment accuracy, coverage and review time separately.

### 09 — Ball trajectory · Ball tracking agent

**Needs** 02, 03. **Owns** ball candidates, path selection and visibility state.

- Begin with motion and color plus temporal continuity. Compare a small-ball detector if needed. Score competing paths over multiple frames, handle long absences and preserve observed, estimated and missing states. Keep ball detection usable without calibration.
- **Pass** independent visible-frame evaluation and occlusion checks. Inspect a dive, tape contact, a similar-colored distraction and a ball exiting the frame. Report center error, missed balls, false trails and throughput.
- **Handoff** image-space samples, change-of-direction candidates and reproducible model or algorithm settings.

**Phase exit** — Demonstrate corrected team scores and, separately, real automatic tracks on new footage. Record which measurements remain below the plan's release targets.

## Phase 4 — Contact interpretation, analytics and export

### 10 — Contact sequence · Event agent

**Needs** 04, 05, 07, 09. **Owns** multimodal event recognition and contact evidence.

- Align path changes, player proximity, poses where available, audio transients and net geometry. Infer serve, pass, set, attack, block, deflection and floor events with unknown actions allowed. Link clips and alternate interpretations. Derive approximate overhead flight only between supported anchors.
- **Pass** by distinguishing tape from a touch, keeping a block separate from the following contact and handling silent audio and an obscured defender. Score timing, action, team and actor separately. A contact detector cannot award a point by itself.
- **Handoff** versioned event stream, evidence links and a confusion table.

### 11 — Team box score · Analytics agent

**Needs** 08, 10. **Owns** scoring definitions, stat derivation, filters and evidence lists.

- Deliver services and attacks first, then digs, blocks and assists. Record the chosen scoring conventions and tests. Support per-set and match summaries, drill-down to clips, pending counts and breakdown by serve or receive. Add maps only for calibrated intervals.
- **Pass** the statistics cases in the contracts. Review a kill changed to an opponent error and show all dependent changes. Compare each category against reviewed footage and label unvalidated categories separately.
- **Handoff** scoring guide version, test cases, per-category results and unresolved classes.

### 12 — Annotated export · Rendering agent

**Needs** 03, 10. **Owns** export jobs, local file generation and audio synchronization.

- Render one rally or a selected playlist with optional overlays, map, waveform, event labels and slow-motion highlights. Export structured tracks and events. Consume the same resolved timeline as playback. Add team CSV once 11 lands.
- **Pass** by checking source-time alignment at the four reference events, A/V sync across cuts, legible resized labels, silent input, canceled export and insufficient free space. Never replace the source.
- **Handoff** example export procedure, validation report and output size estimates.

**Phase exit** — Select a set, filter its attacks, jump to evidence for a statistic, correct the call and export the updated selection. Keep unvalidated labels visibly provisional.

## Phase 5 — Match acceptance and iteration

### 13 — Offline release check · Integration agent

**Needs** 08, 11, 12. **Owns** packaging, backup, restore and release evaluation.

- Run a complete unseen match on the target Mac offline, including a restart, an intentional correction, a selective rerun and a local backup restored into a clean data directory. Verify no unexpected network access. Check that missing media can be relinked.
- **Pass** only against recorded results for the [quality targets](../PLAN.md#proposed-acceptance-targets). Report gaps by category, peak disk and memory use, wall time per hour of recording, manual review time and outstanding failures. Keep a limited release available if advanced features miss targets.
- **Handoff** versioned benchmark report, installation and recovery instructions, and the highest-impact next experiment.

### X — Optional LLM evaluation · Experimental agent

**Needs** a measured error class from 08, 10 or 11. **Never a release dependency.**

- Choose one ambiguity, run a local baseline and test the adapter with mocked responses first. Follow the [optional API policy](../PLAN.md#optional-llm-experiment). A live comparison requires explicit project opt-in, a payload preview and a cost limit.
- **Pass** malformed output, absent credentials, timeout, over-budget and offline tests. Compare paired results for incorrect calls, review minutes and cost. Treat model output as an additional suggestion only.
- **Handoff** keep or remove recommendation with measurements. Never require a remote service for normal playback, indexing, scoring or export.

## Iteration and handoff

After each real-footage run, rank errors by incorrect points first, review time second and visual quality third. Save the smallest useful regression case locally. Change one component at a time. Compare against the previous frozen configuration on the same development material. Once an evaluation clip informs a change, move it into development and reserve fresh footage for the next independent check.

Return this short record with every assignment.

- Task ID, status and demonstrated user outcome
- Changed files, data migrations and affected interfaces
- Commands run, evidence, sample counts and before/after measurements
- Known failures, pending checks and reproduction times in the source
- Next unblocked task IDs and what the next agent can reuse
