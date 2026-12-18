"""Score one split of a frozen manifest against a JSON file of saved predictions."""

import argparse
import json
import math
import re
import time
from collections import Counter, defaultdict, deque
from pathlib import Path


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def validate_manifest(clips):
    ids, groups, ranges = set(), {}, defaultdict(list)
    for clip in clips:
        key, split, source = clip["id"], clip["split"], clip["sha256"]
        start, end = clip["start_us"], clip["end_us"]
        if not key or key in ids or not clip["revision"] or not clip["group"]:
            raise ValueError("Missing clip ID, group, revision or duplicate ID")
        ids.add(key)
        if not re.fullmatch("[0-9a-f]{64}", source):
            raise ValueError(f"Invalid SHA-256 for {key}")
        if split not in ("development", "held-out"):
            raise ValueError(f"Invalid split for {key}")
        if groups.setdefault(clip["group"], split) != split:
            raise ValueError("Same play or replay group across splits")
        if type(start) is not int or type(end) is not int or not 0 <= start < end:
            raise ValueError(f"Invalid time range for {key}")
        for first, last, other in ranges[source]:
            if split != other and start < last and end > first:
                raise ValueError("Overlapping source time ranges across splits")
        ranges[source].append((start, end, split))


def match(reference, predicted, distance, tolerance):
    """Maximum-cardinality bipartite matching with nearer edges tried first."""
    edges = []
    for item in reference:
        costs = [(distance(item, guess), j) for j, guess in enumerate(predicted)]
        edges.append([j for cost, j in sorted(costs) if cost <= tolerance])

    # Find an augmenting path for each reference. Rematching avoids losing a
    # valid pair when two labels compete for the same nearest prediction.
    owner, pairs = {}, {}
    for root in sorted(range(len(edges)), key=lambda i: len(edges[i])):
        queue = deque([root])
        via = {}
        while queue:
            i = queue.popleft()
            free = None
            for j in edges[i]:
                if j in via:
                    continue
                via[j] = i
                if j not in owner:
                    free = j
                    break
                queue.append(owner[j])
            if free is not None:
                while free is not None:
                    i = via[free]
                    owner[free] = i
                    free, pairs[i] = pairs.get(i), free
                break
    return [(reference[i], predicted[j]) for i, j in pairs.items()]


def score_detections(stats, truth, predictions, distance, tolerance):
    pairs = match(truth, predictions, distance, tolerance)
    stats.update(reference=len(truth), predicted=len(predictions), matched=len(pairs),
                 missed=len(truth) - len(pairs), extra=len(predictions) - len(pairs))
    return pairs


def interval_error(a, b):
    return max(abs(a[k] - b[k]) for k in ("start_us", "end_us"))


def multiple_overlaps(rows, others):
    return sum(sum(x["start_us"] < y["end_us"] and y["start_us"] < x["end_us"]
                   for y in others) > 1 for x in rows)


def score_rallies(report, truth, predictions):
    stats = report["rallies"]
    pairs = score_detections(stats, truth, predictions, interval_error, 1_000_000)
    stats.update(split_candidates=multiple_overlaps(truth, predictions),
                 merge_candidates=multiple_overlaps(predictions, truth))
    points = report["points"]
    eligible = sum(row["result"] in ("A", "B") for row in truth)
    points.update(eligible=eligible, unscorable=len(truth) - eligible, abstentions=eligible,
                  assigned=0, correct=0)
    for row, guess in pairs:
        for k in ("start_us", "end_us"):
            stats[f"absolute_error_{k}"] += abs(row[k] - guess[k])
        if row["result"] in ("A", "B") and guess.get("result") in ("A", "B"):
            points["assigned"] += 1
            points["abstentions"] -= 1
            points["correct"] += row["result"] == guess["result"]


def score_events(stats, truth, predictions):
    def error(a, b):
        return abs(a["time_us"] - b["time_us"])

    for row, guess in score_detections(stats, truth, predictions, error, 100_000):
        stats["absolute_error_us"] += error(row, guess)
        for key in ("action", "team", "actor"):
            if row.get(key) is not None:
                stats[f"{key}_eligible"] += 1
                stats[f"{key}_correct"] += row[key] == guess.get(key)


