"""Data logic for the AI Ops Tracker. No Streamlit code here, so it can be tested on its own."""

from __future__ import annotations

import io
import re

import pandas as pd

REQUIRED = ["item_id", "created_at", "category"]
OPTIONAL = ["closed_at", "location", "description"]
FIELDS = REQUIRED + OPTIONAL

# Words tried in priority order when guessing which column holds each field.
GUESS_WORDS = {
    "item_id": ["id", "ticket", "number", "ref", "key"],
    "created_at": ["created", "opened", "raised", "received", "start"],
    "closed_at": ["closed", "resolved", "completed", "end"],
    "category": ["category", "type", "issue", "product"],
    "location": ["location", "branch", "site", "zip", "city", "zone", "borough", "team"],
    "description": ["description", "descriptor", "narrative", "summary", "details", "text", "comment"],
}

# A column whose name has one of these words is never guessed for the field (e.g. "Location Type").
GUESS_SKIP = {"location": {"type"}}

STATUS_ORDER = ["On track", "At risk", "Breached", "Met", "Missed"]
UNREADABLE_LIMIT = 0.05
_TZ_SUFFIX = re.compile(r"(Z|[+-]\d{2}:?\d{2})$")
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


class MappingError(ValueError):
    """A problem with the file or the column mapping that the user must fix."""


