"""Summarize daily fitness consistently with the patient charts."""
from collections import defaultdict
from datetime import timedelta

from . import ml

CHART_METRICS = {"steps", "exercise", "sleep", "water", "weight"}


def daily_fitness_rows(rows):
    """Prefer a synced step total to overlapping manual counts; keep latest weight."""
    grouped = defaultdict(list)
    other = []
    for row in rows:
        if row.get("kind") == "fitness" and row.get("metric") in CHART_METRICS:
            grouped[(row["metric"], row["day"])].append(row)
        else:
            other.append(row)
    for (metric, day), daily in grouped.items():
        if metric == "steps":
            synced = [row for row in daily if row.get("source") == "health_connect"]
            total = (max(synced, key=lambda row: row.get("synced_at") or row.get("created", 0))["value"]
                     if synced else sum(row["value"] for row in daily))
        elif metric == "weight":
            total = max(daily, key=lambda row: row.get("created", 0))["value"]
        else:
            total = sum(row["value"] for row in daily)
        other.append({"kind": "fitness", "metric": metric, "day": day, "value": total,
                      "created": max(row.get("created", 0) for row in daily)})
    return other


def trend_summary(rows, today):
    """Compute the fitness average over logged dates in the last seven local calendar days."""
    rows = daily_fitness_rows(rows)
    out = ml.analyze_trends(rows)
    cutoff = (today - timedelta(days=6)).isoformat()
    end = today.isoformat()
    recent = defaultdict(list)
    for row in rows:
        if row.get("kind") == "fitness" and row.get("metric") in CHART_METRICS and cutoff <= row["day"] <= end:
            recent[row["metric"]].append(row["value"])
    for metric in CHART_METRICS.intersection(out["metrics"]):
        values = recent[metric]
        out["metrics"][metric]["moving_avg_7d"] = round(sum(values) / len(values), 2) if values else None
        out["metrics"][metric]["observed_days_7d"] = len(values)
    return out
