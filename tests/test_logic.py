from pathlib import Path

import pandas as pd
import pytest

from tracker import logic
from tracker.logic import MappingError

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample_service_desk.csv"
MAP = {
    "item_id": "id",
    "created_at": "created",
    "closed_at": "closed",
    "category": "cat",
    "location": None,
    "description": None,
}


def frame(rows):
    return pd.DataFrame(rows, columns=["id", "created", "closed", "cat"]).astype(str).replace("None", "")


# ---------- column guessing ----------

def test_guess_sample_headers():
    cols = ["ticket_id", "opened_at", "resolved_at", "issue_type", "branch", "description"]
    assert logic.guess_mapping(cols) == {
        "item_id": "ticket_id",
        "created_at": "opened_at",
        "closed_at": "resolved_at",
        "category": "issue_type",
        "location": "branch",
        "description": "description",
    }


def test_guess_missing_location_is_none():
    assert logic.guess_mapping(["id", "created", "closed", "category"])["location"] is None


def test_guess_nyc311_headers():
    cols = ["Unique Key", "Created Date", "Closed Date", "Agency", "Complaint Type",
            "Descriptor", "Location Type", "Incident Zip", "Borough"]
    m = logic.guess_mapping(cols)
    assert m["created_at"] == "Created Date"
    assert m["closed_at"] == "Closed Date"
    assert m["category"] == "Complaint Type"
    assert m["location"] == "Incident Zip"  # "Location Type" is skipped
    assert m["item_id"] == "Unique Key"  # whole-word "id" does not match "Incident"


def test_guess_cfpb_headers():
    cols = ["Date received", "Product", "Sub-product", "Issue", "Consumer complaint narrative",
            "Company", "State", "ZIP code", "Consumer consent provided?", "Date sent to company",
            "Complaint ID"]
    m = logic.guess_mapping(cols)
    assert m["item_id"] == "Complaint ID"
    assert m["created_at"] == "Date received"
    assert m["description"] == "Consumer complaint narrative"
    assert m["location"] == "ZIP code"


def test_guess_column_not_taken_twice():
    m = logic.guess_mapping(["ticket_type", "created"])
    # "ticket_type" is taken by item_id (word "ticket"), so category cannot reuse it
    assert m["item_id"] == "ticket_type"
    assert m["category"] is None


# ---------- reading and dates ----------

def test_read_csv_keeps_leading_zeros(tmp_path):
    p = tmp_path / "f.csv"
    p.write_text("id,zip\n007,02134\n,\n", encoding="utf-8")
    df = logic.read_csv(p)
    assert df.loc[0, "id"] == "007" and df.loc[0, "zip"] == "02134"


def test_read_csv_bad_encoding(tmp_path):
    p = tmp_path / "f.csv"
    p.write_bytes("id,name\n1,caf\xe9\n".encode("latin-1"))
    with pytest.raises(MappingError, match="UTF-8"):
        logic.read_csv(p)


def test_parse_mixed_formats_and_timezones():
    s = pd.Series(["2026-01-05 10:00", "05/01/2026 10:00", "2026-01-06T10:00+05:30", "2026-01-07T08:00Z", ""])
    out = logic.parse_dates(s)
    assert out.iloc[0] == pd.Timestamp("2026-01-05 10:00")
    assert out.iloc[1] == pd.Timestamp("2026-05-01 10:00")  # month-first by default
    assert out.iloc[2] == pd.Timestamp("2026-01-06 10:00")  # offset dropped, wall clock kept
    assert out.iloc[3] == pd.Timestamp("2026-01-07 08:00")
    assert pd.isna(out.iloc[4])


def test_parse_dayfirst():
    out = logic.parse_dates(pd.Series(["05/01/2026 10:00"]), dayfirst=True)
    assert out.iloc[0] == pd.Timestamp("2026-01-05 10:00")


# ---------- prepare ----------

def test_prepare_requires_category():
    df = frame([["1", "2026-01-01", "", "A"]])
    with pytest.raises(MappingError, match="category"):
        logic.prepare(df, {**MAP, "category": None})


def test_prepare_too_many_unreadable_dates():
    rows = [[str(i), "2026-01-01 00:00", "", "A"] for i in range(19)] + [["x", "not a date", "", "A"], ["y", "bad", "", "A"]]
    with pytest.raises(MappingError, match="could not be read"):
        logic.prepare(frame(rows), MAP)  # 2 of 21 = 9.5%


