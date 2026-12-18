# Interfaces and acceptance examples

These are proposed version 1 agreements for [agent assignments](AGENT_TASKS.md). They define what components exchange. Keep implementation details private to each component. Document changes here and update consumer tests in the same change.

## Local boundaries

- The browser talks to a loopback-only service on the same origin. Check host and origin, protect state-changing actions and avoid arbitrary path parameters. A picker opened by the local process registers a file. Only registered IDs may be streamed. Do not expose a local filesystem browser over HTTP.
- Use one authoritative SQLite database in the local data directory for metadata, revisions, queues, edits and configuration. Use compressed local files for large arrays and regular files for media, exports and model weights. No remote database, telemetry or remote assets on the normal execution path.
- Keep original media read-only. Stream by byte range. Proxy playback must preserve a mapping to the source clock. Measure disk requirements before materializing a proxy, model or export. Evict only regenerable cache. A backup must remain usable without its cache.
- Run one bounded worker initially. A job key includes media fingerprint, source interval, stage, input revisions and algorithm/configuration versions. Claim work atomically. Write to a temporary file, validate and rename it before publishing its reference in a transaction. Recover abandoned work on restart. Never display partial results as complete.

## Shared records

Use opaque identifiers for entities. Use integer microseconds on the original presentation timeline relative to playback start, including the original A/V offset. Keep native presentation timestamps and time base available for exact seeking. Intervals include their start and exclude their end. Frame numbers are zero-based diagnostics. Convert legacy Game 5 frame numbers using its exact rational frame rate.

| Record | Required meaning |
| --- | --- |
| Media | ID, local-only locator, fingerprint, duration, display dimensions, orientation, streams and time bases. |
| Match | ID, media ID, persistent team IDs A and B, ordered sets and revision. A partial match is valid. |
| Set | ID, match ID, interval, boundary status and optional score checkpoints. Side assignments have their own effective times. |
| Rally | ID, set ID, play interval, padded viewing interval, serving team if known, continuity to next rally, result and revision. Distinguish missing coverage from dead time. |
| Calibration | Media interval, revision, line correspondences, transform, residuals and validity. |
| Track sample | Timestamp, rally-scoped identity, object type, image position, optional court position, observation state, method and optional quality score. Keep team separate from identity. |
| Event | ID, rally ID, time, action, optional team and actor, evidence interval, alternatives, provenance and revision. A tape contact may have no actor. |
| Decision | Target ID and base revision, field, proposed value, effective value, provenance, review status, reason and superseded decision if any. Retain history. |
| Job and artifact | Job key, stage, state, attempted run, progress, latest checkpoint, artifact reference and error if any. |

**Coordinates.** Use full-resolution, upright source pixels with origin at top left. The ball uses its center. Players use an estimated floor contact point. Store optional court coordinates in meters from the far-left corner as viewed by the camera, across the 9 m width and toward the camera along the 18 m length. Values outside the court can be valid. Keep team orientation separate. Project only floor points directly. Mark any estimated airborne map position explicitly.

**States.** Use observed, estimated or missing for tracks. Missing samples have no coordinates. For rally results use team A, team B, no point or unresolved. Distinguish machine proposals, accepted estimates, reviewed decisions and reference examples. A quality score is optional. Do not label it a probability unless calibrated.

**Legacy import.** Map Game 5 labels 1–6 and A–F into rally-scoped player IDs. Keep the legacy lettering for display. These letters cannot identify a team by themselves. Treat manually interpolated player locations as estimates. Treat the entire file as a separate reference revision, including its unconfirmed ending.

## Service surface

Use a versioned local HTTP API. Filter heavy reads to the current interval. Share schema examples with the UI before splitting work. This is a minimal surface expanded by the owning task as needed.

