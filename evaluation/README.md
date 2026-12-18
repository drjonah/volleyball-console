# Task 02 · Offline evaluation

From the repository root, use Python 3.10+ and FFmpeg with libx264 and ffprobe.
The scorer itself needs only Python. Generate into a fresh directory to protect
earlier runs.

```sh
python3 -m evaluation.fixtures .local/eval
python3 -m evaluation.score .local/eval/manifest.json .local/eval/predictions.json --split development
python3 -m unittest discover -s evaluation
```

The generator writes two synthetic 12-second silent H.264 clips. Each has 108
frames at intervals of 100 and 200 ms. Two blocks cross, the ball disappears
and changes direction at the net, the view cuts, and the last point has no
verified winner. Open `.local/eval/clip0.mp4` in the player for a timing check.
The held-out variant reverses the ball's approach and changes the cut and player
positions. Both are **test fixtures**. They provide no evidence of detector
quality on actual matches.

## Sample run

The generated `predictions.json` deliberately contains errors. The command above
prints JSON with the following results.

| Measure | Development clip |
| --- | --- |
| Rally precision and recall | 2/3 and 2/2 |
| Event precision and recall | 3/4 and 3/4 |
| Mean absolute timing error | 80,000 µs across 3 matches, mean 26,667 µs |
| Correct actions among matched events | 2/3 |
| Player locations within 1 m | 10/10, with 2 identity switches in one exchange |
| Visible ball within one diameter | 3/4, plus a false track on 1/1 hidden samples |
| Winner coverage | 0/1, with 1 unscorable ending |

## Independent labels and saved predictions

1. Copy the generated manifest and [label template](labels.template.json) into
   local storage outside Git. Replace every example. Each manifest clip needs a
   unique `id`, original source `sha256` in lowercase, `start_us`, `end_us`,
   `revision`, `group`, `split` and `labels` path relative to the manifest.
   Use `development` for tuning and `held-out` for evaluation. Use separate matches
   when possible. Give replays and related excerpts the same group even across
   different source files. The scorer rejects shared groups and overlapping
   source intervals across splits. It trusts recorded hashes without reading
   footage. Freeze the manifest and labels before evaluating.
2. Review without seeing predictions. Use integer microseconds from source
   playback start, including A/V offset. Intervals exclude the end. Record the
   evidence for decisions in `verification`. Label all rallies and contacts in
   the interval. Use `A`, `B`, `no point` or `unresolved`. Omit unknown event
   attributes or use null. Mark sampled player floor contacts and ball centers
   in upright source pixels. Include court coordinates in meters when available.
   Mark an occluded ball as `missing` with no coordinates. Include one ball label
   per sampled ball frame and all reviewed players at sampled player times.
3. Save a prediction document with a `clips` object keyed by manifest clip ID.
   Each value has the same three arrays as the labels. Use the exact source
   timestamps for track samples and persistent anonymous IDs within each rally.
   Event actor comparisons require a common reviewed ID mapping. Absent clips
   and omitted arrays count as empty predictions. Score one split per file.
4. Record the inference commit, model, configuration, automatic or corrected
   stage, processing seconds, review minutes, peak memory and temporary disk use
   in the optional `run` object. The report carries this metadata through.
   `scoring_seconds` measures the scorer alone. Keep automatic and corrected runs
   separate and reserve new footage after tuning.

## Scoring details

Rally boundaries must both fall within one second. Contacts must fall within
100 ms. Matching maximizes the number of one-to-one pairs, trying closer pairs
first. It does not optimize total timing error. Split and merge candidates count
intervals with multiple overlaps, including duplicates. Action, team and actor
are scored separately for matched events with known attributes.

Only verified A/B winners count toward coverage. Missing rallies and abstentions
lower coverage. Accuracy uses assigned winners. Rates with zero denominators
are null. Tracks are scored only at labeled timestamps. Estimated labels are
excluded. For visible balls, the closest prediction counts and extras are
reported separately. Players with court coordinates are paired within 1 m.
Switches count changes in assigned ID per reference player between matched
samples in the same rally. The switch-free rate requires two or more matches
for at least one player in that rally. A missed player reduces recall. Players without
reference court coordinates are unscorable.

Task 02 changes no application routes or databases. The fixtures support
playback checks in 03 and indexing checks in 04. Private footage and actual
accuracy benchmarks remain pending.
