# AI Ops Tracker: design spec

Status: draft v3 (revised after two Goldfish review rounds). Author: Akriti. Date: 2027-01-01.

## 1. Problem statement

Operations teams in almost every industry (banking service desks, e-commerce order fulfilment, facilities, logistics, customer support) keep a log of work items: tickets, orders, complaints. Each item has a created time, a category, a closing time once done, and often a free-text description. Three questions come up every week and are usually answered by hand in Excel:

1. Which open items are late, or about to be late, against the agreed turnaround time?
2. Which problems keep coming back (same category in the same place, or the same underlying cause written in different words)?
3. What should the manager know this week, in a few lines?

Answering these by hand takes a few hours a week, differs between people, and the "same cause" question is mostly skipped because free-text descriptions are hard to group in a spreadsheet.

The AI Ops Tracker is a small web app that takes any such log as a CSV file and answers the three questions.

Built as a portfolio project. In a 3-minute demo it must show that the author can turn messy operations data into decisions and use AI where it adds something a pivot table cannot. It must work on data from any industry.

## 2. Users

- **Demo persona:** an operations manager who owns a queue of work items and reports upward weekly.
- **Actual audience:** interviewers who open a public link or watch a demo video, then ask how it works.
- **Builder:** the author. Background: advanced Excel (Power Query, pivots, XLOOKUP), basic Power BI, SQL and Alteryx, and one year in the operations PMO of Indus Towers (an Indian telecom tower company) tracking trouble-ticket closure and finding causes of repeat faults at sites. She will build it with an AI coding assistant and must be able to explain every part.

## 3. Goals and non-goals

### Goals
- G1. Accept a CSV of work items from any industry and map its columns to a fixed schema on one screen.
- G2. Flag each open item On track, At risk or Breached, and each closed item Met or Missed, against a turnaround target (SLA).
- G3. Surface repeats: (a) location repeats, the same category at the same location in the last N days; (b) cause repeats, descriptions written differently but pointing to the same root cause, counted across categories and locations.
- G4. Produce a weekly manager summary whose numbers are all computed by code.
- G5. Run as a public web page that opens with no sign-in and ships with pre-processed sample data.
- G6. Be small enough that the author can explain the whole design in 5 minutes.

### Non-goals
- No live connections to ticketing systems. CSV only.
- No accounts, no saved history between visits.
- No forecasting.
- No automatic actions (no emails, no ticket updates).
- No business-hours SLA calendars in v1 (see §10).
- No real employer or customer data anywhere in the project.

## 4. Inputs

### Schema (after column mapping)

| Field | Required | Meaning |
|---|---|---|
| item_id | yes | Unique id |
| created_at | yes | Date-time raised |
| closed_at | no | Date-time closed; an empty cell means still open. If not mapped, the delay view and delay lines of the summary are hidden |
| category | yes | Type of item |
| location | no | Site, branch, ZIP code, zone or owner team |
| description | no | Free text written by a person |

There is no "status" fallback: when the closing-time column exists, an empty cell means open. One rule for open vs closed.