| Owner | Initial operations | Failure case to test |
| --- | --- | --- |
| 01 | Register from picker, list matches, stream media, relink, submit job, read status, cancel | Missing or changed original, invalid range, repeated submit |
| 03 | Read timestamped tracks and events by rally and revision | No results yet, reference only, missing sample |
| 04–06 | Read proposals, coverage and calibration, revise intervals and sides | Overlapping play intervals, obsolete mapping, stale edit |
| 07, 09, 10 | Publish player, ball and contact artifacts using 01's job interface | Canceled run, invalid artifact, late result for an old revision |
| 08, 11 | Read review queue, apply or undo decisions, query totals and evidence | Conflicting decisions, partial score, empty denominator |
| 12, 13 | Enqueue export, create or restore backup | Low disk, interrupted write, missing source |

## Rerun and correction rules

| Change | Recompute | Keep |
| --- | --- | --- |
| One point decision | Dependent running score, runs and affected aggregates up to a valid checkpoint or set end | Source tracks and other reviewed calls |
| One action or actor | Dependent labels, stats, evidence and affected export revision | Unrelated rallies and primary visual detections |
| Rally split or merge | New intervals, adjacent next-serve links, affected tracks/events and totals | Previous revision. Reattach unambiguous edits by source time and flag conflicts. |
| Side change or set boundary | Team attribution, cross-boundary evidence and downstream totals | Raw positions and anonymous tracks |
| Calibration edit | Court projection and geometry-dependent inference | Image detections independent of the old mapping |
| New model or optional API suggestion | New proposal revision and affected dependents | Accepted edits, baseline revision and rollback path |

Require an expected revision on each edit. Reject stale writes and show the conflicting change. Never silently relocate a human decision to a different play. Undo appends a revision. Keep completed exports immutable and mark them outdated after a relevant change.

## Acceptance examples

Use generated cases for deterministic checks. Mark any real-film comparison separately. The scoring scenarios below are hypothetical.

| Case | Expected behavior |
| --- | --- |
| Game 5 frames 65, 216, 509 and 621 | Show serve, inferred ball during the dive, tape contact without an actor and ball down with unresolved winner. Never assign a kill by default. |
| A serves, landing hidden, B serves next in continuous play | Propose B if sides and continuity are reliable. Keep the reason unknown. |
| A serves, cut, then B serves | No inference across the cut. Preserve the gap for review. |
| Teams change ends mid-set | A becomes far after being near. The score remains attached to A. No new set without additional evidence. |
| Replayed point and final rally | Exclude the replayed point from scoring. Never borrow a server from the next set. |
| A receives 12 resolved serves and wins 8, with 2 more pending | Side-out rate is 8/12 or 66.7%, with 2 pending. If one pending reception becomes a loss, show 8/13 or 61.5% and 1 pending. |
| Point for A changed from a kill to a B handling error unrelated to an attack | Preserve A's point. Remove the kill, associated attack and linked assist. Recompute affected denominators and evidence. |
| 10 attempts, 4 kills and 2 attack errors | Hitting percentage is (4 − 2) / 10 = .200. With no attempts display unavailable. |
| One set has 1/2 successful side-outs, another 9/10 | Combine as 10/12. Do not average the two percentages. |
| Reanalysis after a user correction | Preserve the correction and show the alternative. If the target was split ambiguously, ask for review. |

## Measurement protocol

Freeze a manifest with source fingerprints, time ranges, annotation revision and split. The same play, replay and overlapping clips must remain in one split. Prefer separate matches. Label a sample of visible and occluded frames independently of model output. For confirmed decisions record how the result was verified. Do not force labels where the camera is inconclusive.

For each run record commit, model and configuration versions, clip counts, eligible examples, unscorable cases, errors, abstentions, wall time, review minutes, peak memory and temporary disk. Match each prediction to at most one verified event within the [target tolerances](../PLAN.md#proposed-acceptance-targets). Report scores before human intervention separately from corrected results. Report sample counts alongside percentages. A small pilot supports iteration, not a reliability claim.
