"""Step 2: after a company reports, grade the AI against what actually happened."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from . import storage
from .config import Settings
from .finnhub import Finnhub
from .llm import Gemini
from .prompts import GRADE_GUIDANCE
from .sec import SEC

GIVE_UP_DAYS = 10  # stop waiting for a guidance verdict after this many days
DIRECTIONAL = {"raise", "maintain", "lower"}


def outcome(actual, estimate):
    if actual is None or estimate is None:
        return None
    return "beat" if float(actual) > float(estimate) else "not_beat"


def pct_err(est, actual):
    if est is None or not actual:
        return None
    return round(100 * abs(float(est) - float(actual)) / abs(float(actual)), 2)


def grade_numbers(rec: dict, row: dict) -> dict:
    p, cons = rec["prediction"], rec["consensus_at_prediction"]
    rev_est = row.get("revenueEstimate") if row.get("revenueEstimate") is not None else cons.get("revenue")
    eps_est = row.get("epsEstimate") if row.get("epsEstimate") is not None else cons.get("eps")
    rev_out = outcome(row.get("revenueActual"), rev_est)
    eps_out = outcome(row.get("epsActual"), eps_est)
    return {
        "revenue_actual": row.get("revenueActual"),
        "revenue_consensus": rev_est,
        "eps_actual": row.get("epsActual"),
        "eps_consensus": eps_est,
        "revenue_outcome": rev_out,
        "eps_outcome": eps_out,
        "revenue_correct": None if rev_out is None else p["revenue_call"] == rev_out,
        "eps_correct": None if eps_out is None else p["eps_call"] == eps_out,
        "ai_revenue_error_pct": pct_err(p.get("revenue_estimate_usd"), row.get("revenueActual")),
        "consensus_revenue_error_pct": pct_err(rev_est, row.get("revenueActual")),
    }


def grade_guidance(rec: dict, settings: Settings, sec: SEC, llm: Gemini) -> dict | None:
    cik = sec.cik(rec["ticker"])
    report = date.fromisoformat(rec["report_date"])
    new = sec.earnings_releases(cik, after=report - timedelta(days=1))
    if not new:
        return None
    filing = new[-1]  # earliest release on/after the report date
    new_text, new_url = sec.earnings_release_text(cik, filing, settings.max_doc_chars)
    prior_text = sec.doc_text(rec["inputs"]["prior_release_url"])[: settings.max_doc_chars]
    g = llm.json(GRADE_GUIDANCE.format(
        company=rec["company"], ticker=rec["ticker"], prior_date=rec["inputs"]["prior_release_date"],
        prior=prior_text, new_date=filing["filingDate"].isoformat(), new=new_text,
    ), temperature=0.0)
    label = str(g.get("guidance_outcome", "none")).strip().lower().replace(" ", "_").replace("-", "_")
    if label not in DIRECTIONAL | {"new_only", "none"}:
        label = "none"
    return {
        "guidance_outcome": label,
        "guidance_evidence": str(g.get("evidence", ""))[:600],
        "guidance_correct": rec["prediction"]["guidance_call"] == label,
        "new_release_url": new_url,
    }


def run(settings: Settings, today: date | None = None, log=print) -> list[str]:
    today = today or datetime.now(timezone.utc).date()
    pending = [r for r in storage.load_all()
               if date.fromisoformat(r["report_date"]) <= today
               and (r.get("result") is None or r["result"].get("guidance_outcome") is None)]
    if not pending:
        log("Nothing to grade today.")
        return []
    sec, fh = SEC(settings.sec_user_agent), Finnhub(settings.finnhub_api_key)
    llm = None
    graded = []
    for rec in pending:
        try:
            result = rec.get("result") or {}
            if result.get("revenue_actual") is None and result.get("eps_actual") is None:
                d = date.fromisoformat(rec["report_date"])
                rows = fh.calendar(d - timedelta(days=2), d + timedelta(days=2), symbol=rec["ticker"])
                row = next((r for r in rows if r.get("revenueActual") is not None or r.get("epsActual") is not None), None)
                if row is None:
                    log(f"WAITING {rec['id']}: actual results not published yet")
                    continue
                result.update(grade_numbers(rec, row))
            if result.get("guidance_outcome") is None:
                llm = llm or Gemini(settings.gemini_api_key, settings.model)
                g = grade_guidance(rec, settings, sec, llm)
                if g:
                    result.update(g)
                elif (today - date.fromisoformat(rec["report_date"])).days > GIVE_UP_DAYS:
                    result.update({"guidance_outcome": "unavailable", "guidance_correct": None,
                                   "guidance_evidence": "No earnings release found on EDGAR."})
            result["graded_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            rec["result"] = result
            storage.save(rec)
            graded.append(rec["id"])
            log(f"GRADED {rec['id']}: revenue {result.get('revenue_outcome')}, EPS {result.get('eps_outcome')}, "
                f"guidance {result.get('guidance_outcome')}")
        except Exception as e:
            log(f"GRADE FAILED {rec['id']}: {e}")
    return graded