### Settings
Shown on the main screen: one default SLA in hours, and the as-of date (default: the latest created_at in the file).
Inside an "Advanced" panel: per-category SLA overrides, at-risk threshold (default 75% of SLA), repeat window N (default 30 days), location-repeat minimum count (default 3), location-repeat lift (default 2.0 times the category's typical count; see 6.3).

### Size limits
- Non-AI views (delay, location repeats, summary): up to 20,000 rows, a practical limit for free hosting memory and page speed.
- AI cause tagging on an uploaded file: at most 500 descriptions per visitor session (random sample if the file is larger, and the screen says so).

### Sample data
Phase 0 first looks for one public dataset that has created and closed dates, a location and written descriptions; if one exists, it is the only sample. Otherwise two public datasets are bundled in the repo as fixed CSV extracts, pre-processed so the default demo makes no live AI calls, and the README says the demo uses two datasets:
- **Sample A, city service requests:** NYC 311 open data (created and closed dates, complaint type, ZIP code). Used for delay and location-repeat views.
- **Sample B, consumer complaints with written narratives:** default candidate is the US Consumer Financial Protection Bureau complaint database, whose published records include a consumer-written narrative. Used for the cause-repeat view. It is banking-related, which fits the author's target roles.

Amendment (Phase 1, 2027-01-01): the public datasets could not be downloaded from the build environment, so Phase 1 ships a synthetic sample (a made-up service desk generated by a seeded script, labelled synthetic in the app and README). Public extracts are added when their fields are confirmed.

Both field lists are unverified at the time of writing (not checked against the live sites). Phase 0 confirms that Sample A has usable created/closed dates and ZIP codes and that Sample B has real free text plus the dates the delay logic needs; if Sample B lacks a closing date, it is used for the cause view only.

## 5. Outputs

1. **Delay view:** counts of On track / At risk / Breached (open) and Met / Missed (closed); a table of breached and at-risk items sorted by hours overdue; median closure hours by category.
2. **Repeats view:**
   - Location repeats: category + location pairs with at least the minimum count and at least lift × the category's typical count in the last N days, ranked by count, with a "times typical" column.
   - Cause repeats: share of items per root-cause label, the categories and locations each label spans, three example descriptions per label, and the share tagged "Other".
3. **Weekly summary:** a short paragraph built from a code-filled template (§6.5), no AI. Downloadable as text.
4. **Download CSV:** input columns plus sla_status, hours_overdue, location_repeat (true/false), root_cause_label.

## 6. Core logic

### 6.1 Column mapping
The app guesses the mapping from column names and shows dropdowns to correct it. It stops with a clear message if a required column is missing or if more than 5% of created_at values cannot be read as dates.

### 6.2 Delay flags (no AI)
- All times are used as written in the file, with no time-zone conversion. Ages are in calendar hours.
- Item state as of the as-of date: items created after it are excluded; items closed after it count as open.
- age = (closed_at, or the as-of date if open) − created_at, in hours. SLA = category override, else default.
- Closed: Met if age ≤ SLA, else Missed.
- Open: Breached if age > SLA; At risk if age > threshold × SLA; else On track.

Data checks (rows are excluded and counted in a "rows skipped" note):

| Problem | Rule |
|---|---|
| created_at unreadable | skip row |
| closed_at before created_at | skip row |
| duplicate item_id | keep the first, skip the rest |

### 6.3 Location repeats (no AI)
Count items per category + location created in the N days up to the as-of date. Pairs at or above the minimum count are flagged; every item in a flagged pair gets location_repeat = true. Amendment (Phase 2, 2027-01-01): a pair is flagged only if it also has at least lift × the category's typical count (default 2.0), where typical = the median count for that category across the locations where it appears in the window. Reason: with coarse locations almost every pair passes a plain minimum count. Lift 1.0 flags pairs at or above the category's median; it does not restore the plain rule. Known limit: at lift 2.0 or more, a category seen at only one or two locations is never flagged, because there is nothing to compare against. Only shown when a location column is mapped. Coarse locations (few distinct values) make this view less useful; the screen shows the number of distinct locations so the user can judge.

### 6.4 Cause repeats (AI)
Descriptions say the same thing in different words ("AC not cooling", "cooling failure", "room too hot"). A large language model (LLM) tags each description with one root-cause label.

- **Label list:** each sample ships with a fixed list of 8–12 labels plus "Other", written by the author after reading the data, and locked on screen so the stored tags stay valid. For an uploaded file, the user can keep, edit or replace a generic starter list. (No automatic label proposal in v1: fixed lists give the same result on every run and are easier to explain.)
- **Tagging:** descriptions are sent in batches of 50, only after the user presses "Tag causes", with a progress bar. The request uses the provider's structured-output feature so the model must return, for each item_id, one label from the allowed list. Anything outside the list becomes "Other".
- **Prompt safety:** descriptions are placed in the prompt as quoted data with an instruction to ignore any instructions inside them. Because labels must come from the fixed list, the model cannot put new text on the page.
- **Quality:** the view shows the share tagged "Other"; above 20% it suggests editing the label list. Before release, the author hand-labels 100 Sample B rows and reports how often the model agrees (see §13), compared with a simple keyword-matching baseline.
- **Storage:** results for the samples are stored as files in the repo. Results for uploads live only in the visitor's own session memory and disappear when the tab closes. There is no cache shared between visitors.

Amendment (Phase 3, 2027-01-01): the author chose the Google Gemini API free tier (default model gemini-3.5-flash-lite) instead of a paid API. Each distinct description is sent once, cut to 1,000 characters; a 429 or 503 is retried once. Uploads are capped at 500 AI-tagged descriptions per session. There is no live AI call for the sample: its AI tags come from scripts/pretag_sample.py and are saved in the repo. Google may use free-tier prompts to improve its products, so only synthetic or public data is sent. For the synthetic sample, accuracy is measured against the cause each description was generated from, not hand labels.

### 6.5 Weekly summary (template, no AI)
- "This week" = the 7 days ending on the as-of date; "last week" = the 7 days before that.
- Figures computed by code: items created this week and last week; items closed this week; Missed rate = Missed ÷ items closed in the week; change in Missed rate in percentage points; open Breached count as of the as-of date; top 3 location-repeat pairs (already flagged over the N-day window) ranked by how many of their items were created this week; top 3 cause labels by count this week.
- These fill a fixed sentence template, for example: "142 items were raised this week (118 last week). 31% of items closed this week missed SLA, up 6 points. 12 open items are past SLA. Top repeat locations: ... Top causes: ... Suggested focus: <top cause label>, the most frequent cause this week."
- Lines for a view that is not available (no closed_at, no location, causes not tagged) are left out.
- AI is used for one job only, cause tagging, where a pivot table cannot follow. An AI-written summary sentence was dropped after review: with no numbers allowed it had nothing to add, and it needed a live call, a fuzzy check and a fallback.

## 7. Data flow

CSV upload or sample choice → column mapping → cleaned table (pandas) → delay flags and location repeats (pandas) → optional cause tagging on button press (LLM; sample results loaded from files) → facts table → template summary → screens and downloads.

The app runs as one Streamlit server process shared by all visitors; each visitor has their own session state. Streamlit re-runs the script on every click, so the LLM step runs only on the explicit button and its results are kept in session state, which prevents repeat calls when settings change.

## 8. Technology

- **App:** Python with Streamlit (turns a Python script into a web page with uploads, tables and charts; no web development needed).
- **Data:** pandas (table library, similar in spirit to Power Query).
- **LLM:** a small, low-cost hosted model through its official Python SDK with structured output (default: Anthropic Claude Haiku). API key stored as a hosting secret, never in code.
- **Hosting:** Streamlit Community Cloud (free, deploys from a public GitHub repo). Fallback: Hugging Face Spaces (also free, supports Streamlit).
- **Repo:** one public GitHub repo with README, sample CSVs, pre-tagged results and a demo video link.
- **Cost:** Phase 0 writes a token and cost estimate for tagging Sample B and for one 500-description upload at current prices, and sets a monthly spending cap on the API account. Because the default demo uses stored results and sample labels are locked, hitting the cap stops only upload tagging, not the demo. The 500-per-session limit resets when someone opens a new tab, so the monthly spending cap is the real control.
- Amendment (Phase 3): the LLM is Gemini on its free tier, with the key created in a Google Cloud project that has no billing account, so no charges can occur; the free tier's daily limits are the real control.

## 9. Alternatives considered

| Option | Why rejected |
|---|---|
| Excel + Power Query + pivots, Copilot for the summary | Author's strongest skill, but not openable as a link, Copilot needs a paid licence, and it reads as a spreadsheet, not an AI product. Kept as the way to explain the delay logic. |
| Power BI dashboard | Public web publishing needs a licence and is often blocked; no natural place for text tagging. |
| No-code automation (Zapier, Make, n8n) + Google Sheets | Many moving parts, run limits on free tiers, hard to show on one screen. |
| Google Sheets + Apps Script + an LLM | Free and workable. Rejected by author: Python is the more transferable skill for the target roles, and a sheet has to be shared to be demoed. |
| Full web stack (React, backend, database) | Far beyond what the author can build and explain; not needed for a demo. |
| LLM proposes labels automatically from a sample | Different label lists on each run and misses rare causes. Deferred past v1. |
| Embeddings + clustering, then LLM names each cluster | Repeatable and cheaper at large scale, but adds a second technique to explain and tune (number of clusters). Rejected by author for v1: fixed labels are simpler to explain; revisit if uploads grow. |
| Keyword rules only | No AI cost, but misses different wordings. Kept as the baseline the LLM is compared against. |

## 10. Risks and limits

| Risk | Mitigation |
|---|---|
| LLM mislabels descriptions | Fixed label list, structured output, "Other" share shown, example descriptions per label, measured agreement on 100 hand-labelled rows. README says labels are suggestions. |
| Wrong figures in the summary | No AI in the summary; every figure is computed by code and checked by hand on 20 rows in Phase 1. |
| Visitor uploads confidential data | Banner: "Demo only. Do not upload real company or customer data. Descriptions you tag are sent to an outside AI service." Nothing stored after the session. The author never uses current or former employer data. |
| Abuse of the public link or runaway cost | Default demo uses stored results; upload tagging capped at 500 per session and button-only; monthly spending cap is the real control. Kept on purpose: live upload tagging is what proves the AI part works on any industry's data. |
| Malicious text in uploads | Descriptions treated as quoted data; outputs limited to fixed labels; cells starting with =, +, - or @ are escaped in the download so Excel does not run them as formulas. |
| Free hosting sleeps or runs out of memory | 20,000-row limit; fallback host; 3-minute demo video as backup; open the app before interviews. |
| Calendar-hour SLAs only | Stated limit. Many banking and service-desk SLAs use business hours; adding a working-hours calendar is a possible v2. |
| Author cannot explain the code | One app file plus one logic file; phased build; she writes the README herself. |

## 11. Demo plan (3 minutes)

1. 20 s: the problem, with one line from her Indus Towers ticket-closure work.
2. 30 s: Sample A loaded, column mapping shown.
3. 40 s: delay view: breached list, median closure by category.
4. 30 s: location repeats: one ZIP-code hotspot.
5. 40 s: switch to Sample B: cause labels, example narratives, agreement score vs hand labels.
6. 20 s: weekly summary on Sample A (or the single sample); point out that every figure is computed by code and AI does exactly one job, with a measured accuracy.

## 12. Build phases

0. Confirm sample fields (§4), take extracts, write the cost estimate, write default label lists.
1. Upload, mapping, delay flags, delay view. Done when counts match a hand check in Excel on 20 rows.
2. Location repeats.
3. Cause tagging with session-only storage; pre-tag Sample B and save results; hand-label 100 rows and compare with the keyword baseline.
4. Facts table and template summary (rule-based focus sentence).
5. Deploy, README, demo video, add to CV.

## 13. Success criteria

- An interviewer sees all three views on sample data within 1 minute of opening the link, with no setup.
- The author answers "how does it decide late / repeat / what the summary says?" without notes.
- Cause labels agree with the author's hand labels on at least 80% of 100 Sample B rows, and beat the keyword baseline. (If not reached, the README reports the actual figure.)
  Amendment (Phase 3): this criterion applies to a real public dataset with free-text narratives. The synthetic sample was reworked on 2027-01-01 (about 120 core sentences, mixed openings, closings and side remarks): keyword rules score about 50% on it and blind reads by a fresh reviewer 94–98%, so it now leaves room for AI tagging to show a difference, but its score is still only a sanity check.
- A second, different public dataset loads with only column mapping changed, and each view it has data for works.

## 14. Open questions

- Q1. Does the author already have a GitHub account or repo for this?
- Q2. Is a banking complaints dataset the right Sample B, or does she prefer trade or remittance-style data (likely synthetic)?

## 15. Goldfish review findings

Method: Elephant-Goldfish Model (EGM). The spec was drafted with full context, then reviewed by fresh AI reviewers that saw only the document, using EGM's own reviewer prompts and standards: Zoom Out (simplicity), Comprehension (can a newcomer follow it) and Design Critic (risks), then a second Zoom Out on the revised draft.

Round 1 (v1): 2 blockers, about 10 major issues.
- Blocker: the planned sample (NYC 311) likely has no real free text, so the AI cause feature would only regroup an existing column. Fixed: a sample with written narratives, checked in Phase 0.
- Blocker: a public link with live AI tagging of up to 20,000 rows; a spending cap would turn cost into an outage. Fixed: stored sample results, button-only tagging, 500-per-session cap.
- Major: the "number check" on an AI-written summary was fragile. Fixed: summary is a code-filled template.
- Major: key terms undefined (breach rate, week boundaries, Met/Missed, repeat flag, as-of date, bad rows). Fixed with explicit rules.
- Major: no way to measure label accuracy; prompt and CSV-formula injection. Fixed: 100 hand-labelled rows vs a keyword baseline; injection guards.

Round 2 (v2): no blockers; 4 majors, all fixed in v3.
- Sample B could fail the required-column rule: closed_at is now optional.
- No single sample shows all three answers: Phase 0 looks for one dataset that does; otherwise the README says two are used.
- Editable sample labels would force live re-tagging: sample labels are locked.
- The one AI summary sentence added little: dropped. AI now does one job, cause tagging.

Open for the author: accept live upload tagging on the public link (kept on purpose), and the two questions in §14.
