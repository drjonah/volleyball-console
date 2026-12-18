# Volleyball Console

[Agent assignments](docs/AGENT_TASKS.md) · [Data contracts and test cases](docs/CONTRACTS.md) · [Reference setup](README.md)

## What a successful run looks like

Choose one continuous indoor 6v6 recording on the Mac and press **Analyze**. Assume a fixed corner or sideline camera, no readable scoreboard, optional audio, and no roster. The default workflow runs offline after installing the app and model weights. All databases and project files stay on the Mac or a user-selected local drive. No account, hosted service or API key is required.

The first useful result is a list of playable rallies grouped into proposed sets. Open a rally while later ones process. Toggle player labels, the ball trail and an estimated overhead court. Click a contact to jump to the action. Review uncertain calls and open any statistic to see the rallies behind it.

**Completion test** — Import a previously unseen match, find every serve, review the exceptions, and recover an auditable set-by-set team box score. The owner should never have to draw the ball path or mark all 12 players frame by frame.

## What Game 5 established

The annotated replay in the repository is a visual reference. Use the original synced recording for analysis. The rendered version repeats three plays in slow motion and already contains tracking graphics.

| Prototype observation | Consequence for the application |
| --- | --- |
| Player locations were manually marked on 46 frames and interpolated. | Build and measure player detection and identity tracking independently of the replay UI. |
| The color filter produced multiple candidates on 391 of 577 frames from first visible toss to bounce. There were no candidates on 16 frames. | Score competing paths across time. Test a small-ball model for gaps and ambiguous scenes. |
| The ball path used hand-placed anchors, and overhead flight used estimated depth. | Keep image coordinates and estimated court coordinates separate. Never use the overhead graphic to adjudicate a close landing. |
| At 7.21 s a diving defender briefly obscures the ball. Around 16.98 s the ball changes direction at the tape. The final point was unclear. | Test occlusion, a direction change without a player touch, and an unresolved result. An unknown winner must be valid. |

These are observations from one manually assisted example. It can test playback and catch regressions. It cannot establish accuracy on new games.

## The processing sequence

1. **Index the recording.** Store a file reference, fingerprint, presentation timestamps, dimensions, orientation and audio availability. Validate decode and seeking. Let the user relink a moved file. Preserve the original media and its audio clock. Use timestamps even when frame rates vary.
2. **Locate the court.** Propose sidelines, end lines, attack lines and net using multiple frames. Preview the projected lines. If alignment is poor, let the user mark visible intersections once. Accept partial courts and off-screen servers. Recalibrate after a camera move. Disable the map where calibration fails and keep video playback available.
3. **Find play before doing expensive tracking.** Scan low-resolution video for service formations, tosses, coordinated movement, stops and resets. Fuse audio peaks with motion when audio exists. Keep pre-serve and post-play context, including the next server. Mark uncertain stretches for review so a quiet serve or an ace cannot disappear silently. Retain the complete source timeline.
4. **Analyze each rally at source timing.** Decode a short window into memory. Track players on both sides, follow several plausible ball paths and refine contacts using surrounding frames. Save results per rally. Prioritize the rally the user opens. Resume interrupted jobs from the last completed unit.
5. **Interpret events.** Associate changes in ball velocity with hands, forearms, the net and floor. Use sound to refine timing. Allow block touches, deflections, free balls, missed detections and an unknown actor. Store evidence for competing interpretations. A sound or a change of direction alone cannot establish a hit.
6. **Reconcile the match.** Combine rally outcomes, next serves, breaks and end changes. Generate proposed set boundaries and a queue of decisions that affect the score or stats. Recompute affected totals after each correction.

## Tracking and visualization

