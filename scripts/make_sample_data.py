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


# ---------------------------------------------------------------------------
# Varied description text (added after Phase 3). Each description is built from an
# optional opener, a core sentence that carries the cause, sometimes a misleading
# side remark that mentions another theme, and an optional closing line.
# Text uses its own random generator (seed 43) so every other column of the
# sample stays exactly as it was.
# ---------------------------------------------------------------------------
TEXT_SEED = 43

CORES = {
    "Payment gateway error": [
        "Tried to pay three times, each attempt failed but my account balance went down",
        "Money left my account yet the order shows unpaid",
        "The pay button just spins and then says something went wrong",
        "Money left my bank but your payment page showed failed",
        "UPI app shows success, your checkout shows payment pending",
        "Payment screen froze after I entered my card and I was charged anyway",
        "Auto-debit failed even though there was enough balance",
        "Checkout keeps rejecting my card with a generic error",
        "Got charged twice for a single purchase",
        "The card screen asked for the one-time code and then threw me back to the cart",
        "Net banking page timed out half way and now I don't know if I paid",
        "Amount was taken but no receipt, no confirmation, nothing",
        "Wallet payment bounced back with an error code I don't understand",
        "Refund of the failed transaction still hasn't reached me",
    ],
    "System outage": [
        "Couldn't get into the app at all this morning",
        "Your site was showing a blank white screen for hours",
        "Every page I open says service temporarily unavailable",
        "Login keeps failing for everyone in my office, not just me",
        "The portal crashed right when I was submitting",
        "Branch staff said their computers were not working so they couldn't help",
        "Nothing loads, tried two phones and a laptop",
        "The whole thing froze and kicked me out",
        "Staff told me the network was gone for the day",
        "App says try again later, it has said that since yesterday",
        "Server seems down, pages time out one after another",
        "Online banking was not reachable the whole evening",
        "Website shows an error 500 on every click",
        "The kiosk at the branch was dead, staff said the system was down",
        "Could not log in, then could not reset either, everything offline",
    ],
    "Process not followed": [
        "My request was closed without anyone checking the documents I sent",
        "Nobody did the callback that was promised as part of the procedure",
        "They asked me to fill the same form again because the first one was never logged",
        "Complaint was marked resolved but nothing was actually done",
        "The agent forgot to escalate it even after I asked",
        "I was never sent the acknowledgement number you are supposed to give",
        "Verification was done wrongly so the request bounced",
        "It has been sitting with the manager for signature for ten days",
        "The return was accepted at the counter but never entered in the system",
        "They said the refund needs a form nobody mentioned before",
        "My file was passed on without the checklist being completed",
        "The second-level review that is mandatory was skipped",
        "Closed my ticket without asking me if the issue was fixed",
        "Requested a written confirmation as per policy, never got one",
        "The supervisor sign-off step was missed, so everything is stuck",
    ],
    "Customer data error": [
        "Letters keep going to the house I moved out of two years ago",
        "My surname is wrong on every document you send",
        "The mobile number you have is my old one so I never get messages",
        "Date of birth in your system doesn't match my ID",
        "You have linked someone else's email to my account",
        "The parcel went to the wrong flat number, the one on my profile is wrong",
        "My name is spelt differently on the card and the statement",
        "I updated my details last month but the old ones still show",
        "Statement shows a branch I have never visited as my home branch",
        "Couldn't verify myself because your records have the wrong city",
        "The account is under my maiden name even after I submitted the change",
        "Bill shows a PAN that is not mine",
        "OTP goes to a number I closed last year",
        "Your system has my gender wrong",
        "Statements are addressed to my father instead of me",
    ],
    "Staff shortage": [
        "Stood in the line for ninety minutes, just one counter open",
        "Rang the helpline six times and was on hold for forty minutes each time",
        "Was told to come back tomorrow because there aren't enough people today",
        "The single person at the desk was handling everything alone",
        "My email got a reply after twelve days saying they are overloaded",
        "Walk-in area packed and half the desks empty",
        "Chat said wait time is over an hour",
        "Waited all morning and the manager admitted they are short of hands this week",
        "Appointment got cancelled because the person was pulled to another branch",
        "Came during lunch and there was literally nobody to serve customers",
        "Queue token 87, they were serving 12 when I left",
        "Only two agents for the whole city, the helpline message said",
        "Branch had one cashier for a crowd of fifty",
        "Email auto-reply says responses are delayed due to limited staff",
        "My callback never came because the team is understaffed",
    ],
    "Courier failure": [
        "Tracking says handed over to me but I was home all day and nothing came",
        "The box has been stuck at the sorting centre since last Monday",
        "Delivery guy called, said he couldn't find the address, never came back",
        "Package came back to you without anyone trying to deliver",
        "Shipment shows in transit for nine days now",
        "The rider left it with a neighbour I don't know",
        "Logistics partner says they never received it from you",
        "It was promised by Friday, the shipping company keeps changing the date",
        "Received someone else's parcel instead of mine",
        "The delivery slot I booked was missed twice",
        "Courier marked it undeliverable though I was waiting at the gate",
        "Parcel was thrown over the gate and got soaked in the rain",
        "The tracking number doesn't exist on the courier's site",
        "Delivery agent asked me to collect it from their depot 20 km away",
        "Shipment got lost between two hubs according to the courier",
    ],
    "Wrong information given": [
        "The person on the phone said there was no charge, then I was charged",
        "Two staff members told me two different things about the same fee",
        "I was told no documents were needed, then it was rejected for missing documents",
        "They sent me to the wrong department three times",
        "The website says one rate, the branch says another",
        "Was assured the offer applied to me, now told it doesn't",
        "Helpline told me to submit form A, branch says it should have been form B",
        "The brochure I was given is out of date",
        "Agent said my request was approved, it wasn't",
        "I did exactly what your agent told me and it turned out to be the wrong steps",
        "The FAQ page gave an address that no longer exists",
        "Branch told me the account was active, it had been closed",
        "I was quoted zero processing fee on chat, the bill says 499",
        "Was told the card works abroad, it didn't",
        "Executive said I qualify for the upgrade, then the system said no",
    ],
    "Faulty product batch": [
        "Second unit in a month that broke the same way",
        "Screen flickers from day one",
        "Cracked inside the casing even though the outer box was perfect",
        "Battery dies within an hour, same as my friend's who bought the same model",
        "Gets very hot and smells of burning plastic",
        "The replacement you sent has exactly the same fault",
        "Stopped charging after four days",
        "Buttons don't respond half the time",
        "Something inside the unit rattles and the box was sealed and undamaged",
        "Same model keeps failing for everyone in my building",
        "Third customer this week at our store with this exact defect, the shopkeeper said",
        "Water leaks from the base, the store says it is a known issue with this lot",
        "Display went dead after a week, reviews online say the same",
        "Lid hinge snapped on first use, exactly like the last one",
        "Makes a loud grinding noise when switched on",
    ],
}

