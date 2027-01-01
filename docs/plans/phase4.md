# Phase 4 implementation plan: weekly manager summary

Spec: [docs/designs/ai-ops-tracker.md](../designs/ai-ops-tracker.md) sections 3 (G4), 5 (item 3), 6.5. No AI: every figure comes from code.

## Definitions (from spec 6.5)
- `as_of` is the same end-of-day timestamp the app already uses.
- This week = `as_of − 7 days < created_at/closed_at ≤ as_of`. Last week = `as_of − 14 days < t ≤ as_of − 7 days`.
- Statuses come from `logic.flag_sla` run once at `as_of`; items closed in either week have `closed_at ≤ as_of`, so their Met/Missed status is final.

## File boundary
- `tracker/summary.py` (new), `tests/test_summary.py` (new), `app.py` (new section "Weekly summary" after Root causes, before the download button), `tests/test_app.py` (one check), `README.md` (status, roadmap tick).

## tracker/summary.py
`weekly_facts(clean, as_of, flagged=None, repeat_table=None, cause_labels=None) -> dict`
- `clean`: prepared rows (all, not only in-scope). `flagged`: output of flag_sla or None (no closed_at). `repeat_table`: output of location_repeats or None. `cause_labels`: Series aligned to clean's index (NaN = untagged) or None.
- Keys (missing inputs give None):
  - `week_start`, `week_end`: dates (as_of − 7 days + 1 day, as_of), for the heading.
  - `created_this_week`, `created_last_week`: counts by created_at.
  - `closed_this_week`, `closed_last_week`: counts by closed_at (flagged only).
  - `missed_rate_this_week`, `missed_rate_last_week`: Missed ÷ closed in that week, as a percentage rounded to whole number; None when nothing closed.
  - `missed_change_pts`: this − last (whole percentage points) when both exist, else None.
  - `open_breached`: count of status Breached in flagged.
  - `top_repeats`: up to 3 strings "Category at Location (n this week)" from repeat_table pairs, ranked by items created this week in that pair (ties: repeat_table order); pairs with 0 this week left out.
  - `top_causes`: up to 3 strings "Label (n)" from cause_labels for rows created this week, "Other" left out, ranked by count then label.
  - `focus`: first of top causes' label, else first top repeat, else None.

`render_summary(facts) -> str`: sentences in this order, each only if its facts exist:
1. "Week ending {week_end:%d %b %Y}."
2. "{created_this_week} items were raised this week ({created_last_week} the week before)."
3. If closed_this_week: "{closed_this_week} items were closed; {missed_rate_this_week}% of them missed SLA" + (", up/down {abs(change)} points on last week" if change not None and ≠ 0; ", the same as last week" if 0) + "." If closed_this_week == 0: "No items were closed this week."
4. If open_breached is not None: "{open_breached} open items are past SLA."
5. If top_repeats: "Repeat hotspots: " + "; ".join(top_repeats) + "."
6. If top_causes: "Top causes this week: " + "; ".join(top_causes) + "."
7. If focus: "Suggested focus: {focus}."
Numbers use thousands separators. Sentences joined by single spaces.

## app.py
- Section "Weekly summary": `facts = summary.weekly_facts(clean, as_of, flagged_or_None, repeats_or_None, labels_on_clean_or_None)`; show `st.markdown` of the text inside a bordered container; caption "Every figure is computed from the data; no AI is used for this summary."; `st.download_button("Download summary (text)", text, file_name="weekly_summary.txt")`.
- The app keeps `flagged`, `repeats` and the cause labels in variables set to None when their view is unavailable. Cause labels for the summary are mapped onto `clean` (not only in-scope rows) the same way as for in-scope rows.

## Tests
Fixture: as_of 2026-12-31 23:59:59, SLA 24 h.
- This week: 4 created (Dec 26–31); 3 closed this week, 1 Missed → 33%.
- Last week: 2 created (Dec 19–24); 2 closed last week, 0 Missed → 0%; change +33 → "up 33 points".
- One open item created Dec 28 00:00 → Breached (> 24 h).
- One row created Dec 24 23:59:59 exactly 7 days before as_of → counts as last week (boundary).
Assertions: each fact; render text equal to an exact expected string; no closed_at → no closing/Missed/breached sentences; zero closed this week → "No items were closed this week."; change 0 → "the same as last week"; top_repeats ranks by this week's items and drops 0; top_causes drops Other; focus falls back to repeat, then None; thousands separator (1,234).
App test: sample shows "Weekly summary" text containing "Week ending 31 Dec 2026" and a download button labelled "Download summary (text)".

## Done when
pytest passes and the sample shows a summary whose figures match the delay, repeats and cause views.

## Review resolutions (Goldfish implementation-readiness review)
1. `test_app_without_closed_date_still_shows_repeats` changes to assert a download button labelled "Download results (CSV)" exists (the summary adds a second button). test_app.py edits are in the boundary.
2. The test fixture is written as literal rows in tests/test_summary.py with the full expected sentence text.
3. Rates are rounded half-up to whole percent; the change is the difference of the rounded rates. Counts of 1 use singular wording: "1 item was raised", "1 item was closed; …", "1 open item is past SLA".
4. app.py: `flagged = repeats = summary_labels = None` before the delay view; `summary_labels = clean["item_id"].map(tags)` (sample) or `clean["item_id"].map(stored[1])` (upload, when tagged); the summary section renders always, between Root causes and the download block. For uploads tagged from a random subset, a caption says top causes come from the AI-tagged rows only.
5. Focus text: "Suggested focus: {label}, the most frequent cause this week." or, from repeats, "Suggested focus: {Category} at {Location}, the busiest repeat hotspot this week." (no count). `week_start` dropped. Done when: open_breached equals the Breached tile; each top repeat pair is in the repeats table; each top cause is in the cause table (checked in the app test on the sample).
