"""Weekly manager summary. Every figure is computed from the data; no AI."""

from __future__ import annotations

import pandas as pd

from tracker.causes import OTHER


def _half_up(x: float) -> int:
    return int(x + 0.5)


def _fmt(n: int) -> str:
    return f"{n:,}"


def weekly_facts(
    clean: pd.DataFrame,
    as_of: pd.Timestamp,
    flagged: pd.DataFrame | None = None,
    repeat_table: pd.DataFrame | None = None,
    cause_labels: pd.Series | None = None,
) -> dict:
    """Facts for the week ending at as_of (this week = the 7 days up to as_of; last week = the 7 before)."""
    week = pd.Timedelta(days=7)

    def in_week(t: pd.Series, back: int) -> pd.Series:
        return (t > as_of - week * (back + 1)) & (t <= as_of - week * back)

    this_created = in_week(clean["created_at"], 0)
    facts: dict = {
        "week_end": as_of.date(),
        "created_this_week": int(this_created.sum()),
        "created_last_week": int(in_week(clean["created_at"], 1).sum()),
        "closed_this_week": None,
        "closed_last_week": None,
        "missed_rate_this_week": None,
        "missed_rate_last_week": None,
        "missed_change_pts": None,
        "open_breached": None,
        "top_repeats": [],
        "top_causes": [],
        "focus": None,
    }

    if flagged is not None:
        closed_at = flagged["closed_at"]
        rates = []
        for back, key in ((0, "this_week"), (1, "last_week")):
            closed = flagged[closed_at.notna() & in_week(closed_at, back)]
            facts[f"closed_{key}"] = len(closed)
            rate = _half_up(100 * (closed["sla_status"] == "Missed").mean()) if len(closed) else None
            facts[f"missed_rate_{key}"] = rate
            rates.append(rate)
        if rates[0] is not None and rates[1] is not None:
            facts["missed_change_pts"] = rates[0] - rates[1]
        facts["open_breached"] = int((flagged["sla_status"] == "Breached").sum())

    repeat_pairs = []
    if repeat_table is not None and not repeat_table.empty and "location" in clean:
        week_rows = clean[this_created]
        for order, (cat, loc) in enumerate(zip(repeat_table["category"], repeat_table["location"])):
            n = int(((week_rows["category"] == cat) & (week_rows["location"] == loc)).sum())
            if n:
                repeat_pairs.append((-n, order, cat, loc, n))
        repeat_pairs.sort()
        repeat_pairs = repeat_pairs[:3]
        facts["top_repeats"] = [f"{cat} at {loc} ({_fmt(n)} this week)" for _, _, cat, loc, n in repeat_pairs]

    top_cause_labels = []
    if cause_labels is not None:
        week_labels = cause_labels[this_created].dropna()
        week_labels = week_labels[week_labels != OTHER]
        counts = week_labels.value_counts()
        ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        top_cause_labels = [label for label, _ in ranked]
        facts["top_causes"] = [f"{label} ({_fmt(int(n))})" for label, n in ranked]

    if top_cause_labels:
        facts["focus"] = f"{top_cause_labels[0]}, the most frequent cause this week"
    elif repeat_pairs:
        _, _, cat, loc, _ = repeat_pairs[0]
        facts["focus"] = f"{cat} at {loc}, the busiest repeat hotspot this week"
    return facts


def render_summary(f: dict) -> str:
    parts = [f"Week ending {f['week_end']:%d %b %Y}."]
    n = f["created_this_week"]
    parts.append(
        f"{_fmt(n)} {'item was' if n == 1 else 'items were'} raised this week "
        f"({_fmt(f['created_last_week'])} the week before)."
    )
    closed = f["closed_this_week"]
    if closed is not None:
        if closed == 0:
            parts.append("No items were closed this week.")
        else:
            sentence = (
                f"{_fmt(closed)} {'item was' if closed == 1 else 'items were'} closed; "
                f"{f['missed_rate_this_week']}% {'of it' if closed == 1 else 'of them'} missed SLA"
            )
            change = f["missed_change_pts"]
            if change is not None:
                if change == 0:
                    sentence += ", the same as last week"
                else:
                    sentence += f", {'up' if change > 0 else 'down'} {abs(change)} points on last week"
            parts.append(sentence + ".")
    if f["open_breached"] is not None:
        b = f["open_breached"]
        parts.append(f"{_fmt(b)} open {'item is' if b == 1 else 'items are'} past SLA.")
    if f["top_repeats"]:
        parts.append("Repeat hotspots: " + "; ".join(f["top_repeats"]) + ".")
    if f["top_causes"]:
        parts.append("Top causes this week: " + "; ".join(f["top_causes"]) + ".")
    if f["focus"]:
        parts.append(f"Suggested focus: {f['focus']}.")
    return " ".join(parts)
