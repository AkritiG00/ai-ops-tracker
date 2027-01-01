# Goldfish review round 1 (spec v1), 2027-01-01
Reviewers (fresh subagents, spec only): Zoom Out (stage 5), Comprehension (stage 6), Design Critic (stage 7).
Consolidated:
- Blocker (Zoom Out + Critic + Comprehension): NYC 311 "descriptor" is likely a pick-list, not free text, so the AI cause feature would just regroup an existing column. Fixed in v2: Sample B with written narratives; Phase 0 verifies.
- Blocker (Critic): public link + live LLM tagging up to 20k rows; spending cap turns cost into outage. Fixed: stored sample results, 500-description cap per session, button-only.
- Major (all three): number-check on LLM summary fragile and overstated. Fixed: template filled by code, LLM writes one no-digit sentence with rule fallback.
- Major (all three): per-file cache contradicts "nothing stored"; Streamlit is one shared process. Fixed: session-only state, no shared cache.
- Major (Comprehension + Critic + Zoom Out): undefined breach rate, week boundaries, Met/Missed, repeat_flag, as-of handling, bad rows. Fixed with explicit rules and a data-check table.
- Major (Critic): no label-quality measure; random label proposal unstable. Fixed: fixed label lists, Other share, 100-row hand-label agreement vs keyword baseline.
- Major (Critic): prompt injection and CSV formula injection. Fixed.
- Nits: too many settings (moved to Advanced), status fallback dropped, borough too coarse (ZIP), alternatives for labelling and hosting added, Indus Towers explained.
