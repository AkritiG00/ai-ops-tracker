# Demo script (about 3 minutes)

For a screen recording or a live interview demo. Open the live app a few minutes before, in case it needs waking up.

## 1. The problem (20 seconds)
Say: "In my operations role I tracked trouble-ticket closures by hand every week: what's late, what keeps repeating, and what to tell my manager. This tool does that for any operations log: tickets, orders or complaints."

## 2. Load data (20 seconds)
- Show the sample is selected. Point to the line that says it is synthetic: a made-up service desk with 2,040 items.
- Scroll past the column mapping: "It guesses which column is which, and you can correct it, so it works on any CSV."

## 3. What is late (40 seconds)
- Point to the five tiles: "Open items are on track, at risk or breached; closed ones met or missed the target."
- Open **SLA by category** and set Delivery delay to 72 hours. Watch **Missed** drop from 540 to 468 (with the default 48-hour target and as-of date): "Targets differ by category, and everything recalculates."
- Point to the overdue table: "Most overdue first, so the team knows where to start."

## 4. What keeps coming back (30 seconds)
- Point to the repeats table: "It only flags a location when a category is running at least twice its usual level. Here it's delivery delays at Harbour, about 2.6 times normal."

## 5. Root causes (40 seconds)
- Point to the root-cause table: "Complaints are written in free text, so the same cause shows up in different words. This groups them into causes, with example complaints for each, so a person can check them."
- If the caption says keyword tags are shown, say: "Right now these are simple keyword tags, and they're only about half right. That gap is exactly why the AI step exists: on uploaded files, Gemini tags each complaint from a fixed list of labels."
- Only claim AI results you have seen in the app.

## 6. Weekly summary (30 seconds)
- Read the summary's first two sentences aloud.
- "Every number here is computed from the data. I deliberately didn't let AI write it, because a manager needs figures they can check. The cause lines are only as good as the tags behind them."
- Show the two download buttons.

## Likely questions, with honest answers
- **Is this real data?** No. It's synthetic, generated from known causes so the tagging can be checked. The next step is a public dataset with real complaint text.
- **How accurate is the AI?** On the synthetic sample it can only be a sanity check; keyword rules get about half right. Give the real figure only after tagging has run.
- **What does it cost?** Nothing. Free hosting and Gemini's free tier, with a cap of 500 AI-tagged descriptions per browser session.
- **How did you build it?** Python, Streamlit and pandas, with an AI coding assistant. Each design and build plan was reviewed by fresh AI reviewers before coding; their findings changed the design.
- **What do "at risk" and "usual count" mean?** At risk: an open item past 75% of its target time. Usual count: the median number of items for that category across all locations in the window.