def test_prepare_exactly_five_percent_unreadable_passes():
    rows = [[str(i), "2026-01-01 00:00", "", "A"] for i in range(19)] + [["x", "not a date", "", "A"]]
    clean, skipped = logic.prepare(frame(rows), MAP)  # 1 of 20 = 5%
    assert skipped["created_unreadable"] == 1 and len(clean) == 19


def test_prepare_skip_rules_and_counts():
    rows = [["1", "2026-01-01 00:00", "2026-01-02 00:00", "A"]]
    rows += [[str(i), "2026-01-01 00:00", "", "A"] for i in range(100, 130)]
    rows += [
        ["2", "garbage", "", "A"],                          # created unreadable
        ["", "2026-01-01 00:00", "", "A"],                  # blank id
        ["3", "2026-01-05 00:00", "2026-01-04 00:00", "A"],  # closed before created
        ["1", "2026-01-03 00:00", "", "B"],                 # duplicate of first row
        ["2", "2026-01-03 00:00", "", "B"],                 # first copy of "2" was skipped, so kept
        ["4", "2026-01-03 00:00", "nonsense", "A"],         # unreadable closed date -> open
    ]
    clean, skipped = logic.prepare(frame(rows), MAP)
    assert skipped == {"created_unreadable": 1, "id_blank": 1, "closed_before_created": 1, "duplicate_id": 1}
    assert clean.loc[clean["item_id"] == "1", "category"].iloc[0] == "A"
    assert (clean["item_id"] == "2").sum() == 1
    assert pd.isna(clean.loc[clean["item_id"] == "4", "closed_at"].iloc[0])


def test_prepare_blank_category_filled():
    clean, _ = logic.prepare(frame([["1", "2026-01-01", "", ""]]), MAP)
    assert clean["category"].iloc[0] == "(blank)"


def test_prepare_no_usable_rows():
    with pytest.raises(MappingError, match="No usable rows"):
        logic.prepare(frame([["", "2026-01-01", "", "A"]]), MAP)


# ---------- SLA flags (hand-checked fixture) ----------

AS_OF = pd.Timestamp("2026-12-10 12:00")
HAND = [
    # id, created, closed, category, expected status, expected age hours
    ["A1", "2026-12-01 00:00", "2026-12-02 00:00", "General", "Met", 24.0],
    ["A2", "2026-12-01 00:00", "2026-12-04 00:00", "General", "Missed", 72.0],
    ["A3", "2026-12-07 12:00", "", "General", "Breached", 72.0],
    ["A4", "2026-12-08 22:00", "", "General", "At risk", 38.0],
    ["A5", "2026-12-09 00:00", "", "General", "On track", 36.0],   # exactly 75% of 48 -> not at risk
    ["A6", "2026-12-08 12:00", "2026-12-11 00:00", "General", "At risk", 48.0],  # closed after as-of -> open; age = SLA -> not breached
    ["A8", "2026-12-10 00:00", "", "Urgent", "Breached", 12.0],   # override 10 h
    ["A9", "2026-12-01 00:00", "2026-12-03 00:00", "General", "Met", 48.0],     # exactly SLA -> Met
]


@pytest.fixture
def flagged():
    rows = [r[:4] for r in HAND] + [["A7", "2026-12-11 00:00", "", "General"]]  # after as-of -> excluded
    clean, _ = logic.prepare(frame(rows), MAP)
    out, excluded = logic.flag_sla(clean, AS_OF, 48, {"Urgent": 10, "General": None})
    assert excluded == 1
    return out


def test_flag_statuses_and_ages(flagged):
    by_id = flagged.set_index("item_id")
    for item_id, _, _, _, status, age in HAND:
        assert by_id.loc[item_id, "sla_status"] == status, item_id
        assert by_id.loc[item_id, "age_hours"] == pytest.approx(age), item_id
    assert "A7" not in by_id.index
    assert by_id.loc["A3", "hours_overdue"] == pytest.approx(24.0)
    assert by_id.loc["A8", "sla_hours"] == 10


def test_flag_requires_closed_at():
    clean, _ = logic.prepare(frame([["1", "2026-01-01", "", "A"]]), {**MAP, "closed_at": None})
    with pytest.raises(ValueError, match="closed_at not mapped"):
        logic.flag_sla(clean, AS_OF, 48)


def test_overrides_below_one_ignored():
    clean, _ = logic.prepare(frame([["1", "2026-12-10 00:00", "", "A"]]), MAP)
    out, _ = logic.flag_sla(clean, AS_OF, 48, {"A": 0})
    assert out["sla_hours"].iloc[0] == 48


