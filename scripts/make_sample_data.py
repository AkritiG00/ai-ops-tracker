"""Generate the synthetic sample file data/sample_service_desk.csv.

A fictional multi-branch customer service desk. Also writes data/sample_true_causes.csv,
the cause each description was generated from (used to sanity-check cause tagging). Every value is made up by this script
(seed 42), so the same file is produced on every run. Run from the repo root:

    python scripts/make_sample_data.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
N_ITEMS = 2000
HOTSPOT_ITEMS = 40
END = pd.Timestamp("2026-12-31 23:59")
DAYS = 84

# Category -> typical hours to close (only used to make durations look realistic).
CATEGORIES = {
    "Payment issue": 24,
    "Account access": 8,
    "Delivery delay": 72,
    "Billing error": 48,
    "Product fault": 96,
    "Service complaint": 48,
}
BRANCHES = ["North", "South", "East", "West", "Central", "Airport", "Harbour", "University"]

# Root causes cut across categories, so tagging causes is not the same as grouping by category.
CAUSE_MIX = {
    "Payment issue": {"Payment gateway error": 0.5, "System outage": 0.3, "Process not followed": 0.2},
    "Account access": {"System outage": 0.4, "Customer data error": 0.4, "Staff shortage": 0.2},
    "Delivery delay": {"Courier failure": 0.5, "Staff shortage": 0.3, "Customer data error": 0.2},
    "Billing error": {"Wrong information given": 0.4, "System outage": 0.3, "Process not followed": 0.3},
    "Product fault": {"Faulty product batch": 0.7, "Process not followed": 0.3},
    "Service complaint": {"Staff shortage": 0.5, "Wrong information given": 0.3, "Process not followed": 0.2},
}
WORDINGS = {
    "Payment gateway error": [
        "Card payment failed at checkout but money was deducted",
        "UPI transaction stuck in pending, amount debited",
        "Payment page timed out and showed an error",
        "Gateway declined the payment twice though the card is fine",
    ],
    "System outage": [
        "App was down, could not log in or pay",
        "Website not loading for most of the morning",
        "Server error every time I try, nothing works",
        "Portal unavailable, got a maintenance page for hours",
    ],
    "Process not followed": [
        "Agent skipped the verification step and the request got rejected",
        "Was told to resubmit the form because a step was missed",
        "Refund not raised even though I was promised it would be",
        "Supervisor approval was never taken so it is still on hold",
    ],
    "Customer data error": [
        "My address is wrong in your records",
        "KYC details do not match, name spelled wrong",
        "Old phone number on file so OTP never arrives",
        "Pin code entered incorrectly at registration",
    ],
    "Staff shortage": [
        "Nobody at the counter, waited over an hour",
        "Call centre keeps saying all agents are busy",
        "Only one person handling the whole queue today",
        "No one picked up my complaint for days, they said team is short",
    ],
    "Courier failure": [
        "Courier marked delivered but nothing arrived",
        "Parcel stuck at the hub for a week",
        "Delivery partner did not turn up in the slot",
        "Package returned to sender without any attempt",
    ],
    "Wrong information given": [
        "Was quoted one fee on the phone and charged another",
        "Branch staff gave different answers to the same question",
        "Told it would be done in two days, still waiting",
        "Advised the wrong form, had to start again",
    ],
    "Faulty product batch": [
        "Device stopped working within a week",
        "Item arrived damaged, same problem as my last order",
        "Product overheats after a few minutes of use",
        "Replacement unit has the same defect",
    ],
}


def make(rng: np.random.Generator) -> pd.DataFrame:
    start = END - pd.Timedelta(days=DAYS)
    cats = rng.choice(list(CATEGORIES), size=N_ITEMS)
    branches = rng.choice(BRANCHES, size=N_ITEMS)
    offsets = rng.uniform(0, DAYS * 24, size=N_ITEMS)
    created = [start + pd.Timedelta(hours=h) for h in offsets]

    # Planted repeat hotspot for Phase 2: extra delivery delays at Harbour in the last 30 days.
    h_offsets = rng.uniform((DAYS - 30) * 24, DAYS * 24, size=HOTSPOT_ITEMS)
    cats = np.concatenate([cats, ["Delivery delay"] * HOTSPOT_ITEMS])
    branches = np.concatenate([branches, ["Harbour"] * HOTSPOT_ITEMS])
    created += [start + pd.Timedelta(hours=h) for h in h_offsets]

    rows = []
    for cat, branch, c in zip(cats, branches, created):
        c = c.floor("min")
        mix = CAUSE_MIX[cat]
        cause = rng.choice(list(mix), p=list(mix.values()))
        text = str(rng.choice(WORDINGS[cause]))
        days_before_end = (END - c).total_seconds() / 86400
        p_open = 0.06 + 0.5 * np.exp(-days_before_end / 5)
        closed = ""
        if rng.random() >= p_open:
            hours = rng.lognormal(mean=np.log(0.7 * CATEGORIES[cat]), sigma=0.6)
            close_time = (c + pd.Timedelta(hours=float(hours))).floor("min")
            if close_time <= END:
                closed = close_time.strftime("%Y-%m-%d %H:%M")
        rows.append({
            "opened_at": c.strftime("%Y-%m-%d %H:%M"),
            "resolved_at": closed,
            "issue_type": cat,
            "branch": branch,
            "description": text,
            "true_cause": str(cause),
        })

    df = pd.DataFrame(rows).sort_values("opened_at", kind="stable").reset_index(drop=True)
    df.insert(0, "ticket_id", [f"T{i:05d}" for i in range(1, len(df) + 1)])
    return df


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "data" / "sample_service_desk.csv"
    out.parent.mkdir(exist_ok=True)
    full = make(np.random.default_rng(SEED))
    full.drop(columns="true_cause").to_csv(out, index=False)
    truth = out.parent / "sample_true_causes.csv"
    full[["ticket_id", "true_cause"]].to_csv(truth, index=False)
    print(f"Wrote {len(full)} rows to {out} and {truth.name}; open share {(full['resolved_at'] == '').mean():.1%}")
