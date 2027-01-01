"""AI Ops Tracker: Streamlit page. Run with: streamlit run app.py"""

import os
from datetime import datetime, time
from pathlib import Path

import pandas as pd
import streamlit as st

from tracker import causes, logic, summary

DATA = Path(__file__).parent / "data"
SAMPLE = DATA / "sample_service_desk.csv"
SAMPLE_TRUTH = DATA / "sample_true_causes.csv"
SAMPLE_AI_TAGS = Path(os.environ.get("OPS_TRACKER_SAMPLE_AI_TAGS", DATA / "sample_ai_tags.csv"))
MAX_ROWS = 20_000
NONE = "(none)"
SAMPLE_OPTION = "Use sample data (synthetic service desk)"
UPLOAD_OPTION = "Upload a CSV"

st.set_page_config(page_title="AI Ops Tracker", layout="wide")
st.title("AI Ops Tracker")
st.caption("Upload any operations log (tickets, orders, complaints) and see what is late.")
st.warning("Demo only. Do not upload real company or customer data.")


@st.cache_data
def load_sample(file_version: int) -> pd.DataFrame:
    """Cached per file version, so a new sample file is picked up after a redeploy."""
    return logic.read_csv(SAMPLE)


def secret(name: str) -> str | None:
    """Read a setting from Streamlit secrets, else the environment. Never shown on the page."""
    try:
        value = st.secrets.get(name)
    except Exception:
        value = None
    return value or os.environ.get(name) or None


# ---------- 1. Data ----------
source = st.radio("Data", [SAMPLE_OPTION, UPLOAD_OPTION], horizontal=True)
try:
    if source == SAMPLE_OPTION:
        raw = load_sample(SAMPLE.stat().st_mtime_ns)
        source_key = "sample"
        st.caption("Sample data is synthetic: a made-up multi-branch service desk, 2,040 items, Oct to Dec 2026.")
    else:
        upload = st.file_uploader("CSV file", type="csv")
        if upload is None:
            st.stop()
        raw = logic.read_csv(upload)
        source_key = upload.file_id
        if len(raw) > MAX_ROWS:
            st.error(f"This demo takes up to {MAX_ROWS:,} rows. Your file has {len(raw):,}.")
            st.stop()
except logic.MappingError as exc:
    st.error(str(exc))
    st.stop()

# ---------- 2. Column mapping ----------
st.subheader("Column mapping")
guess = logic.guess_mapping(list(raw.columns))
options = [NONE] + list(raw.columns)
labels = {
    "item_id": "Item id *",
    "created_at": "Created date *",
    "category": "Category *",
    "closed_at": "Closed date",
    "location": "Location",
    "description": "Description",
}
mapping = {}
cols = st.columns(len(logic.FIELDS))
for col, field in zip(cols, logic.FIELDS):
    default = guess[field]
    choice = col.selectbox(labels[field], options, index=options.index(default) if default else 0, key=f"map_{field}")
    mapping[field] = None if choice == NONE else choice

# ---------- 3. Settings ----------
with st.expander("Advanced settings"):
    dayfirst = st.checkbox("Dates are day-first (dd/mm/yyyy)", value=False)
    at_risk_pct = st.slider("Flag as at risk after this share of the SLA (%)", 50, 95, 75)
    window_days = int(st.number_input("Repeat window (days)", min_value=7, max_value=180, value=30, step=1))
    min_count = int(st.number_input("Minimum items for a repeat", min_value=2, max_value=50, value=3, step=1))
    lift = st.slider("Flag a location at this many times the category's typical count", 1.0, 5.0, 2.0, step=0.5)

try:
    clean, skipped = logic.prepare(raw, mapping, dayfirst=dayfirst)
except logic.MappingError as exc:
    st.error(str(exc))
    st.stop()

st.subheader("Settings")
left, right = st.columns(2)
default_sla = left.number_input("Target time to close (SLA), hours", min_value=1.0, value=48.0, step=1.0)
as_of_date = right.date_input("Report as of", value=logic.default_as_of(clean).date())
as_of = pd.Timestamp(datetime.combine(as_of_date, time(23, 59, 59)))

