# AI Analyst vs. Wall Street

An AI equity analyst that predicts earnings **before** companies report, publishes every call in advance, and grades itself against what actually happened. The public scorecard records both wins and losses.

**Live scorecard:** `https://dylanim6.github.io/ai-earnings-analyst/`

## What it predicts

For every company on the watchlist, in the week before it reports:

| Call | Graded against |
|---|---|
| Revenue: beat / not beat consensus | Reported revenue vs Wall Street consensus |
| EPS: beat / not beat consensus | Reported EPS vs consensus |
| Guidance: raise / maintain / lower / new period only / none | The company's new press release vs its prior one |
| Its own revenue estimate ($) | Error compared with consensus error |

## How it works

```
Daily, automatically (GitHub Actions)
 ├─ 1. Grade: companies that just reported → pull actuals, compare old vs new guidance
 ├─ 2. Predict: companies reporting in the next 7 days →
 │      SEC EDGAR: last earnings release (8-K Ex. 99.1), latest 10-Q/10-K MD&A, 8 quarters of revenue (XBRL)
 │      Finnhub: consensus estimates, EPS surprise history
 │      Gemini: reads it all, makes the call with confidence + rationale
 ├─ 3. Scorecard: accuracy vs naive baselines, by sector, calibration
 └─ 4. Commit to this repo → the commit history is the public timestamp
```

**Design rules**
- **The AI never does arithmetic.** Growth rates, surprise history and every scorecard statistic are computed in Python. The model only reads and judges.
- **Honest baselines.** Most companies beat consensus, so the AI is compared with "always predict beat," not with a coin flip.
- **No hindsight.** Predictions are made only for future report dates and are never edited after they're committed.
- **Blind grading.** The guidance grader compares the two press releases without seeing the prediction.

## Stack
Python · SEC EDGAR API · Finnhub (free tier) · Google Gemini (free tier) · GitHub Actions · GitHub Pages. Running cost: $0.

## Run it yourself
```bash
pip install -r requirements.txt
export GEMINI_API_KEY=... FINNHUB_API_KEY=... SEC_USER_AGENT="Your Name you@email.com"
python -m analyst check        # verify keys
python -m analyst try COST     # practice prediction, not saved
python -m analyst run          # grade + predict + rebuild scorecard
```
The watchlist and settings are in `config.yaml`.

*Research project. Not investment advice.*
