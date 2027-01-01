"""Tag the synthetic sample with Gemini once and save the result, so the public demo makes no live AI calls.

Run from the repo root with your key in the environment (never commit the key):

    GEMINI_API_KEY=... python scripts/pretag_sample.py

Writes data/sample_ai_tags.csv (ticket_id, root_cause_label, model, tagged_on) and prints the
sanity-check score against the intended causes. Each distinct text is sent once: about 1,860 texts,
so roughly 38 requests, paced a few seconds apart (about 3 minutes).
"""

import os
import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tracker import causes, logic  # noqa: E402


def main() -> int:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        print("Set GEMINI_API_KEY first.")
        return 1
    model = os.environ.get("GEMINI_MODEL") or causes.DEFAULT_MODEL
    raw = logic.read_csv(ROOT / "data" / "sample_service_desk.csv")
    items = raw.rename(columns={"ticket_id": "item_id"})[["item_id", "description"]]
    tags = causes.tag_with_gemini(
        items, causes.SAMPLE_LABELS, causes.make_client(key), model=model,
        on_progress=lambda d, t: print(f"batch {d} of {t}"),
    )
    out = pd.DataFrame({
        "ticket_id": tags.index,
        "root_cause_label": tags.values,
        "model": model,
        "tagged_on": date.today().isoformat(),
    })
    out.to_csv(ROOT / "data" / "sample_ai_tags.csv", index=False)
    truth = pd.read_csv(ROOT / "data" / "sample_true_causes.csv", dtype=str).set_index("ticket_id")["true_cause"]
    print(f"Saved {len(out)} tags. Match with intended cause: {causes.accuracy(tags, truth):.1%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
