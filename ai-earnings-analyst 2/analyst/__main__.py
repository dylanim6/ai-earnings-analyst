"""Command line:
    python -m analyst run          # daily job: grade finished events, predict upcoming ones, rebuild scorecard
    python -m analyst predict      # only make new predictions
    python -m analyst grade        # only grade
    python -m analyst scorecard    # only rebuild docs/scorecard.json
    python -m analyst check        # verify API keys work
    python -m analyst try TICKER   # one practice prediction for TICKER (printed, NOT saved)
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta, timezone

from . import grade, predict, scorecard
from .config import load_settings


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "run"
    s = load_settings()
    if cmd == "run":
        grade.run(s)
        predict.run(s)
        scorecard.write()
    elif cmd == "predict":
        predict.run(s)
    elif cmd == "grade":
        grade.run(s)
    elif cmd == "scorecard":
        scorecard.write()
    elif cmd == "check":
        return check(s)
    elif cmd == "try" and len(argv) > 1:
        return practice(s, argv[1].upper())
    else:
        print(__doc__)
        return 1
    return 0


def check(s) -> int:
    from .finnhub import Finnhub
    from .llm import Gemini
    from .sec import SEC
    ok = True
    try:
        print("SEC EDGAR:", SEC(s.sec_user_agent).company_name("AAPL"), "- OK")
    except Exception as e:
        ok = False; print("SEC EDGAR: FAILED", e)
    try:
        today = datetime.now(timezone.utc).date()
        n = len(Finnhub(s.finnhub_api_key).calendar(today, today + timedelta(days=7)))
        print(f"Finnhub: {n} companies reporting in the next 7 days - OK")
    except Exception as e:
        ok = False; print("Finnhub: FAILED", e)
    try:
        print("Gemini:", Gemini(s.gemini_api_key, s.model).json('Return {"status": "ok"}'), "- OK")
    except Exception as e:
        ok = False; print("Gemini: FAILED", e)
    return 0 if ok else 1


def practice(s, ticker: str) -> int:
    """Predict the company's NEXT report using today's information. Not saved (no grading/timestamp)."""
    from .finnhub import Finnhub
    from .llm import Gemini
    from .sec import SEC
    fh = Finnhub(s.finnhub_api_key)
    today = datetime.now(timezone.utc).date()
    rows = fh.calendar(today + timedelta(days=1), today + timedelta(days=120), symbol=ticker)
    ev = rows[0] if rows else {"symbol": ticker, "date": (today + timedelta(days=30)).isoformat()}
    rec = predict.build_record(ev, s, SEC(s.sec_user_agent), fh, Gemini(s.gemini_api_key, s.model))
    print(json.dumps({k: rec[k] for k in ("id", "company", "consensus_at_prediction", "prediction")}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
