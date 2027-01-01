"""AI Ops Tracker: Streamlit page. Run with: streamlit run app.py"""

from datetime import datetime, time
from pathlib import Path

import pandas as pd
import streamlit as st

from tracker import logic

SAMPLE = Path(__file__).parent / "data" / "sample_service_desk.csv"
MAX_ROWS = 20_000
NONE = "(none)"
SAMPLE_OPTION = "Use sample data (synthetic service desk)"
UPLOAD_OPTION = "Upload a CSV"

st.set_page_config(page_title="AI Ops Tracker", layout="wide")
st.title("AI Ops Tracker")
st.caption("Upload any operations log (tickets, orders, complaints) and see what is late.")
st.warning("Demo only. Do not upload real company or customer data.")


@st.cache_data
def load_sample() -> pd.DataFrame:
    return logic.read_csv(SAMPLE)


# ---------- 1. Data ----------
source = st.radio("Data", [SAMPLE_OPTION, UPLOAD_OPTION], horizontal=True)
try:
    if source == SAMPLE_OPTION:
        raw = load_sample()
        st.caption("Sample data is synthetic: a made-up multi-branch service desk, 2,040 items, Oct to Dec 2026.")
    else:
        upload = st.file_uploader("CSV file", type="csv")
        if upload is None:
            st.stop()
        raw = logic.read_csv(upload)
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

if mapping["closed_at"] is None:
    st.info("Map a closed date column to see the delay view.")
    st.stop()

flagged, after_as_of = logic.flag_sla(clean, as_of, default_sla, overrides, at_risk_pct / 100)

notes = [f"{n} rows skipped ({reason.replace('_', ' ')})" for reason, n in skipped.items() if n]
if after_as_of:
    notes.append(f"{after_as_of} rows created after the as-of date left out")
if notes:
    st.caption("; ".join(notes) + ".")
if flagged.empty:
    st.warning("No items were created on or before the as-of date.")
    st.stop()

# ---------- 4. Delay view ----------
st.subheader("Delay view")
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

st.download_button(
    "Download results (CSV)",
    data=logic.to_safe_csv(logic.download_frame(raw, flagged)),
    file_name="ops_tracker_flags.csv",
    mime="text/csv",
)