| Layer | First implementation | Failure behavior |
| --- | --- | --- |
| Players | Local person detector, motion and appearance matching, side constraints and forward/backward checks after overlaps. Use the floor contact point for the map. | Keep anonymous IDs stable within a rally. Mark uncertain reappearances. Allow splitting or joining tracks. Do not force six detections when a player is off screen. |
| Ball | Combine motion, color and a small-object detector over consecutive frames. Rescore paths using continuity, plausible speed and changes near contacts. Inspect full-resolution crops where needed. | Solid trail for observed positions, dashed for short estimates, gaps for lost tracks. Never draw straight through an unseen contact as if it were observed. |
| Court | Project player floor positions using court lines. Show estimated ball travel between supported locations. | Mark airborne ball position as approximate. Suppress uncertain segments. Do not promise measured ball height, speed or line calls. |
| Playback | Render overlays from timestamped data over the source. Support frame stepping, speed, looping and synchronized overhead view. | Seek against the same clock for video, map and events. Render an annotated MP4 only on export. |

Team A and Team B persist through the match. Near and far are camera positions that can change. Player IDs are scoped to a rally. A player labeled 4 in two rallies need not be the same person. No season or individual totals until cross-rally identity is separately validated.

## Scoring without a scoreboard

For ordinary rally scoring, the next serving team is strong evidence for the previous winner **within an uninterrupted set**. Determine team identity after accounting for side changes. Confirm against the final contact, visible faults, the ball landing and player reactions. Keep the inferred winner separate from the reason for the point.

| Situation | Decision |
| --- | --- |
| Ending and next serve agree, with uninterrupted coverage | Propose the point and keep both timestamps. |
| Landing hidden but next serve clear | Infer the likely winner if continuity is reliable. Leave the finish type unknown unless supported. |
| End of set, missing footage, replayed point, ambiguous fault, conflicting evidence or unclear sides | Offer a short replay of the ending and next available setup. Ask for Team A, Team B, no point, or unresolved. |
| Long pause or teams swap ends | Propose a break. Check for a timeout or mid-set switch before starting another set. Treat score targets as configurable clues. |
| Recording starts mid-set or skips rallies | Show observed points separately. Allow a known score checkpoint. Never invent plays to fill a gap. |

An unresolved point makes subsequent running scores provisional until corrected or anchored. A confirmed set total does not identify the missing statistical events. Allow a side correction to apply from a chosen time. Preserve the original inference and every user override across reruns.

## Team statistics and review

Start with per-set and match totals for rallies, rally duration, observed points, serves, service runs, side-out rate and serve-point rate. Show the underlying counts and unresolved opportunities. For example, report 8 wins from 12 resolved receptions, with 2 pending. Exclude no-point rallies from scoring denominators.

Add aces, service errors, attack attempts, kills, attack errors, hitting percentage, blocks, digs and assists as each event type passes evaluation. Use a versioned scoring guide and test ambiguous cases. A point for one side does not automatically give its attacker a kill. A defensive save is not automatically a statistical dig. Suppress rates with zero denominators.

**Review order**

1. Missing or merged rallies, set boundaries and side assignments.
2. Point decisions that change the running score or serving sequence.
3. Events that change a statistic. Show the relevant contact with its lead-in and follow-through.
4. Optional visual refinements. A purely cosmetic tracking gap should not block scoring.

Every aggregate opens its contributing clips. Keep machine proposals, accepted decisions and unresolved events distinguishable. Support undo, rerun one rally, CSV team totals, timestamped JSON and selected highlight exports.

## Architecture decisions

Target the M2 MacBook Air with 16 GB of memory. Measure sustained throughput on this device before promising a completion time. Use FFmpeg for media access and export, OpenCV for geometry and motion, and locally installed detector weights. Compare hardware acceleration with CPU on identical inputs.