def test_status_counts_zero_filled(flagged):
    counts = logic.status_counts(flagged)
    assert list(counts) == logic.STATUS_ORDER
    assert counts == {"On track": 1, "At risk": 2, "Breached": 2, "Met": 2, "Missed": 1}
    assert logic.status_counts(flagged[flagged["sla_status"] == "Met"])["Missed"] == 0


def test_median_closure(flagged):
    t = logic.median_closure_by_category(flagged)
    assert list(t.columns) == ["category", "closed_items", "median_hours"]
    row = t.set_index("category").loc["General"]
    assert row["closed_items"] == 3 and row["median_hours"] == 48.0  # 24, 72, 48 -> median 48
    assert "Urgent" not in set(t["category"])  # open items ignored


def test_median_sorted_and_rounded():
    rows = [["1", "2026-01-01 00:00", "2026-01-01 01:20", "Fast"],
            ["2", "2026-01-01 00:00", "2026-01-03 00:00", "Slow"]]
    clean, _ = logic.prepare(frame(rows), MAP)
    out, _ = logic.flag_sla(clean, AS_OF, 48)
    t = logic.median_closure_by_category(out)
    assert list(t["category"]) == ["Slow", "Fast"]
    assert t["median_hours"].iloc[1] == 1.3


def test_overdue_table(flagged):
    t = logic.overdue_table(flagged)
    assert list(t.columns) == ["item_id", "category", "created_at", "age_hours", "sla_hours", "hours_overdue", "sla_status"]
    assert list(t["item_id"]) == ["A3", "A8", "A6", "A4"]  # 24, 2, 0, -10 hours overdue
    assert set(t["sla_status"]) == {"Breached", "At risk"}


def test_overdue_table_has_location_when_mapped():
    df = pd.DataFrame({"id": ["1"], "created": ["2026-12-01"], "closed": [""], "cat": ["A"], "loc": ["X"]})
    clean, _ = logic.prepare(df, {**MAP, "location": "loc"})
    out, _ = logic.flag_sla(clean, AS_OF, 48)
    assert "location" in logic.overdue_table(out).columns


# ---------- download ----------

def test_download_frame_with_sla_and_repeats(flagged):
    original = frame([r[:4] for r in HAND] + [["A7", "2026-12-11 00:00", "", "General"]])
    flags = pd.Series(False, index=flagged.index)
    out = logic.download_frame(original, flagged.index, {
        "sla_status": flagged["sla_status"],
        "hours_overdue": flagged["hours_overdue"].round(1),
        "location_repeat": flags,
    })
    assert list(out.columns) == ["id", "created", "closed", "cat", "sla_status", "hours_overdue", "location_repeat"]
    assert len(out) == len(HAND)


def test_download_frame_location_only():
    original = frame([["1", "2026-12-01", "", "A"], ["2", "2026-12-02", "", "A"]])
    idx = original.index[:1]
    out = logic.download_frame(original, idx, {"location_repeat": pd.Series([True, False], index=original.index)})
    assert list(out.columns) == ["id", "created", "closed", "cat", "location_repeat"]
    assert out["location_repeat"].tolist() == [True]


def test_safe_csv_escapes_formulas():
    df = pd.DataFrame({
        "a": pd.Series(["=SUM(1)", "@cmd", "-5 degrees", "\tx", "plain"], dtype="string"),
        "b": ["+1", "ok", "ok", "ok", "ok"],
        "n": [-5, 1, 2, 3, 4],
    })
    text = logic.to_safe_csv(df).decode("utf-8")
    assert "'=SUM(1)" in text and "'@cmd" in text and "'-5 degrees" in text and "'+1" in text
    assert "'\tx" in text
    assert "\n-5," not in text and ",-5\n" in text  # numeric column untouched
    assert text.splitlines()[0] == "a,b,n"  # no index column


# ---------- location repeats ----------

REP_AS_OF = pd.Timestamp("2026-12-31 23:59:59")
MAP_LOC = {**MAP, "location": "loc"}


def loc_frame(rows):
    return pd.DataFrame(rows, columns=["id", "created", "closed", "cat", "loc"])


