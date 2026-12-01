"""Step 1: before a company reports, gather the evidence and lock in the AI's call."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from . import storage
from .config import Settings
from .finnhub import Finnhub
from .llm import Gemini
from .prompts import PREDICT
from .sec import SEC

HOURS = {"bmo": "before market open", "amc": "after market close", "dmh": "during market hours"}
GUIDANCE = {"raise", "maintain", "lower", "new_only", "none"}


def fmt_usd(x) -> str:
    if x is None:
        return "not available"
    x = float(x)
    return f"${x / 1e9:,.2f}B" if abs(x) >= 1e9 else f"${x / 1e6:,.1f}M"


def rev_table(rows: list[dict]) -> str:
    if not rows:
        return "not available"
    return "\n".join(
        f"- quarter ending {r['period_end']}: {fmt_usd(r['revenue'])}"
        + (f" ({r['yoy_growth_pct']:+.1f}% YoY)" if "yoy_growth_pct" in r else "")
        for r in rows
    )


def surprise_table(rows: list[dict]) -> str:
    rows = [r for r in rows if r.get("eps_actual") is not None and r.get("eps_estimate") is not None]
    if not rows:
        return "not available"
    out = []
    for r in rows:
        verdict = "beat" if r["eps_actual"] > r["eps_estimate"] else "not_beat"
        out.append(f"- {r['period']}: actual {r['eps_actual']} vs consensus {r['eps_estimate']} -> {verdict}")
    return "\n".join(out)


def clean_prediction(p: dict) -> dict:
    def call(v):
        v = str(v).strip().lower().replace(" ", "_").replace("-", "_")
        return "beat" if v == "beat" else "not_beat"

    def conf(v, lo, hi):
        try:
            return round(min(hi, max(lo, float(v))), 2)
        except (TypeError, ValueError):
            return lo

    g = str(p.get("guidance_call", "none")).strip().lower().replace(" ", "_").replace("-", "_")
    est = p.get("revenue_estimate_usd")
    try:
        est = float(est) if est is not None else None
    except (TypeError, ValueError):
        est = None
    return {
        "revenue_call": call(p.get("revenue_call")),
        "revenue_confidence": conf(p.get("revenue_confidence"), 0.5, 0.99),
        "eps_call": call(p.get("eps_call")),
        "eps_confidence": conf(p.get("eps_confidence"), 0.5, 0.99),
        "guidance_call": g if g in GUIDANCE else "none",
        "guidance_confidence": conf(p.get("guidance_confidence"), 0.2, 0.99),
        "revenue_estimate_usd": est,
        "key_signals": [str(s) for s in (p.get("key_signals") or [])][:5],
        "rationale": str(p.get("rationale", ""))[:1200],
    }


def build_record(event: dict, settings: Settings, sec: SEC, fh: Finnhub, llm: Gemini) -> dict:
    ticker = event["symbol"].upper()
    report_date = date.fromisoformat(event["date"])
    cik = sec.cik(ticker)
    company = sec.company_name(ticker)

    releases = sec.earnings_releases(cik, before=report_date - timedelta(days=1))
    if not releases:
        raise RuntimeError("no prior earnings release found on EDGAR")
    prior = releases[0]
    prior_text, prior_url = sec.earnings_release_text(cik, prior, settings.max_doc_chars)

    periodic = sec.latest_periodic(cik, before=report_date)
    mdna, periodic_url = ("not available", None)
    if periodic:
        mdna, periodic_url = sec.mdna_text(cik, periodic, settings.max_doc_chars)

    revenue = sec.quarterly_revenue(cik)
    try:
        surprises = fh.surprise_history(ticker)
    except Exception:
        surprises = []

    fiscal = f"Q{event.get('quarter')} {event.get('year')}" if event.get("quarter") else "quarterly"
    prompt = PREDICT.format(
        company=company, ticker=ticker, sector=settings.sector(ticker), fiscal=fiscal,
        report_date=report_date.isoformat(), report_hour=HOURS.get(event.get("hour") or "", "time not confirmed"),
        cons_rev=fmt_usd(event.get("revenueEstimate")),
        cons_eps=event.get("epsEstimate") if event.get("epsEstimate") is not None else "not available",
        rev_table=rev_table(revenue), surprise_table=surprise_table(surprises),
        prior_release_date=prior["filingDate"].isoformat(), prior_release=prior_text,
        periodic_form=periodic["form"] if periodic else "10-Q",
        periodic_date=periodic["filingDate"].isoformat() if periodic else "n/a", mdna=mdna,
    )
    prediction = clean_prediction(llm.json(prompt))

    return {
        "id": storage.event_id(ticker, report_date.isoformat()),
        "ticker": ticker,
        "company": company,
        "sector": settings.sector(ticker),
        "report_date": report_date.isoformat(),
        "report_hour": event.get("hour") or "",
        "fiscal_period": fiscal,
        "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": settings.model,
        "consensus_at_prediction": {"revenue": event.get("revenueEstimate"), "eps": event.get("epsEstimate")},
        "inputs": {
            "prior_release_date": prior["filingDate"].isoformat(),
            "prior_release_url": prior_url,
            "periodic_form": periodic["form"] if periodic else None,
            "periodic_url": periodic_url,
            "revenue_history": revenue,
            "eps_surprise_history": surprises,
        },
        "prediction": prediction,
        "result": None,
    }


def upcoming_events(settings: Settings, fh: Finnhub, today: date) -> list[dict]:
    start, end = today + timedelta(days=1), today + timedelta(days=settings.predict_window_days)
    watch = set(settings.tickers)
    rows = [r for r in fh.calendar(start, end) if (r.get("symbol") or "").upper() in watch]
    seen, out = set(), []
    for r in sorted(rows, key=lambda r: r["date"]):
        key = (r["symbol"].upper(), r["date"])
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


def run(settings: Settings, today: date | None = None, log=print) -> list[str]:
    today = today or datetime.now(timezone.utc).date()
    sec, fh = SEC(settings.sec_user_agent), Finnhub(settings.finnhub_api_key)
    llm = Gemini(settings.gemini_api_key, settings.model)
    made = []
    for ev in upcoming_events(settings, fh, today):
        eid = storage.event_id(ev["symbol"], ev["date"])
        if storage.exists(eid):
            continue
        if date.fromisoformat(ev["date"]) <= today:  # never predict on/after the release day
            continue
        try:
            rec = build_record(ev, settings, sec, fh, llm)
            storage.save(rec)
            made.append(eid)
            p = rec["prediction"]
            log(f"PREDICTED {eid}: revenue {p['revenue_call']}, EPS {p['eps_call']}, guidance {p['guidance_call']}")
        except Exception as e:  # one bad company should never stop the run
            log(f"SKIPPED {eid}: {e}")
    if not made:
        log("No new predictions today.")
    return made
