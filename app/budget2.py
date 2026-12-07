"""Monthly budget v2 for the TEST site (agreed 14 Nov 2026; docs/budget-design-2026-11-14.md).

Budget month = calendar month. Its income window runs from the last day of the month before (salary lands then)
to the day before the last day of the month. Spending counts on the day it happens (card purchases included);
card bill payments, own transfers, card cash-outs and one-off loan payoffs are left out.
Each spend goes to the first plan line whose categories match; anything else is "Unplanned".
tracker.json "budget_v2" holds the lines and per-month amounts; the app adds the user's edits (ticks 'bud:YYYY-MM').
build_dashboard.py passes the result as tracker["budget2"].
"""
from datetime import date, timedelta

from budget import SKIP_OUT
from cashflow import BANKS, ONE_OFF_LOAN

from datetime import date as _date
_P = __import__("money_profile").load_profile()
DEFAULT = {
    "salary": _P["salary"].get("amount") or 0, "first_month": _date.today().strftime("%Y-%m"), "unplanned": 2000,
    "plan_from_day": _P["salary"].get("day") or 1, "grace_days": 2,
    "lines": ([{"id": "emi", "group": "Fixed", "name": "Loan EMIs", "categories": ["Loan EMI / repayment"],
                "plan": sum(float(l.get("emi") or 0) for l in _P["loans"] if l.get("emi_day") != "salary")}]
              + [{"id": f"f{i}", "group": "Fixed", "name": f["name"], "plan": float(f.get("amount") or 0),
                  "categories": f.get("categories") or ["Other"]} for i, f in enumerate(_P["fixed"])]
              + [{"id": "food", "group": "Day-to-day", "name": "Food & groceries", "plan": 0, "categories": ["Food delivery & groceries"]},
                 {"id": "eat", "group": "Day-to-day", "name": "Eating out", "plan": 0, "categories": ["Eating out & snacks"]},
                 {"id": "rides", "group": "Day-to-day", "name": "Travel", "plan": 0, "categories": ["Travel / commute"]},
                 {"id": "shop", "group": "Day-to-day", "name": "Shopping", "plan": 0, "categories": ["Shopping"]},
                 {"id": "pause", "group": "Day-to-day", "name": _P["pause"]["label"], "plan": 0, "categories": [_P["pause"]["label"]]}]),
    "months": {},
}
OTHER_IN = {"Income: other", "Income: bonus"}
BORROWED_IN = {"Income: borrowing", "Income: card cash-out"}


def _month_end(m):
    y, mo = int(m[:4]), int(m[5:])
    nxt = date(y + (mo == 12), 1 if mo == 12 else mo + 1, 1)
    return nxt - timedelta(days=1)


def _shift(m, n):
    y, mo = int(m[:4]), int(m[5:]) + n
    while mo > 12: y, mo = y + 1, mo - 12
    while mo < 1: y, mo = y - 1, mo + 12
    return f"{y}-{mo:02d}"


def status(m, cfg, today):
    """trial (before the first real month) | not-open | planning | grace | locked"""
    if m < cfg["first_month"]:
        return "trial"
    prev_end = _month_end(_shift(m, -1))
    start_plan = prev_end.replace(day=cfg["plan_from_day"])
    first = prev_end + timedelta(days=1)
    if today < start_plan:
        return "not-open"
    if today <= prev_end:
        return "planning"
    if today < first + timedelta(days=cfg["grace_days"]):
        return "grace"
    return "locked"


def month(tx, cfg, m, today):
    lines = cfg["lines"]
    plan_over = (cfg.get("months") or {}).get(m, {})
    end = _month_end(m)
    a_in, b_in = _month_end(_shift(m, -1)).isoformat(), end.isoformat()          # income window [prev last day, last day)
    a_sp, b_sp = f"{m}-01", (end + timedelta(days=1)).isoformat()               # spending: the calendar month
    inc = [r for r in tx if a_in <= r["date"] < b_in and r["kind"] == "credit" and r["source"] in BANKS]
    sal = [r for r in inc if r["category"] == "Income: salary"]
    other = [r for r in inc if r["category"] in OTHER_IN and float(r["amount"]) >= 1]
    borrowed = [r for r in inc if r["category"] in BORROWED_IN]
    spend = [r for r in tx if a_sp <= r["date"] < b_sp and r["kind"] == "debit" and r["category"] not in SKIP_OUT
             and not (r["category"] == "Loan EMI / repayment" and float(r["amount"]) >= ONE_OFF_LOAN)]
    actual = {l["id"]: 0.0 for l in lines}
    items = {l["id"]: [] for l in lines}
    unplanned, unp_items = 0.0, []
    for r in spend:
        a = float(r["amount"])
        hit = next((l for l in lines if r["category"] in l["categories"] and a <= l.get("max_each", 1e12)), None)
        row = [r["date"], r["description"][:40], round(a), r["source"]]
        if hit:
            actual[hit["id"]] += a; items[hit["id"]].append(row)
        else:
            unplanned += a; unp_items.append(row + [r["category"]])
    short = lambda rs: [[r["date"], r["description"][:40], round(float(r["amount"])), r["category"]] for r in rs]
    return {
        "month": m, "status": status(m, cfg, today), "started": today >= date.fromisoformat(a_sp),
        "plan": {l["id"]: (plan_over.get("lines") or {}).get(l["id"], l["plan"]) for l in lines},
        "unplanned_plan": plan_over.get("unplanned", cfg["unplanned"]),
        "leftover": plan_over.get("leftover"), "leftover_est": plan_over.get("leftover_est"),
        "actual": {k: round(v) for k, v in actual.items()}, "unplanned": round(unplanned),
        "unplanned_items": sorted(unp_items, key=lambda x: -x[2])[:12],
        "salary": round(sum(float(r["amount"]) for r in sal)), "salary_rows": short(sal),
        "other": round(sum(float(r["amount"]) for r in other)), "other_rows": short(other),
        "borrowed": round(sum(float(r["amount"]) for r in borrowed)), "borrowed_rows": short(borrowed),
        "note": plan_over.get("note", ""),
    }


def build(tx, tracker, today=None):
    today = today or date.today()
    cfg = dict(DEFAULT, **(tracker.get("budget_v2") or {}))
    cur = today.isoformat()[:7]
    months = [_shift(cur, -1), cur, _shift(cur, 1)]
    return {"salary": cfg["salary"], "first_month": cfg["first_month"], "plan_from_day": cfg["plan_from_day"],
            "grace_days": cfg["grace_days"], "today": today.isoformat(),
            "lines": [{k: l.get(k) for k in ("id", "group", "name", "note")} for l in cfg["lines"]],
            "months": {m: month(tx, cfg, m, today) for m in months}}


if __name__ == "__main__":
    import csv, json, sys
    from pathlib import Path
    sys.stdout.reconfigure(encoding="utf-8")
    here = Path(__file__).resolve().parent
    tx = list(csv.DictReader(open(here.parent / "output" / "transactions.csv", encoding="utf-8-sig")))
    tr = json.loads((here / "tracker.json").read_text(encoding="utf-8"))
    out = build(tx, tr)
    for m, v in out["months"].items():
        print(m, v["status"], "plan", sum(v["plan"].values()) + v["unplanned_plan"], "actual", sum(v["actual"].values()) + v["unplanned"],
              "salary", v["salary"], "other", v["other"], "borrowed", v["borrowed"], "unplanned", v["unplanned"])
    # status checks across the calendar
    cfg = DEFAULT
    for d in ("2026-11-14", "2026-11-24", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03"):
        print(d, status("2026-12", cfg, date.fromisoformat(d)))
