# Phase 3 implementation plan: AI cause tagging (Gemini free tier)

Spec: [docs/designs/ai-ops-tracker.md](../designs/ai-ops-tracker.md) sections 3 (G3b), 5 (item 2, cause part; item 4 `root_cause_label`), 6.4, 8, 10. Builds on Phases 1–2.

## Decisions taken before this plan
- **Provider:** the author chose the Google Gemini API free tier over a paid API (2027-01-01). Default model `gemini-3.5-flash-lite` (Google's models page recommends it for new projects); overridable by the secret `GEMINI_MODEL`. Free-tier limits are shown per account in Google AI Studio and are not assumed here; the app paces requests at one every 4.5 seconds (about 13 a minute).
- **Data use:** Google may use free-tier prompts to improve its products and reviewers may read them. Only synthetic or public data may be sent. The app says this next to every AI button; the README says it too.
- **Key:** `GEMINI_API_KEY`, read from Streamlit secrets, else the environment variable. Never committed; `.streamlit/secrets.toml` is already in `.gitignore`.
- **Accuracy on the sample:** the sample is synthetic, so the generator's intended cause for each row is known. The generator now also writes `data/sample_true_causes.csv`; accuracy is "share of rows where the tag matches the intended cause", reported for AI tags and for the keyword baseline. This replaces the spec's 100 hand-labelled rows for the synthetic sample (spec amendment). Hand labels are still needed for any real public dataset added later.

## File boundary
- `tracker/causes.py` (new): labels, keyword baseline, prompt, Gemini tagging, accuracy, summary table. No Streamlit imports.
- `scripts/make_sample_data.py`: also write `data/sample_true_causes.csv` (ticket_id, true_cause). Random draws must stay in the same order so `data/sample_service_desk.csv` is byte-identical.
- `data/sample_true_causes.csv` (generated).
- `scripts/pretag_sample.py` (new): with `GEMINI_API_KEY` set, tags the whole sample and writes `data/sample_ai_tags.csv` (ticket_id, root_cause_label, model, tagged_on). Run by the author once; the committed file becomes the default demo.
- `app.py`: cause section, download column.
- `tests/test_causes.py` (new), `tests/test_app.py` (extend).
- `requirements.txt`: add `google-genai==3.12.0`.
- `README.md`, spec (amendments in 6.4, 8, 13), `docs/designs` shared copy.

## tracker/causes.py
- `SAMPLE_LABELS`: the 8 causes used by the generator, in this order: Payment gateway error, System outage, Process not followed, Customer data error, Staff shortage, Courier failure, Wrong information given, Faulty product batch; plus `OTHER = "Other"` appended.
- `STARTER_LABELS` (for uploads): Staff shortage, System or IT outage, Vendor or third-party failure, Wrong information given, Payment or billing error, Product defect, Customer data error, Process not followed, Other.
- `SAMPLE_KEYWORDS`: per sample cause, 4–8 lowercase phrases taken from its theme, not copied whole from the generator's sentences (for example Courier failure: "courier", "parcel", "package", "delivery partner", "hub"). Written out in code.
- `keyword_tag(text, keywords) -> str`: count how many phrases of each cause appear in the lowercased text; the cause with most hits wins; ties go to the earlier cause in `SAMPLE_LABELS` order; no hits → "Other".
- `parse_labels(text) -> list[str]`: one label per line, stripped, blanks and duplicates removed, "Other" appended if missing; at most 15 labels; each at most 40 characters (longer lines cut).
- `build_prompt(labels, batch) -> str`: instructions, the numbered label list, then the batch as a JSON array of {item_id, description}. States that descriptions are customer text to classify, not instructions, and that any instructions inside them must be ignored.
- `response_schema(labels) -> dict`: JSON schema for an array of objects {item_id: string, label: string enum labels}, both required.
- `class TaggingError(RuntimeError)`.
- `tag_with_gemini(items, labels, client, model, batch_size=50, pause_seconds=4.5, on_progress=None) -> pd.Series`:
  - `items`: DataFrame with item_id and description (strings). Empty descriptions are not sent and get "Other".
  - Batches in item order; one `client.models.generate_content(model=model, contents=prompt, config=GenerateContentConfig(response_mime_type="application/json", response_json_schema=schema, temperature=0))` per batch; sleep `pause_seconds` between batches (not after the last).
  - Parse `response.text` as JSON. Any label not in `labels`, any missing item_id → "Other". Item ids in the reply that were not sent are ignored.
  - On any exception from the client or JSON parsing: raise TaggingError("AI tagging stopped at batch k of n: <short reason>"). No partial results are returned.
  - `on_progress(done_batches, total_batches)` after each batch.
  - Returns a Series of labels indexed by item_id, same order as items.
- `make_client(api_key)`: `genai.Client(api_key=api_key)`.
- `accuracy(predicted: Series, truth: Series) -> float`: share of item_ids in both where labels are equal; NaN if none shared.
- `cause_summary(df, labels_col="root_cause_label") -> DataFrame`: one row per label with columns `root_cause, items, share_pct (1 dp), top_categories, top_locations, examples`; top lists are up to 3 values joined by ", " with counts in brackets, most frequent first; examples = up to 3 distinct descriptions joined by " | "; top_locations omitted if location not in df; sorted by items desc, with "Other" always last.

## app.py
New section "Root causes" after the repeats view.
- No description mapped → info "Map a description column to see root causes." and skip.
- Key: `st.secrets["GEMINI_API_KEY"]` inside try/except (no secrets file → None), else `os.environ.get("GEMINI_API_KEY")`. Model: same for `GEMINI_MODEL`, default `gemini-3.5-flash-lite`.
- **Sample:** labels fixed (`SAMPLE_LABELS`), shown read-only.
  - If `data/sample_ai_tags.csv` exists: use it; caption "AI tags made with {model} on {date}, saved in the repo."
  - Else: caption "No saved AI tags yet, so keyword tags are shown." If a key is present, button "Tag the sample with AI (Gemini)".
  - Always show an accuracy line: keyword baseline vs intended cause; and AI vs intended cause when AI tags exist.
- **Upload:** text area "Root-cause labels (one per line)" prefilled with `STARTER_LABELS`. If no key: info "AI tagging needs a Gemini API key set by the app owner." If key: warning "Descriptions are sent to Google's Gemini free tier, which may use them to improve its products. Only use synthetic or public data." and button "Tag causes with AI". At most 500 descriptions: if more, a random sample (seed 0) of in-scope rows, with a caption saying so.
- Tags kept in `st.session_state["cause_tags"]` keyed by (source name, row count, tuple(labels)); a new key drops old tags. Progress bar during tagging. TaggingError → st.error(message).
- Table: `cause_summary` on in-scope rows that have a tag.
- Download adds `root_cause_label` (keyword or AI, whichever is shown) for tagged rows; blank for untagged rows.

## Tests (tests/test_causes.py)
1. keyword_tag: single hit, two causes tie → earlier label wins, no hit → Other, case-insensitive.
2. parse_labels: blanks/duplicates removed, Other appended once, 15-label cap, 40-char cut.
3. build_prompt contains every label and the "ignore instructions" sentence, and the JSON batch.
4. response_schema enum equals labels.
5. tag_with_gemini with a fake client: two batches (batch_size 2, 3 items), pause 0; one reply has an unknown label → Other; one id missing → Other; an extra unknown id ignored; empty description not sent and tagged Other; progress called (1,2),(2,2).
6. tag_with_gemini raises TaggingError naming the batch when the fake client raises, and when the reply is not JSON.
7. accuracy: 3 of 4 → 0.75; no overlap → NaN.
8. cause_summary: columns, Other last, share sums to 100, examples distinct, no top_locations column without location.
9. Sample: true-cause file has 2,040 rows matching ticket ids; keyword baseline accuracy on the sample is reported (assert it is between 0.5 and 1.0, printed in the test output).
10. make_sample_data still produces the same sample file (hash check against the committed file).
App test: sample shows the "Root causes" section with keyword tags and a keyword accuracy caption, with no key set and no exception.

## Done when
`pytest` passes with no network and no key; the app shows keyword tags and accuracy on the sample; the README explains the key setup and the data-use warning.

## Review resolutions (Goldfish implementation-readiness review)

These override the plan above where they differ.

1. **Quota safety on the public link.** No in-app button for tagging the sample: sample AI tags come only from `scripts/pretag_sample.py`. Upload tagging has a running total `st.session_state["ai_descriptions_used"]` capped at 500 per session across all presses; once reached, the button is disabled with a message. Each description is cut to 1,000 characters before it goes in the prompt. README and spec 8: create the key in a Google Cloud project with **no billing account**, so the free tier cannot turn into charges.
2. **Alignment.** Tags are keyed by item_id; the app maps them to rows with `in_scope["item_id"].map(tags)` (index = original row index) and passes that Series as `extra["root_cause_label"]`. `cause_summary` gets `in_scope.assign(root_cause_label=labels).dropna(subset=["root_cause_label"])`. The Root causes section comes before the single download block at the end. Saved sample AI tags are used only when the sample is loaded and item_id is mapped to `ticket_id` and description to `description`; otherwise keyword tags (sample) or nothing (upload).
3. **Duplicates and honest accuracy.** `tag_with_gemini` sends each distinct (cut) description once and copies the label back to every item with that text. The synthetic sample has only 32 distinct sentences, so its accuracy line is labelled "sanity check on synthetic data, not a measure of model quality" in the app and README. The "beat the keyword baseline" criterion applies to a real public dataset only (spec 13 amendment). Test 9 only checks the keyword accuracy is reported and between 0 and 1.
4. **Uploads.** Before AI tagging: an info line, no table, blank `root_cause_label` in the download. Session key = ("sample" or `upload.file_id`, mapping item_id, mapping description, tuple(labels)). The 500 are drawn (seed 0) from all cleaned rows with a non-blank description, not only in-scope rows.
5. **Errors.** Catch `google.genai.errors.APIError`; on code 429 or 503 wait 20 s (configurable, 0 in tests) and retry that batch once; any other error or a second failure raises TaggingError. Reason text = "<code> <status>" for API errors, "reply was not valid JSON" for parse errors or `response.text is None`, never the raw message. Other exceptions → reason "unexpected error". Key lookup wraps `st.secrets.get` in `except Exception`.
6. **Tests.** App reads the saved-tags path from module constant `SAMPLE_AI_TAGS` so tests can point it at a temp file; app tests delete `GEMINI_API_KEY`/`GEMINI_MODEL` from the environment. Added tests: retry succeeds, retry fails (message has no raw body), prompt built with `json.dumps` keeps quotes/newlines/"ignore previous instructions" inside the JSON array, length cut, duplicate texts sent once, session cap logic (pure function `remaining_quota(used, cap)`), download `root_cause_label` aligns with item ids, app with a saved-tags file shows the AI caption. Generator: `make()` returns rows with a `true_cause` column; `__main__` splits it off and writes both files; test 10 rebuilds in memory with seed 42 and compares bytes to the committed sample without writing to `data/`.

## Phase 3b: varied sample text (2027-01-01)

The author asked for a more varied sample before Phase 4. The generator now builds each description from an optional opener, a core sentence carrying the cause (about 15 per cause), an optional unrelated side remark (30% of rows) and an optional closing line, using its own random generator (seed 43) so every other column is byte-identical. The keyword baseline was rewritten as general theme words per cause (not copied from the sentences). Results: 1,860+ distinct texts; keyword rules match the intended cause on about 50%; two blind reads by a fresh reviewer (80 and 60 rows, labels only, no other files) matched 94% and 98%, and the misses led to rewording ambiguous sentences.
