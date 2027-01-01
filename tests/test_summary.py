import pandas as pd
import pytest

from tracker import logic, summary

AS_OF = pd.Timestamp("2026-12-31 23:59:59")
MAP = {"item_id": "id", "created_at": "created", "closed_at": "closed", "category": "cat",
       "location": "loc", "description": None}

ROWS = [
    # id,  created,               closed,                cat, loc,  cause label
    ["W1", "2026-12-26 10:00",    "2026-12-26 20:00",    "A", "L1", "Courier failure"],  # Met
    ["W2", "2026-12-27 10:00",    "2026-12-29 10:00",    "B", "L2", "Staff shortage"],   # Missed (48 h)
    ["W3", "2026-12-30 08:00",    "2026-12-30 09:00",    "B", "L2", "Staff shortage"],   # Met
    ["W4", "2026-12-28 00:00",    "",                    "A", "L1", "Other"],            # open, Breached
    ["L1", "2026-12-20 10:00",    "2026-12-20 12:00",    "A", "L1", "Courier failure"],  # last week, Met
    ["L2", "2026-12-24 23:59:59", "2026-12-24 23:59:59", "A", "L1", None],               # boundary -> last week
    ["O1", "2026-12-10 10:00",    "2026-12-11 10:00",    "A", "L1", None],               # older, in neither week
]
REPEATS = pd.DataFrame({"category": ["C", "B", "A"], "location": ["L3", "L2", "L1"]})

EXPECTED = (
    "Week ending 31 Dec 2026. 4 items were raised this week (2 the week before). "
    "3 items were closed; 33% of them missed SLA, up 33 points on last week. "
    "1 open item is past SLA. "
    "Repeat hotspots: B at L2 (2 this week); A at L1 (2 this week). "
    "Top causes this week: Staff shortage (2); Courier failure (1). "
    "Suggested focus: Staff shortage, the most frequent cause this week."
)


@pytest.fixture
def data():
    raw = pd.DataFrame([r[:5] for r in ROWS], columns=["id", "created", "closed", "cat", "loc"])
    clean, _ = logic.prepare(raw, MAP)
    flagged, _ = logic.flag_sla(clean, AS_OF, 24)
    labels = pd.Series([r[5] for r in ROWS], index=clean.index)
    return clean, flagged, labels


def test_facts(data):
    clean, flagged, labels = data
    f = summary.weekly_facts(clean, AS_OF, flagged, REPEATS, labels)
    assert (f["created_this_week"], f["created_last_week"]) == (4, 2)
    assert (f["closed_this_week"], f["closed_last_week"]) == (3, 2)
    assert (f["missed_rate_this_week"], f["missed_rate_last_week"], f["missed_change_pts"]) == (33, 0, 33)
    assert f["open_breached"] == 1
    assert f["top_repeats"] == ["B at L2 (2 this week)", "A at L1 (2 this week)"]  # C dropped (0), tie keeps table order
    assert f["top_causes"] == ["Staff shortage (2)", "Courier failure (1)"]      # Other and last week left out


def test_render_exact(data):
    clean, flagged, labels = data
    assert summary.render_summary(summary.weekly_facts(clean, AS_OF, flagged, REPEATS, labels)) == EXPECTED


def test_no_closed_date_no_location_no_causes(data):
    clean, _, _ = data
    text = summary.render_summary(summary.weekly_facts(clean.drop(columns=["closed_at", "location"]), AS_OF))
    assert text == "Week ending 31 Dec 2026. 4 items were raised this week (2 the week before)."


def test_focus_falls_back_to_repeat(data):
    clean, flagged, _ = data
    f = summary.weekly_facts(clean, AS_OF, flagged, REPEATS, None)
    assert f["focus"] == "B at L2, the busiest repeat hotspot this week"
    assert summary.weekly_facts(clean, AS_OF, flagged, None, None)["focus"] is None


def test_zero_closed_and_same_rate():
    f = {"week_end": AS_OF.date(), "created_this_week": 1, "created_last_week": 1234, "closed_this_week": 0,
         "missed_rate_this_week": None, "missed_change_pts": None, "open_breached": 0,
         "top_repeats": [], "top_causes": [], "focus": None}
    text = summary.render_summary(f)
    assert "1 item was raised this week (1,234 the week before)." in text
    assert "No items were closed this week." in text and "0 open items are past SLA." in text
    f.update(closed_this_week=2, missed_rate_this_week=50, missed_change_pts=0)
    assert "2 items were closed; 50% of them missed SLA, the same as last week." in summary.render_summary(f)
    f.update(closed_this_week=1, missed_rate_this_week=100, missed_change_pts=-5)
    assert "1 item was closed; 100% of it missed SLA, down 5 points on last week." in summary.render_summary(f)


def test_half_up_rounding():
    assert summary._half_up(12.5) == 13 and summary._half_up(2.5) == 3 and summary._half_up(33.33) == 33
