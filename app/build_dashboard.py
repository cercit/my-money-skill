"""Build ..\\dashboard.html from output\\transactions.csv + tracker.json.

Run:  python build_dashboard.py   (or double-click refresh-dashboard.bat)
Everything stays on this computer. The page loads Chart.js from a CDN.
"""
import csv, json
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TX_CSV = ROOT / "output" / "transactions.csv"
TRACKER = HERE / "tracker.json"
TEMPLATE = HERE / "template.html"
OUT = ROOT / "dashboard.html"
import sys as _sys
if "--site=test" in _sys.argv:   # TEST site (14 Nov): same data, its own template
    TEMPLATE = HERE / "dashboard_template.test.html"
    OUT = ROOT / "dashboard-test.html"


def load_tx():
    rows = []
    with open(TX_CSV, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            rows.append({
                "date": r["date"][:10], "description": r["description"],
                "amount": round(float(r["amount"]), 2), "source": r["source"],
                "kind": r["kind"], "category": r["category"], "month": r["month"],
            })
    return rows


# Which features switch off which modules. A tracker with no "features" (an old one) keeps everything.
FEATURE_MODULES = {"investments": {"investments"}, "cards": {"card_statements"},
                   "budget": {"budget_sim", "budget2"}, "gaps": {"gaps"}}


def modules_off(tracker):
    feats = tracker.get("features") or {}
    off = set()
    for name, mods in FEATURE_MODULES.items():
        if (feats.get(name) or {}).get("on", True) is False:
            off |= mods
    return off


def js(obj):
    # Safe to drop inside <script>: no closing tags can break out.
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def build():
    tx = load_tx()
    if TRACKER.exists():                    # an existing tracker.json wins; otherwise the profile from setup builds one
        tracker = json.loads(TRACKER.read_text(encoding="utf-8"))
    else:
        from money_profile import load_profile, tracker_from_profile
        tracker = tracker_from_profile(load_profile())
    html = TEMPLATE.read_text(encoding="utf-8")
    off = modules_off(tracker)              # features the user said no to in setup: their modules are not run
    try:                                    # Investments page: activity read from the mails (+ holdings once a CDSL statement is read)
        if "investments" not in off:
            from investments import collect
            tracker["investments"] = collect()
    except Exception as e:                  # never let this stop the dashboard
        print(f"investments skipped: {e}")
    # 11 Nov 2026: total investments count toward the emergency fund. tracker.json "saved" stays the cash part.
    ef = tracker.setdefault("emergency_fund", {"target": 0, "saved": 0})
    hold = (tracker.get("investments") or {}).get("holdings") or {}
    ef["cash_saved"] = ef.get("saved", 0) or 0
    ef["investments"] = round(hold.get("total") or 0)
    ef["investments_as_of"] = hold.get("as_of")
    ef["saved"] = ef["cash_saved"] + ef["investments"]
    try:                                    # card statements: amount due + due date on each card (card_statements.py)
        if "card_statements" not in off:
            from card_statements import apply as stmt_apply
            stmt_apply(tracker, tx)
    except Exception as e:
        print(f"card statements skipped: {e}")
    try:                                    # ledger: HDFC balance checkpoints vs recorded rows, gaps to ask the user about (ledger.py)
        from ledger import build as ledger_build
        tracker["ledger"] = ledger_build(tx)
        if "gaps" in off:                   # passbook stays; no "money moved with no record" questions
            tracker["ledger"]["open_gaps"] = []
    except Exception as e:
        print(f"ledger skipped: {e}")
    try:                                    # Budget page: the plan in tracker.json run on every month (budget.py)
        if "budget_sim" not in off:
            from budget import simulate
            tracker["budget_sim"] = simulate(tx, tracker.get("monthly_budget"))
    except Exception as e:
        print(f"budget skipped: {e}")
    try:                                    # TEST site screens (Today / Month / Debt plan / Bills / Goals): release_a.py
        from release_a import build as ra_build
        tracker["ra"] = ra_build(tx, tracker)
    except Exception as e:
        print(f"new screens skipped: {e}")
    try:                                    # TEST site budget v2 (docs/budget-design-2026-11-14.md)
        if "budget2" not in off:
            from budget2 import build as b2_build
            tracker["budget2"] = b2_build(tx, tracker)
    except Exception as e:
        print(f"budget v2 skipped: {e}")
    try:                                    # notes from the app: what the 6 AM run did with each, and the cash log
        ps = HERE / "pocket_set.json"            # cash in wallet told through the chat
        tracker["pocket_set"] = json.loads(ps.read_text(encoding="utf-8")) if ps.exists() else None
        nr = HERE / "note_retags.json"           # payments tagged through the chat count as tagged in Needs you
        tracker["note_tagged"] = list((json.loads(nr.read_text(encoding="utf-8")).get("tx") or {}).keys()) if nr.exists() else []
        ns = HERE / "notes_state.json"
        tracker["notes_state"] = json.loads(ns.read_text(encoding="utf-8")) if ns.exists() else {}
        cl = HERE / "cash_log.csv"
        tracker["cash_log"] = []
        if cl.exists():
            with open(cl, encoding="utf-8-sig", newline="") as f:
                tracker["cash_log"] = list(csv.DictReader(f))
    except Exception as e:
        print(f"notes skipped: {e}")
    try:                                    # bank balance for the top of the app (balances.py)
        from balances import compute as balances
        tracker["balances"] = balances(tx)
    except Exception as e:
        print(f"balances skipped: {e}")
    from cashflow import cashflow_rows, COLUMNS, weekly_rows, WEEK_SKIP, WEEK_IN, FIXED, BANKS, ONE_OFF_LOAN
    cf = cashflow_rows(tx)
    wk = weekly_rows(tx, tracker.get("weekly_spend_allowance", 0))
    wkcfg = {"skip": WEEK_SKIP, "inc": WEEK_IN, "fixed": FIXED, "banks": BANKS, "oneoff": ONE_OFF_LOAN}
    html = (html.replace("/*__CF__*/[]", js(cf)).replace("/*__CFCOLS__*/[]", js(COLUMNS))
                .replace("/*__WK__*/[]", js(wk)).replace("/*__WKCFG__*/{}", js(wkcfg))
                .replace("/*__TX__*/[]", js(tx))
                .replace("/*__TRACKER__*/{}", js(tracker))
                .replace("/*__BUILT__*/", datetime.now().strftime("%d %b %Y %H:%M")))
    OUT.write_text(html, encoding="utf-8")
    print(f"Wrote {OUT} ({len(tx)} transactions)")


if __name__ == "__main__":
    build()
