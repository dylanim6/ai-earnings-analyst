"""Step 3: compute the public scorecard (all math done here, in code) and write docs/scorecard.json."""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone

from . import storage
from .config import DOCS_DIR

DIRECTIONAL = {"raise", "maintain", "lower"}


def _acc(hits: list[bool]) -> dict:
    n = len(hits)
    return {"n": n, "correct": sum(hits), "accuracy": round(100 * sum(hits) / n, 1) if n else None}


def compute(records: list[dict]) -> dict:
    graded = [r for r in records if r.get("result")]
    res = lambda r: r["result"]  # noqa: E731

    rev = [r for r in graded if res(r).get("revenue_correct") is not None]
    eps = [r for r in graded if res(r).get("eps_correct") is not None]
    gui = [r for r in graded if res(r).get("guidance_outcome") in DIRECTIONAL]

    summary = {
        "revenue": {
            "ai": _acc([res(r)["revenue_correct"] for r in rev]),
            "baseline_always_beat": _acc([res(r)["revenue_outcome"] == "beat" for r in rev]),
        },
        "eps": {
            "ai": _acc([res(r)["eps_correct"] for r in eps]),
            "baseline_always_beat": _acc([res(r)["eps_outcome"] == "beat" for r in eps]),
        },
        "guidance": {
            "ai": _acc([res(r)["guidance_correct"] for r in gui]),
            "baseline_always_maintain": _acc([res(r)["guidance_outcome"] == "maintain" for r in gui]),
        },
    }

    # High-confidence calls only
    hc = [r["result"]["revenue_correct"] for r in rev if r["prediction"]["revenue_confidence"] >= 0.75] + \
         [r["result"]["eps_correct"] for r in eps if r["prediction"]["eps_confidence"] >= 0.75]
    summary["high_confidence_calls"] = _acc(hc)

    # AI's own revenue number vs Wall Street consensus
    both = [r for r in graded if res(r).get("ai_revenue_error_pct") is not None
            and res(r).get("consensus_revenue_error_pct") is not None]
    summary["revenue_estimate"] = {
        "n": len(both),
        "ai_avg_error_pct": round(sum(res(r)["ai_revenue_error_pct"] for r in both) / len(both), 2) if both else None,
        "consensus_avg_error_pct": round(sum(res(r)["consensus_revenue_error_pct"] for r in both) / len(both), 2) if both else None,
        "ai_closer_count": sum(res(r)["ai_revenue_error_pct"] < res(r)["consensus_revenue_error_pct"] for r in both),
    }

    by_sector = defaultdict(list)
    for r in graded:
        for k in ("revenue_correct", "eps_correct"):
            if res(r).get(k) is not None:
                by_sector[r["sector"]].append(res(r)[k])
    summary["by_sector"] = {s: _acc(v) for s, v in sorted(by_sector.items())}

    rows = []
    for r in sorted(records, key=lambda r: r["report_date"], reverse=True):
        p, rr = r["prediction"], r.get("result") or {}
        rows.append({
            "id": r["id"], "ticker": r["ticker"], "company": r["company"], "sector": r["sector"],
            "report_date": r["report_date"], "made_at": r["made_at"], "fiscal_period": r.get("fiscal_period"),
            "revenue_call": p["revenue_call"], "revenue_confidence": p["revenue_confidence"],
            "eps_call": p["eps_call"], "eps_confidence": p["eps_confidence"],
            "guidance_call": p["guidance_call"], "rationale": p["rationale"], "key_signals": p["key_signals"],
            "revenue_outcome": rr.get("revenue_outcome"), "eps_outcome": rr.get("eps_outcome"),
            "guidance_outcome": rr.get("guidance_outcome"), "guidance_evidence": rr.get("guidance_evidence"),
            "revenue_correct": rr.get("revenue_correct"), "eps_correct": rr.get("eps_correct"),
            # only directional updates (raise/maintain/lower) are scored
            "guidance_correct": rr.get("guidance_correct") if rr.get("guidance_outcome") in DIRECTIONAL else None,
            "status": "graded" if rr.get("revenue_outcome") or rr.get("eps_outcome") else "pending",
        })

    return {
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "total_predictions": len(records),
        "graded": len(graded),
        "summary": summary,
        "predictions": rows,
    }


def write(log=print) -> dict:
    card = compute(storage.load_all())
    DOCS_DIR.mkdir(exist_ok=True)
    (DOCS_DIR / "scorecard.json").write_text(json.dumps(card, indent=2, default=str) + "\n")
    log(f"Scorecard: {card['total_predictions']} predictions, {card['graded']} graded.")
    return card
