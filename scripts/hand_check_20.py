"""Independent check of 20 sample rows: recompute each status with plain Python
(no tracker code) and compare with the app's logic. Writes docs/checks/phase1_hand_check.csv
so the same rows can be checked by hand in Excel. Run from the repo root:

    python scripts/hand_check_20.py
"""

import csv
import random
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tracker import logic  # noqa: E402

SLA = 48.0
AT_RISK = 0.75
FMT = "%Y-%m-%d %H:%M"

with open(ROOT / "data" / "sample_service_desk.csv", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))

latest = max(datetime.strptime(r["opened_at"], FMT) for r in rows)
as_of = latest.replace(hour=23, minute=59, second=59)

random.seed(20)
open_rows = [r for r in rows if not r["resolved_at"]]
closed_rows = [r for r in rows if r["resolved_at"]]
picked = random.sample(open_rows, 8) + random.sample(closed_rows, 12)


def by_hand(r):
    created = datetime.strptime(r["opened_at"], FMT)
    closed = datetime.strptime(r["resolved_at"], FMT) if r["resolved_at"] else None
    is_open = closed is None or closed > as_of
    age = ((as_of if is_open else closed) - created).total_seconds() / 3600
    if is_open:
        status = "Breached" if age > SLA else "At risk" if age > AT_RISK * SLA else "On track"
    else:
        status = "Met" if age <= SLA else "Missed"
    return round(age, 2), status


raw = logic.read_csv(ROOT / "data" / "sample_service_desk.csv")
clean, _ = logic.prepare(raw, logic.guess_mapping(list(raw.columns)))
flagged, _ = logic.flag_sla(clean, logic.pd.Timestamp(as_of), SLA, None, AT_RISK)
app = flagged.set_index("item_id")

out_rows, mismatches = [], 0
for r in picked:
    age, status = by_hand(r)
    app_status = app.loc[r["ticket_id"], "sla_status"]
    app_age = round(float(app.loc[r["ticket_id"], "age_hours"]), 2)
    ok = status == app_status and abs(age - app_age) < 0.01
    mismatches += not ok
    out_rows.append({
        "ticket_id": r["ticket_id"], "opened_at": r["opened_at"], "resolved_at": r["resolved_at"],
        "as_of": as_of.strftime("%Y-%m-%d %H:%M:%S"), "sla_hours": SLA,
        "age_hours_by_hand": age, "status_by_hand": status,
        "age_hours_app": app_age, "status_app": app_status, "match": "yes" if ok else "NO",
    })

dest = ROOT / "docs" / "checks" / "phase1_hand_check.csv"
dest.parent.mkdir(parents=True, exist_ok=True)
with open(dest, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(out_rows[0]))
    w.writeheader()
    w.writerows(out_rows)
print(f"{len(out_rows) - mismatches} of {len(out_rows)} rows match. Written to {dest.relative_to(ROOT)}")
sys.exit(1 if mismatches else 0)
