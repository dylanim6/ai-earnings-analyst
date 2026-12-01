"""Prompts. The AI only reads and judges — every number it sees was computed in code."""

PREDICT = """You are a sell-side equity research analyst. {company} ({ticker}, {sector}) reports
fiscal {fiscal} results on {report_date} ({report_hour}). Make a prediction BEFORE the release.

DEFINITIONS
- "beat" = reported figure strictly ABOVE Wall Street consensus. In-line or below = "not_beat".
- Guidance labels (compare the company's NEW outlook in the coming release with its PRIOR outlook for the same period):
  "raise"    = raises previously issued guidance (headline metric: revenue first, else EPS/margin)
  "maintain" = reaffirms / leaves previously issued guidance essentially unchanged
  "lower"    = cuts previously issued guidance
  "new_only" = only issues guidance for a new period, with no earlier guidance for that period to compare to
  "none"     = gives no quantitative guidance

WALL STREET CONSENSUS (snapshot at prediction time)
- Revenue: {cons_rev}
- EPS: {cons_eps}

REPORTED QUARTERLY REVENUE (from SEC XBRL; growth computed in code)
{rev_table}

PAST EPS RESULTS VS CONSENSUS
{surprise_table}

PRIOR EARNINGS PRESS RELEASE ({prior_release_date}) — contains the company's last outlook
<<<
{prior_release}
>>>

LATEST {periodic_form} MD&A ({periodic_date})
<<<
{mdna}
>>>

TASK
Weigh: trend and momentum in revenue, the company's own prior outlook vs consensus, its beat history,
and anything in management's commentary (demand, pricing, costs, backlog, one-offs, FX).
Do not do arithmetic you cannot verify; rely on the computed figures above.

Return ONLY this JSON:
{{
  "revenue_call": "beat" | "not_beat",
  "revenue_confidence": number 0.5-0.99,
  "eps_call": "beat" | "not_beat",
  "eps_confidence": number 0.5-0.99,
  "guidance_call": "raise" | "maintain" | "lower" | "new_only" | "none",
  "guidance_confidence": number 0.2-0.99,
  "revenue_estimate_usd": number (your own point estimate of reported revenue, in US dollars),
  "key_signals": [3 to 5 short strings, the evidence that drove the call],
  "rationale": "under 120 words, plain English, written like an analyst note"
}}"""


GRADE_GUIDANCE = """You are auditing a company's earnings release. Classify how its forward guidance changed.
Company: {company} ({ticker}).

Labels (judge the headline metric: revenue first, else EPS, else margin):
  "raise"    = raises previously issued guidance for a period
  "maintain" = reaffirms / leaves previously issued guidance essentially unchanged
  "lower"    = cuts previously issued guidance
  "new_only" = only issues guidance for a new period, with no earlier guidance for that period to compare to
  "none"     = gives no quantitative guidance
If figures are only in the earnings call and not the release, and the release says nothing, answer "none".

PRIOR RELEASE ({prior_date})
<<<
{prior}
>>>

NEW RELEASE ({new_date})
<<<
{new}
>>>

Return ONLY this JSON:
{{"guidance_outcome": "raise"|"maintain"|"lower"|"new_only"|"none",
  "evidence": "one or two sentences quoting the specific old vs new guidance figures"}}"""