def repeat_rows():
    rows, n = [], 0

    def add(cat, loc, created, count=1):
        nonlocal n
        for _ in range(count):
            n += 1
            rows.append([f"R{n}", created, "", cat, loc])

    add("A", "L1", "2026-12-20 10:00", 8)
    add("A", "L1", "2026-12-31 23:59:59")        # exactly at as-of -> inside (9th item)
    add("A", "L2", "2026-12-20 10:00", 3)
    add("A", "L3", "2026-12-20 10:00", 3)
    add("A", "L4", "2026-12-20 10:00", 2)
    add("B", "L1", "2026-12-20 10:00", 2)        # typical 1.0, lift passes, min count (3) fails
    add("B", "L2", "2026-12-20 10:00")
    add("B", "L3", "2026-12-20 10:00")
    add("A", "L1", "2026-11-30 23:59:59")        # exactly as-of minus 30 days -> outside
    add("A", "L1", "2026-11-30 12:00")           # 31 days before -> outside
    add("A", "", "2026-12-20 10:00")             # blank location -> not counted
    add("A", "L1", "2027-01-02 10:00")           # after as-of -> not counted
    return rows


@pytest.fixture
def rep():
    clean, _ = logic.prepare(loc_frame(repeat_rows()), MAP_LOC)
    return clean


def test_location_repeats_table_and_flags(rep):
    table, flags = logic.location_repeats(rep, REP_AS_OF)
    assert list(table.columns) == ["category", "location", "items_in_window", "typical_for_category", "times_typical"]
    assert table.values.tolist() == [["A", "L1", 9, 3.0, 3.0]]
    assert table["items_in_window"].dtype.kind == "i"
    flagged_ids = set(rep.loc[flags, "item_id"])
    assert flagged_ids == {f"R{i}" for i in range(1, 10)}
    assert flags.index.equals(rep.index)


def test_location_repeats_lift_one(rep):
    table, _ = logic.location_repeats(rep, REP_AS_OF, lift=1.0)
    assert set(zip(table["category"], table["location"])) == {("A", "L1"), ("A", "L2"), ("A", "L3")}


def test_location_repeats_two_locations_never_flagged():
    rows = [[f"X{i}", "2026-12-20", "", "C", "L1"] for i in range(10)] + [["Y", "2026-12-20", "", "C", "L2"]]
    clean, _ = logic.prepare(loc_frame(rows), MAP_LOC)
    table, _ = logic.location_repeats(clean, REP_AS_OF)
    assert table.empty  # typical = 5.5; 10 < 11 -> known limit, nothing to compare against


def test_location_repeats_empty_window(rep):
    table, flags = logic.location_repeats(rep, pd.Timestamp("2026-01-01"))
    assert table.empty and list(table.columns) == ["category", "location", "items_in_window", "typical_for_category", "times_typical"]
    assert not flags.any() and flags.index.equals(rep.index)


def test_location_repeats_requires_location():
    clean, _ = logic.prepare(frame([["1", "2026-12-20", "", "A"]]), MAP)
    with pytest.raises(ValueError, match="location not mapped"):
        logic.location_repeats(clean, REP_AS_OF)


def test_distinct_locations_ignores_blank(rep):
    assert logic.distinct_locations(rep) == 4


# ---------- sample file ----------

def test_sample_file_sanity():
    raw = logic.read_csv(SAMPLE)
    assert len(raw) == 2040
    clean, skipped = logic.prepare(raw, logic.guess_mapping(list(raw.columns)))
    assert all(v == 0 for v in skipped.values())
    out, excluded = logic.flag_sla(clean, logic.default_as_of(clean), 48)
    assert excluded == 0
    assert sum(logic.status_counts(out).values()) == len(out)
    open_share = out["is_open"].mean()
    assert 0.08 <= open_share <= 0.20
    table, _ = logic.location_repeats(clean, logic.default_as_of(clean).normalize() + pd.Timedelta(hours=23, minutes=59, seconds=59))
    assert (table.loc[0, "category"], table.loc[0, "location"]) == ("Delivery delay", "Harbour")
    assert len(table) <= 5


def test_root_cause_labels_align_by_item_id():
    # tags are keyed by item_id; rows keep the file's own index, which may differ from item order
    raw = pd.DataFrame({"id": ["b", "a", "c"], "created": ["2026-12-01"] * 3, "closed": [""] * 3, "cat": ["X"] * 3})
    clean, _ = logic.prepare(raw, MAP)
    tags = pd.Series({"a": "Courier failure", "b": "Staff shortage"})
    labels = clean["item_id"].map(tags)
    out = logic.download_frame(raw, clean.index, {"root_cause_label": labels})
    by_id = out.set_index("id")["root_cause_label"]
    assert by_id["b"] == "Staff shortage" and by_id["a"] == "Courier failure"
    assert pd.isna(by_id["c"])