- **Local web app.** One launch command starts a loopback-only FastAPI service, a single worker and a browser UI built with React, TypeScript and Vite. Bundle all UI assets locally. The service owns the file picker and serves media by opaque ID. Keep the original file in place and avoid sending it through a browser upload.
- **Local storage.** Default to `~/Library/Application Support/Volleyball Console/` for SQLite, project artifacts, cache and model files. Allow moving the data directory to an external disk. Keep durable annotations and accepted edits separate from regenerable cache. A project backup includes a consistent database snapshot, referenced artifacts and the source fingerprint. Clearly indicate that original footage must be retained separately.
- **Incremental results.** Playback works immediately after import. Indexing and team scoring can progress while advanced tracking is incomplete. Show stage status and the exact coverage of each statistic. Use one analysis job at a time initially. Stream frames and discard temporary crops. Check disk space before proxies and exports. At the sample bitrate, one hour of footage alone takes about 1.5 GiB.
- **Corrections.** Save user edits as a separate revision history. Reprocessing may propose a different event but cannot overwrite a review decision. Repair the affected interval and show downstream changes.
- **No scoreboard assumption.** Use anonymous IDs per rally and persistent team IDs. Keep the next-serve logic independent of successful ball tracking so a lost ball cannot by itself erase a rally.

## First releases

| Release | What the user can do | Main tasks |
| --- | --- | --- |
| Reference viewer | Open the original recording locally and inspect the Game 5 overlays frame by frame. | 01–03 |
| Film room | Import an uncut set, skip downtime, repair boundaries, filter by server or result and review the team score. | 04, 06, 08 |
| Automatic replay | Compare automatic tracking with reviewed footage, inspect uncertain contacts and export annotated highlights. | 05, 07, 09, 10, 12 |
| Match analysis | Reconcile multiple sets, inspect team stats, rerun selectively and restore a project offline. | 11, 13 |

Develop the film room and automatic tracking in parallel after the viewer foundations. Task dependencies and phase exits are in the assignment guide. Each release must meet its applicable checks. Experimental features remain labeled until measured.

## Optional LLM experiment

Consider task X only after recording a recurring error class, such as distinguishing an attack from a free ball, and measuring the local baseline. Start with structured event summaries. Remote analysis is off by default and explicitly enabled per project. Show the exact payload before sending anything, including any requested short media excerpt. Never send the full match, local database or personal paths automatically. Keep credentials out of project files and logs.

An LLM returns a proposed label, cited source times and an option to abstain. Validate the response locally and require review before changing totals. API failure, lack of a key or a spending limit must leave the local results available. Compare against the same clips without assistance and retain the option only if it reduces review effort without increasing incorrect accepted calls.

## Proposed acceptance targets

These are engineering goals. Performance is unmeasured. Use 10–20 varied rallies for an initial tracking pilot. Tune on development clips, then freeze the pipeline and evaluate on a separate recording. Keep easy plays, crowded net exchanges, dives, short points, off-screen serves and silent clips in the test mix.

| Measure | Initial target |
| --- | --- |
| Rally detection | At least 95% precision and 95% recall before edits, matching each rally once with start and end within 1 second. Count split and merged rallies separately. |
| Ball tracking | Center within one apparent ball diameter on at least 90% of independently marked visible frames. Count missed frames as failures. Report false tracks during occlusion separately. |
| Player tracking | At least 95% of visible on-court player samples correctly located within 1 m where court positions can be checked. At least 90% of rallies free of ID swaps. |
| Contact timing | At least 90% precision and recall within 0.10 s of verified contacts. Report action type and team attribution separately. |
| Scoring | At least 98% correct among automatically assigned winners with at least 85% of eligible rallies assigned. Report abstentions. After review, match the manual score on fully recorded sets. |
| Advanced stats | Report precision, recall and sample count per event type. Keep unvalidated categories in review mode. |
| Usability | Aim for under five minutes of human review per set. Record actual review time, processing time per minute of video, peak memory and disk use. |

**Next test recording** — One continuous unedited set from before the first serve through the final point, including downtime. Keep a different set or match untouched for evaluation. If only one recording is available, hold out a contiguous section and label the findings preliminary.
