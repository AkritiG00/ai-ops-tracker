# AI Ops Tracker

Upload any operations log (tickets, orders, complaints) as a CSV and get three answers:

1. **Which items are late**, or about to be late, against the turnaround target (SLA)?
2. **Which problems keep coming back**, at the same location or with the same root cause written in different words?
3. **What should the manager know this week**, in one short summary?

> Status: design stage. No code yet. See the [design spec](docs/designs/ai-ops-tracker.md).

## Why

Ops teams in every industry answer these questions by hand in Excel every week. The "same root cause" question is usually skipped because free-text descriptions are hard to group in a spreadsheet. This project uses plain code for the arithmetic and AI for the one job a pivot table can't do: reading free text and tagging its root cause.

## How it works (planned)

| Step | How |
|---|---|
| Column mapping | Map any CSV to a fixed schema: id, created, closed, category, location, description |
| Delay flags | Plain arithmetic: On track / At risk / Breached (open), Met / Missed (closed) |
| Location repeats | Same category at the same location 3+ times in the last 30 days |
| Cause repeats | An LLM tags each description with one label from a fixed list; accuracy checked against 100 hand-labelled rows |
| Weekly summary | A template filled by code; every figure is computed, not generated |

## Tech (planned)

Python, Streamlit, pandas, a small hosted LLM with structured output. Hosted on Streamlit Community Cloud.

## Roadmap

- [ ] Phase 0: confirm sample datasets, cost estimate, label lists
- [ ] Phase 1: upload, column mapping, delay flags
- [ ] Phase 2: location repeats
- [ ] Phase 3: AI cause tagging with an accuracy check
- [ ] Phase 4: weekly summary
- [ ] Phase 5: deploy, demo video

## Data

Demo uses public datasets only. No real company or customer data is used anywhere in this project.

## Method

Designed with the [Elephant-Goldfish Model](https://github.com/google/elephant-goldfish-model): the spec was drafted with full context, then reviewed by fresh AI reviewers that saw only the document. Review notes are in [docs/reviews](docs/reviews/).

## Author

Akriti Gautam