OPENERS = ["", "", "", "Hi, ", "Hello team, ", "Third time writing about this. ", "Urgent: ",
           "Sir/Madam, ", "Not happy at all. ", "Please help. "]
CLOSERS = ["", "", "", " Please sort this out.", " Call me back.", " Very disappointed.",
           " This is unacceptable.", " Need an update today.", " Thanks.", " Please escalate."]
# Side remarks that mention another theme's words but do not change the cause.
DECOYS = [
    " I have paid all my bills on time for years.",
    " I normally use your app without any trouble.",
    " My last order was delivered on time, so this is new.",
    " All my details were updated last year.",
    " The staff member I spoke to was polite, that is not the issue.",
    " I have been a customer for six years.",
    " I bought the same product before and it was fine.",
    " I am writing from my office.",
]
DECOY_SHARE = 0.3


def describe(cause: str, text_rng: np.random.Generator) -> str:
    core = str(text_rng.choice(CORES[cause]))
    opener = str(text_rng.choice(OPENERS))
    closer = str(text_rng.choice(CLOSERS))
    decoy = str(text_rng.choice(DECOYS)) if text_rng.random() < DECOY_SHARE else ""
    if opener and not opener.endswith(": "):
        core = core[0].lower() + core[1:] if opener.endswith(", ") else core
    return f"{opener}{core}.{decoy}{closer}".strip()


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

    text_rng = np.random.default_rng(TEXT_SEED)
    rows = []
    for cat, branch, c in zip(cats, branches, created):
        c = c.floor("min")
        mix = CAUSE_MIX[cat]
        cause = rng.choice(list(mix), p=list(mix.values()))
        rng.choice(WORDINGS[cause])  # kept so the main random stream, and every other column, stays unchanged
        text = describe(str(cause), text_rng)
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