def read_csv(source) -> pd.DataFrame:
    """Read a CSV keeping every value as text, so ids like '007' and ZIPs like '02134' survive."""
    try:
        return pd.read_csv(source, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    except UnicodeDecodeError as exc:
        raise MappingError("Could not read the file. Save it as CSV UTF-8 and try again.") from exc
    except pd.errors.EmptyDataError as exc:
        raise MappingError("The file is empty.") from exc


def _tokens(name: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", name.lower()) if t]


def guess_mapping(columns: list[str]) -> dict[str, str | None]:
    """Guess which column holds each field. Whole-word matches first, then partial matches."""
    taken: set[str] = set()
    mapping: dict[str, str | None] = {}
    for field in FIELDS:
        choice = None
        for whole_word in (True, False):
            for word in GUESS_WORDS[field]:
                for col in columns:
                    if col in taken or GUESS_SKIP.get(field, set()) & set(_tokens(col)):
                        continue
                    hit = word in _tokens(col) if whole_word else word in col.lower()
                    if hit:
                        choice = col
                        break
                if choice:
                    break
            if choice:
                break
        mapping[field] = choice
        if choice:
            taken.add(choice)
    return mapping


def parse_dates(values: pd.Series, dayfirst: bool = False) -> pd.Series:
    """Parse date-times one by one, keeping wall-clock time and ignoring any time-zone suffix."""

    def one(value) -> pd.Timestamp:
        if value is None or pd.isna(value):
            return pd.NaT
        text = str(value).strip()
        if not text:
            return pd.NaT
        text = _TZ_SUFFIX.sub("", text).strip()
        return pd.to_datetime(text, format="mixed", dayfirst=dayfirst, errors="coerce")

    return pd.to_datetime(values.map(one), errors="coerce")


def _blank_to_na(series: pd.Series) -> pd.Series:
    text = series.astype("string").str.strip()
    return text.mask(text == "")


def prepare(df: pd.DataFrame, mapping: dict, dayfirst: bool = False) -> tuple[pd.DataFrame, dict]:
    """Rename mapped columns to the schema, parse dates and drop rows that break the data rules.

    The returned frame keeps the original row index so results can be joined back to the file.
    """
    for field in REQUIRED:
        if not mapping.get(field):
            raise MappingError(f"Map a column to '{field}' to continue.")
    if len(df) == 0:
        raise MappingError("No usable rows: the file has no data rows.")

    out = pd.DataFrame(index=df.index)
    for field in FIELDS:
        col = mapping.get(field)
        if col:
            out[field] = df[col]

    out["created_at"] = parse_dates(out["created_at"], dayfirst)
    unreadable = int(out["created_at"].isna().sum())
    if unreadable / len(out) > UNREADABLE_LIMIT:
        raise MappingError(
            f"{unreadable} of {len(out)} created dates ({unreadable / len(out):.0%}) could not be read. "
            "Check the column mapping or the day-first setting."
        )
    if "closed_at" in out:
        out["closed_at"] = parse_dates(out["closed_at"], dayfirst)  # unreadable closed date = still open

    out["item_id"] = _blank_to_na(out["item_id"])
    for field in ("category", "location"):
        if field in out:
            out[field] = _blank_to_na(out[field]).fillna("(blank)")
    if "description" in out:
        out["description"] = out["description"].astype("string").fillna("")

    skipped = {"created_unreadable": 0, "id_blank": 0, "closed_before_created": 0, "duplicate_id": 0}

    mask = out["created_at"].isna()
    skipped["created_unreadable"] = int(mask.sum())
    out = out[~mask]

    mask = out["item_id"].isna()
    skipped["id_blank"] = int(mask.sum())
    out = out[~mask]

    if "closed_at" in out:
        mask = out["closed_at"].notna() & (out["closed_at"] < out["created_at"])
        skipped["closed_before_created"] = int(mask.sum())
        out = out[~mask]

    mask = out["item_id"].duplicated(keep="first")
    skipped["duplicate_id"] = int(mask.sum())
    out = out[~mask]

    if len(out) == 0:
        raise MappingError("No usable rows: every row broke a data rule.")
    return out, skipped


def default_as_of(df: pd.DataFrame) -> pd.Timestamp:
    """Latest created time in the file, so sample data stays meaningful."""
    return df["created_at"].max()


def flag_sla(
    df: pd.DataFrame,
    as_of: pd.Timestamp,
    default_sla_hours: float,
    overrides: dict | None = None,
    at_risk_share: float = 0.75,
) -> tuple[pd.DataFrame, int]:
    """Add age, SLA and status columns as of a date. Returns the frame and how many rows were after the as-of date."""
    if "closed_at" not in df:
        raise ValueError("closed_at not mapped")
    overrides = {k: float(v) for k, v in (overrides or {}).items() if v is not None and not pd.isna(v) and float(v) >= 1}

    after = df["created_at"] > as_of
    out = df[~after].copy()

    out["is_open"] = out["closed_at"].isna() | (out["closed_at"] > as_of)
    end = out["closed_at"].where(~out["is_open"], as_of)
    out["age_hours"] = (end - out["created_at"]).dt.total_seconds() / 3600
    out["sla_hours"] = out["category"].map(overrides).fillna(default_sla_hours).astype(float)
    out["hours_overdue"] = out["age_hours"] - out["sla_hours"]

    status = pd.Series("On track", index=out.index, dtype="object")
    status[out["is_open"] & (out["age_hours"] > at_risk_share * out["sla_hours"])] = "At risk"
    status[out["is_open"] & (out["age_hours"] > out["sla_hours"])] = "Breached"
    status[~out["is_open"] & (out["age_hours"] <= out["sla_hours"])] = "Met"
    status[~out["is_open"] & (out["age_hours"] > out["sla_hours"])] = "Missed"
    out["sla_status"] = status
    return out, int(after.sum())


def status_counts(flagged: pd.DataFrame) -> dict[str, int]:
    counts = flagged["sla_status"].value_counts()
    return {s: int(counts.get(s, 0)) for s in STATUS_ORDER}


def median_closure_by_category(flagged: pd.DataFrame) -> pd.DataFrame:
    closed = flagged[~flagged["is_open"]]
    table = (
        closed.groupby("category")["age_hours"]
        .agg(closed_items="count", median_hours="median")
        .reset_index()
    )
    table["median_hours"] = table["median_hours"].round(1)
    return table.sort_values("median_hours", ascending=False, kind="stable").reset_index(drop=True)


def overdue_table(flagged: pd.DataFrame) -> pd.DataFrame:
    cols = ["item_id", "category"]
    if "location" in flagged:
        cols.append("location")
    cols += ["created_at", "age_hours", "sla_hours", "hours_overdue", "sla_status"]
    rows = flagged[flagged["is_open"] & flagged["sla_status"].isin(["Breached", "At risk"])]
    table = rows.sort_values("hours_overdue", ascending=False, kind="stable")[cols].reset_index(drop=True)
    for c in ("age_hours", "sla_hours", "hours_overdue"):
        table[c] = table[c].round(1)
    return table


def location_repeats(
    df: pd.DataFrame,
    as_of: pd.Timestamp,
    window_days: int = 30,
    min_count: int = 3,
    lift: float = 2.0,
) -> tuple[pd.DataFrame, pd.Series]:
    """Find category + location pairs with unusually many items in the window up to the as-of date.

    A pair is flagged when it has at least `min_count` items AND at least `lift` times the
    category's typical count (median across the locations where that category appears).
    Returns the table of flagged pairs and a True/False flag for every row of df.
    """
    if "location" not in df:
        raise ValueError("location not mapped")
    columns = ["category", "location", "items_in_window", "typical_for_category", "times_typical"]
    start = as_of - pd.Timedelta(days=window_days)
    in_window = (df["created_at"] > start) & (df["created_at"] <= as_of) & (df["location"] != "(blank)")
    rows = df[in_window]
    flags = pd.Series(False, index=df.index)
    if rows.empty:
        return pd.DataFrame(columns=columns), flags

    counts = rows.groupby(["category", "location"]).size().rename("items_in_window").reset_index()
    counts["items_in_window"] = counts["items_in_window"].astype(int)
    typical = counts.groupby("category")["items_in_window"].median().rename("typical_for_category")
    counts = counts.merge(typical, on="category")
    counts["times_typical"] = (counts["items_in_window"] / counts["typical_for_category"]).round(1)
    hit = (counts["items_in_window"] >= min_count) & (
        counts["items_in_window"] >= lift * counts["typical_for_category"]
    )
    table = counts[hit].copy()
    table["typical_for_category"] = table["typical_for_category"].round(1)
    table = table.sort_values(
        ["items_in_window", "times_typical", "category", "location"],
        ascending=[False, False, True, True],
        kind="stable",
    )[columns].reset_index(drop=True)

    flagged_pairs = set(zip(table["category"], table["location"]))
    pair = pd.Series(list(zip(rows["category"], rows["location"])), index=rows.index)
    flags.loc[rows.index] = pair.map(lambda p: p in flagged_pairs).astype(bool)
    return table, flags


def distinct_locations(df: pd.DataFrame) -> int:
    return int(df.loc[df["location"] != "(blank)", "location"].nunique())


def download_frame(original: pd.DataFrame, index: pd.Index, extra: dict[str, pd.Series]) -> pd.DataFrame:
    """Original rows (by index) under their own headers, with extra result columns appended in order."""
    out = original.loc[index].copy()
    for name, values in extra.items():
        out[name] = values.reindex(index)
    return out


def to_safe_csv(df: pd.DataFrame) -> bytes:
    """CSV bytes with text cells that Excel would run as formulas escaped by a leading apostrophe."""
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_numeric_dtype(out[col]) or pd.api.types.is_datetime64_any_dtype(out[col]):
            continue
        out[col] = out[col].map(
            lambda v: "'" + v if isinstance(v, str) and v.startswith(_FORMULA_START) else v
        )
    buffer = io.StringIO()
    out.to_csv(buffer, index=False)
    return buffer.getvalue().encode("utf-8")
