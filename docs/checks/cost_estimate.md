# AI tagging cost estimate (Phase 0), 2027-01-01

> Not used: the author chose the free Gemini tier instead (see docs/plans/phase3.md). Kept for reference.

Job: tag every description in the sample file (2,040 rows) with one root-cause label, in batches of 50.

## Token estimate
- Item text (id + description): about 121,000 characters ≈ 35,000 input tokens (3.5 characters per token, an estimate).
- Fixed prompt per batch (instructions, label list, output schema): about 600 tokens × 41 batches ≈ 25,000 tokens.
- Total input ≈ 59,000 tokens. Output (one id + label per item) ≈ 31,000 tokens.
- Every request stays far below 100,000 tokens, so the lower price tier applies.

## Price (Claude Haiku 5.5, Anthropic price list read 2027-01-01)
- $0.10 per million input tokens, $0.50 per million output tokens (prompts up to 100,000 tokens).
- One full tagging run ≈ $0.006 + $0.016 ≈ **$0.02**. Batch API halves that, at the cost of waiting for results.
- For comparison, Claude Sonnet 5.6 ($2 / $10) ≈ $0.43 per run.

## Rupees
- At 1 USD ≈ ₹94.85 (Wise mid-market, read 2027-01-01): Haiku ≈ **₹2 per run**; Sonnet ≈ ₹41 per run.

## Free tier
- The Claude API has no free tier and new accounts get no free credits. Minimum credit purchase is $5 (≈ ₹474), which covers about 200 full runs on Haiku.
- Claude Max, Ultra or Team plans include monthly API credits.

## Limits of this estimate
- Token counts are estimated from characters, not counted with the API's token counter; real counts could differ by ±30%.
- Uploads are capped at 500 descriptions per session, so one upload run costs less than one sample run.