def score_tracks(report, truth, predictions):
    def group(rows):
        grouped = defaultdict(list)
        for row in rows:
            grouped[row["time_us"], row["kind"]].append(row)
        return grouped

    by_time = group(predictions)
    previous = {}
    comparable, switched = set(), set()
    for key, rows in sorted(group(truth).items()):
        guesses = [r for r in by_time[key] if r["state"] != "missing"]
        if key[1] == "ball":
            if len(rows) != 1:
                raise ValueError("Expected one ball label per sampled frame")
            stats = report["ball"]
            row = rows[0]
            if row["state"] == "missing":
                stats["occluded"] += 1
                stats["occluded_with_track"] += bool(guesses)
            elif row["state"] == "observed":
                if not math.isfinite(row["diameter_px"]) or row["diameter_px"] <= 0:
                    raise ValueError("Expected a positive ball diameter")
                stats["visible"] += 1
                if guesses:
                    error = min(math.dist(row["xy"], g["xy"]) for g in guesses)
                    stats["detected"] += 1
                    stats["error_px"] += error
                    stats["within_diameter"] += error <= row["diameter_px"]
                    stats["extra"] += len(guesses) - 1
            else:
                stats["unscorable"] += 1
            continue

        stats = report["players"]
        visible = [r for r in rows if r["state"] == "observed" and "court_m" in r]
        stats["unscorable"] += len(rows) - len(visible)
        projected = [g for g in guesses if "court_m" in g]
        ids = [(g["rally_id"], g["id"]) for g in guesses]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate player ID in one frame")

        def error(a, b):
            return math.dist(a["court_m"], b["court_m"])

        for row, guess in score_detections(stats, visible, projected, error, 1.0):
            identity = (row["rally_id"], row["id"])
            assigned = (guess["rally_id"], guess["id"])
            if identity in previous:
                comparable.add(row["rally_id"])
                if previous[identity] != assigned:
                    stats["id_switches"] += 1
                    switched.add(row["rally_id"])
            previous[identity] = assigned
            stats["matched_error_m"] += error(row, guess)

    report["players"].update(comparable_rallies=len(comparable),
                             switch_free_rallies=len(comparable - switched))


def ratio(n, d):
    return round(n / d, 6) if d else None


def summarize(report):
    for key in ("rallies", "events", "players"):
        stats = report[key]
        stats["precision"] = ratio(stats["matched"], stats["predicted"])
        stats["recall"] = ratio(stats["matched"], stats["reference"])
    for key in ("start_us", "end_us"):
        stats = report["rallies"]
        stats[f"mae_{key}"] = ratio(stats[f"absolute_error_{key}"], stats["matched"])
    events = report["events"]
    events["mae_us"] = ratio(events["absolute_error_us"], events["matched"])
    for key in ("action", "team", "actor"):
        events[f"{key}_accuracy"] = ratio(events[f"{key}_correct"], events[f"{key}_eligible"])
    points = report["points"]
    points["coverage"] = ratio(points["assigned"], points["eligible"])
    points["accuracy"] = ratio(points["correct"], points["assigned"])
    ball = report["ball"]
    ball["accuracy"] = ratio(ball["within_diameter"], ball["visible"])
    ball["mean_error_px"] = ratio(ball["error_px"], ball["detected"])
    ball["missed"] = ball["visible"] - ball["detected"]
    players = report["players"]
    players["switch_free_rate"] = ratio(players["switch_free_rallies"], players["comparable_rallies"])
    players["mean_matched_error_m"] = ratio(players["matched_error_m"], players["matched"])


def validate_rows(clip, data):
    for kind in ("rallies", "events", "tracks"):
        for row in data.get(kind, []):
            if kind == "rallies":
                start, end = row["start_us"], row["end_us"]
                if row.get("result") not in (None, "A", "B", "no point", "unresolved"):
                    raise ValueError("Unknown rally result")
            else:
                start = row["time_us"]
                end = start + 1
            if not (type(start) is int and type(end) is int and
                    clip["start_us"] <= start < end <= clip["end_us"]):
                raise ValueError(f"Invalid timestamp or interval in {clip['id']} {kind}")
            if kind == "tracks":
                if row["kind"] not in ("ball", "player") or row["state"] not in (
                        "observed", "estimated", "missing"):
                    raise ValueError("Invalid track kind or state")
                if row["state"] == "missing":
                    if "xy" in row or "court_m" in row:
                        raise ValueError("Missing tracks cannot have coordinates")
                    continue
                for coords in (row["xy"], row.get("court_m", row["xy"])):
                    if len(coords) != 2 or not all(math.isfinite(v) for v in coords):
                        raise ValueError("Expected a finite coordinate pair")


def score(manifest_path, prediction_path, split):
    started = time.perf_counter()
    clips = load(manifest_path)["clips"]
    validate_manifest(clips)
    selected = {c["id"]: c for c in clips if c["split"] == split}
    if not selected:
        raise ValueError("Empty evaluation split")
    saved = load(prediction_path)
    predictions = saved["clips"]
    if predictions.keys() - selected.keys():
        raise ValueError("Predictions contain clips outside the requested split")
    report = {k: Counter() for k in ("rallies", "points", "events", "ball", "players")}
    report["players"].update(reference=0, predicted=0, id_switches=0, matched=0,
                             missed=0, extra=0)
    report["events"].update(action_eligible=0, team_eligible=0, actor_eligible=0)
    report["ball"].update(visible=0, detected=0, within_diameter=0,
                          occluded=0, occluded_with_track=0)
    for key, clip in selected.items():
        truth = load(manifest_path.parent / clip["labels"])
        pred = predictions.get(key, {})
        validate_rows(clip, truth)
        validate_rows(clip, pred)
        score_rallies(report, truth["rallies"], pred.get("rallies", []))
        score_events(report["events"], truth["events"], pred.get("events", []))
        score_tracks(report, truth["tracks"], pred.get("tracks", []))
    summarize(report)
    return dict(split=split, clip_count=len(selected), run=saved.get("run", {}),
                scoring_seconds=time.perf_counter() - started, **report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("predictions", type=Path)
    parser.add_argument("--split", required=True, choices=("development", "held-out"))
    args = parser.parse_args()
    try:
        print(json.dumps(score(args.manifest, args.predictions, args.split), indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
