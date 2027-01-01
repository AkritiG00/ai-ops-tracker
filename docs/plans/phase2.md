# Phase 2 implementation plan: location repeats

Spec: [docs/designs/ai-ops-tracker.md](../designs/ai-ops-tracker.md) sections 3 (G3a), 5 (item 2, location part; item 4 `location_repeat`), 6.3. Builds on Phase 1 ([phase1.md](phase1.md)).

## Design change (recorded in spec 6.3 as an amendment)

Spec 6.3 flags any category + location pair with at least 3 items in the last 30 days. On coarse locations (a few branches or boroughs) almost every pair passes that bar, so the view becomes noise. This was raised in the first Goldfish review and is visible in the synthetic sample: 6 categories × 8 branches with about 15 items per pair in 30 days.

Change: a pair is flagged only if **both**
- items in the window ≥ minimum count (default 3), and
- items in the window ≥ lift × the category's typical count (default lift 2.0),

where the category's typical count is the median of that category's counts across all locations that had at least one item of that category in the window. The table shows "times typical" (count ÷ typical) so a manager sees how unusual each hotspot is. Lift is an Advanced setting (1.0–5.0, step 0.5); setting it to 1.0 gives almost the original spec rule.

## File boundary

- `tracker/logic.py`: add `location_repeats`, change `download_frame`.
- `app.py`: add the repeats view and the two Advanced settings; show the repeats view even when closed_at is not mapped; keep the delay view as is.
- `tests/test_logic.py`: new tests below; update the download test.
- `tests/test_app.py`: assert the repeats table shows Harbour / Delivery delay on the sample.
- `docs/designs/ai-ops-tracker.md`: one amendment line in 6.3.
- `README.md`: status and roadmap tick.
- Also mirror the spec change to the shared project copy.

## tracker/logic.py

`location_repeats(df, as_of, window_days=30, min_count=3, lift=2.0) -> tuple[DataFrame, Series]`
1. If `location` not in df: raise ValueError("location not mapped").
2. Window rows: `as_of - window_days days < created_at <= as_of`. Rows whose location is "(blank)" are left out of counting and never flagged.
3. `counts` = number of window rows per (category, location).
4. `typical` per category = median of that category's counts (float); `times_typical` = count ÷ typical, rounded to 1 dp.
5. `flagged` = count ≥ min_count and count ≥ lift × typical.
6. Table: flagged pairs only, columns `category, location, items_in_window, typical_for_category, times_typical`; `typical_for_category` rounded to 1 dp; sorted by items_in_window desc, then times_typical desc, then category, location asc; index reset.
7. Item flags: boolean Series over df.index, True for window rows whose pair is flagged, else False (rows outside the window are False).
8. Return (table, item_flags).

`distinct_locations(df) -> int`: number of distinct non-"(blank)" locations.

`download_frame(original, index, extra: dict[str, Series]) -> DataFrame`: `original.loc[index]` with each extra column appended in the given order (values aligned on index). Callers:
- closed_at mapped: index = flagged.index, extra = sla_status, hours_overdue (1 dp), then location_repeat if location mapped.
- closed_at not mapped: index = prepared rows created on or before as-of, extra = location_repeat only.
If neither closed_at nor location is mapped, no download button.

## app.py
- Advanced expander gains: "Repeat window (days)" number input 7–180 default 30; "Minimum items for a repeat" 2–50 default 3; "Flag when this many times the category's typical count" slider 1.0–5.0 step 0.5 default 2.0.
- New section "Repeat problems by location" after the delay view (or in place of it when closed_at is not mapped). Shown only if location is mapped; else an info line "Map a location column to see repeat problems by location."
  - Caption: "{n} distinct locations. Counts cover the {N} days up to {as-of date}." If n < 10, add "With few locations, most pairs have many items; the 'times typical' column shows which ones stand out."
  - Table from `location_repeats`; if empty, st.success("No location stands out for any category in this window.").
- The closed_at-not-mapped path no longer calls st.stop() before the repeats view; it shows the info line for the delay view and continues.
- Download button label and file name unchanged.

## Tests (tests/test_logic.py)
Fixture: as_of 2026-12-31 23:59:59, window 30 days, categories A and B, locations L1–L4.
- A: L1 has 9 items in window, L2 3, L3 3, L4 2 → typical = median(9,3,3,2) = 3.0; L1 flagged (9 ≥ 3 and 9 ≥ 6), times typical 3.0; L2/L3 not (3 < 6).
- B: L1 has 2 items → min count fails, not flagged even though lift is fine.
- One A/L1 item created 31 days before as-of → outside window, not counted, flag False.
- One A item with location "(blank)" → not counted, flag False.
- One item created after as-of → not counted.
Assertions: table has one row (A, L1, 9, 3.0, 3.0); item flags True exactly for the 9 A/L1 window rows; lift=1.0 flags A/L1, A/L2, A/L3 (3 ≥ 3) but not A/L4 (2 < 3, min count); raises when location not mapped; distinct_locations ignores "(blank)".
- Sample file: with defaults the table's first row is Delivery delay / Harbour, and no more than 5 pairs are flagged.
- download_frame: column order with both and with only location_repeat.

## Done when
`pytest` passes, the app test sees Harbour / Delivery delay in the repeats table, and the sample shows a short list, not every pair.

## Review resolutions (Goldfish implementation-readiness review)

These override the plan above where they differ.

1. **Fixture B:** B has L1 = 2, L2 = 1, L3 = 1 items → typical 1.0, lift check passes (2 ≥ 2), only the minimum count (2 < 3) blocks it.
2. **Lift 1.0 wording:** "Lift 1.0 flags pairs at or above the category's median (and at or above the minimum count)." It does not restore the original spec rule, on purpose.
3. **Known limit, stated on purpose:** at lift ≥ 2.0 a category seen at only 1 or 2 locations can never be flagged, because there is nothing to compare against. Test: 10 items at L1 and 1 at L2 → not flagged at lift 2.0.
4. **No closed_at path:** after prepare, rows created after the as-of date are counted in the app (`created_at > as_of`) for the skipped note, which is shown on every path. If no rows fall on or before the as-of date: warning and stop, before either view. One shared download button at the end of the page, after the repeats view. New AppTest sets `map_closed_at` to "(none)" and asserts: no exception, no metrics, repeats table present with Harbour / Delivery delay, download button present. Tests find the repeats table by its columns.
5. **Edges and contracts:** window is `as_of − N days < created_at ≤ as_of`; tests pin both edges. Empty result → table with the 5 columns and no rows; item flags all False over df.index. `items_in_window` is int. `download_frame` does no rounding; the caller rounds hours_overdue to 1 dp. Expected download columns: with both → original columns + `sla_status, hours_overdue, location_repeat`; location only → original columns + `location_repeat`.
6. **Files:** shared copy is `/mnt/project-files/ai-ops-tracker/docs/designs/ai-ops-tracker.md`. Spec edits: 4 Settings (add lift to Advanced), 5 item 2 (flag rule wording), 6.3 amendment paragraph. README: status line mentions Phase 2; roadmap line "- [x] Phase 2: location repeats".