with st.expander("SLA by category (optional)"):
    categories = sorted(clean["category"].unique())
    edited = st.data_editor(
        pd.DataFrame({"category": categories, "sla_hours": [None] * len(categories)}),
        column_config={
            "category": st.column_config.TextColumn("Category", disabled=True),
            "sla_hours": st.column_config.NumberColumn("SLA hours (blank = default)", min_value=1),
        },
        hide_index=True,
        key="overrides",
    )
    overrides = dict(zip(edited["category"], edited["sla_hours"]))

after_as_of = int((clean["created_at"] > as_of).sum())
notes = [f"{n} rows skipped ({reason.replace('_', ' ')})" for reason, n in skipped.items() if n]
if after_as_of:
    notes.append(f"{after_as_of} rows created after the as-of date left out")
if notes:
    st.caption("; ".join(notes) + ".")
in_scope = clean[clean["created_at"] <= as_of]
if in_scope.empty:
    st.warning("No items were created on or before the as-of date.")
    st.stop()

extra = {}
flagged = repeats = summary_labels = None

# ---------- 4. Delay view ----------
st.subheader("Delay view")
if mapping["closed_at"] is None:
    st.info("Map a closed date column to see the delay view.")
else:
    flagged, _ = logic.flag_sla(clean, as_of, default_sla, overrides, at_risk_pct / 100)
    counts = logic.status_counts(flagged)
    tiles = st.columns(len(counts))
    for tile, (status, n) in zip(tiles, counts.items()):
        tile.metric(status, f"{n:,}")
    st.caption("On track, At risk and Breached are open items. Met and Missed are closed items.")

    st.markdown("**Breached and at-risk items** (most overdue first; negative hours = time left)")
    st.dataframe(logic.overdue_table(flagged), hide_index=True, use_container_width=True)

    st.markdown("**Median time to close by category** (closed items, hours)")
    medians = logic.median_closure_by_category(flagged)
    st.dataframe(medians, hide_index=True, use_container_width=True)
    st.bar_chart(medians.set_index("category")["median_hours"])
    extra["sla_status"] = flagged["sla_status"]
    extra["hours_overdue"] = flagged["hours_overdue"].round(1)

# ---------- 5. Repeat problems by location ----------
st.subheader("Repeat problems by location")
if mapping["location"] is None:
    st.info("Map a location column to see repeat problems by location.")
else:
    n_locations = logic.distinct_locations(clean)
    caption = (
        f"{n_locations} distinct locations. Counts cover the {window_days} days up to {as_of_date:%d %b %Y}. "
        f"A location is listed when it has at least {min_count} items of a category and at least "
        f"{lift:g} times that category's typical count across locations."
    )
    if n_locations < 10:
        caption += " With few locations, most pairs have many items, so 'times typical' shows which ones stand out."
    st.caption(caption)
    repeats, repeat_flags = logic.location_repeats(clean, as_of, window_days, min_count, lift)
    if repeats.empty:
        st.success("No location stands out for any category in this window.")
    else:
        st.dataframe(repeats, hide_index=True, use_container_width=True)
    extra["location_repeat"] = repeat_flags

# ---------- 6. Root causes ----------
st.subheader("Root causes")
if mapping["description"] is None:
    st.info("Map a description column to see root causes.")
else:
    labels_series = None
    is_sample = source == SAMPLE_OPTION
    sample_mapping_ok = is_sample and mapping["item_id"] == "ticket_id" and mapping["description"] == "description"
    if is_sample:
        labels = causes.SAMPLE_LABELS
        st.caption("Labels for the sample: " + ", ".join(labels) + ".")
        truth = pd.read_csv(SAMPLE_TRUTH, dtype=str).set_index("ticket_id")["true_cause"]
        keyword_tags = pd.Series(
            [causes.keyword_tag(d, causes.SAMPLE_KEYWORDS) for d in clean["description"]],
            index=clean["item_id"].tolist(),
        )
        ai_tags = None
        if sample_mapping_ok and SAMPLE_AI_TAGS.exists():
            saved = pd.read_csv(SAMPLE_AI_TAGS, dtype=str)
            ai_tags = saved.set_index("ticket_id")["root_cause_label"]
            st.caption(
                f"AI tags made with {saved['model'].iloc[0]} on {saved['tagged_on'].iloc[0]}, saved in the repo."
            )
        else:
            st.caption("No saved AI tags for this view, so keyword tags are shown.")
        tags = ai_tags if ai_tags is not None else keyword_tags
        checks = [f"keyword rules match the intended cause on {causes.accuracy(keyword_tags, truth):.0%} of rows"]
        if ai_tags is not None:
            checks.append(f"AI tags match on {causes.accuracy(ai_tags, truth):.0%}")
        st.caption(
            "Sanity check on synthetic data (not a measure of model quality): " + "; ".join(checks) + "."
        )
        labels_series = in_scope["item_id"].map(tags)
        summary_labels = clean["item_id"].map(tags)
    else:
        labels = causes.parse_labels(
            st.text_area("Root-cause labels (one per line)", "\n".join(causes.STARTER_LABELS), height=200)
        )
        tag_key = (source_key, mapping["item_id"], mapping["description"], tuple(labels))
        stored = st.session_state.get("cause_tags")
        if stored and stored[0] != tag_key:
            stored = None
            st.session_state.pop("cause_tags", None)
        api_key = secret("GEMINI_API_KEY")
        used = st.session_state.get("ai_descriptions_used", 0)
        left = causes.remaining_quota(used)
        if not api_key:
            st.info("AI tagging needs a Gemini API key set by the app owner.")
        else:
            st.warning(
                "Descriptions are sent to Google's Gemini free tier, which may use them to improve its products. "
                "Only use synthetic or public data."
            )
            pool = clean[clean["description"].str.strip() != ""]
            if len(pool) > left:
                pool = pool.sample(n=left, random_state=0) if left else pool.iloc[0:0]
                st.caption(f"This session can tag {left} more descriptions, so a random {left} are used.")
            if st.button("Tag causes with AI", disabled=left == 0 or pool.empty):
                st.session_state["ai_descriptions_used"] = used + len(pool)  # counted even if tagging fails
                bar = st.progress(0.0, text="Tagging...")
                try:
                    result = causes.tag_with_gemini(
                        pool[["item_id", "description"]],
                        labels,
                        causes.make_client(api_key),
                        model=secret("GEMINI_MODEL") or causes.DEFAULT_MODEL,
                        on_progress=lambda done, total: bar.progress(done / total, text=f"Batch {done} of {total}"),
                    )
                    stored = (tag_key, result)
                    st.session_state["cause_tags"] = stored
                except causes.TaggingError as exc:
                    st.error(str(exc))
                bar.empty()
            if left == 0:
                st.caption("This session has used its 500 AI descriptions.")
        if stored:
            labels_series = in_scope["item_id"].map(stored[1])
            summary_labels = clean["item_id"].map(stored[1])
        else:
            st.info("No root-cause tags yet.")
    if labels_series is not None:
        tagged = in_scope.assign(root_cause_label=labels_series).dropna(subset=["root_cause_label"])
        if not tagged.empty:
            st.dataframe(causes.cause_summary(tagged), hide_index=True, use_container_width=True)
        extra["root_cause_label"] = labels_series

# ---------- 7. Weekly summary ----------
st.subheader("Weekly summary")
facts = summary.weekly_facts(clean, as_of, flagged, repeats, summary_labels)
summary_text = summary.render_summary(facts)
with st.container(border=True):
    st.markdown(summary_text)
st.caption("Every figure is computed from the data; no AI is used for this summary.")
if source != SAMPLE_OPTION and summary_labels is not None and summary_labels.isna().any():
    st.caption("Top causes come from the AI-tagged rows only.")
st.download_button("Download summary (text)", summary_text, file_name="weekly_summary.txt", mime="text/plain")

if extra:
    st.download_button(
        "Download results (CSV)",
        data=logic.to_safe_csv(logic.download_frame(raw, in_scope.index, extra)),
        file_name="ops_tracker_flags.csv",
        mime="text/csv",
    )
