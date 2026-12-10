"""Monthly budget, and the same budget run on every month since it starts (14 Nov 2026).

The plan lives in tracker.json "monthly_budget". Money in is read from the bank accounts; money out is
counted where it was spent (bank UPI/cash AND card purchases), the same way the weekly page counts it.
Left out of "out": card bill payments (the purchases are already counted), moving his own money,
card cash-outs (that is borrowing, shown under money in), and one-off loan payoffs (debt swapped).
Whatever is not in a fixed line falls into "Everything else" (food, shopping, UPI, fees...).
build_dashboard.py passes the result to the page as tracker["budget_sim"].
"""
from cashflow import BANKS, ONE_OFF_LOAN

SKIP_OUT = {"Card bill payments", "Self transfers", "Card cash-out (CRED / wallet)", "Refunded purchase"}
SKIP_IN = {"Income: own money moved"}


def _plan(line, month):
    if "parts" in line:
        return sum(p["amount"] for p in line["parts"] if month <= p.get("until", "9999-99") and month >= p.get("from", "0000-00"))
    return line.get("plan", 0)


def _match(line, r):
    if r["category"] not in line["categories"]:
        return False
    a = float(r["amount"])
    if "max_each" in line and a > line["max_each"]:
        return False
    if r["category"] == "Loan EMI / repayment" and a >= ONE_OFF_LOAN:
        return False
    return True


def simulate(tx, cfg):
    if not cfg:
        return None
    start = cfg.get("start", "2026-04") or "0000-00"   # "" = from the first month of data
    months = sorted({r["month"] for r in tx if r["month"] >= start})
    inc, fixed = cfg["income"], cfg["fixed"]
    out = []
    for m in months:
        rows = [r for r in tx if r["month"] == m]
        got_in = []
        for l in inc:
            a = sum(float(r["amount"]) for r in rows if r["kind"] == "credit" and r["source"] in BANKS and r["category"] in l["categories"])
            got_in.append({"plan": _plan(l, m), "actual": round(a)})
        spend = [r for r in rows if r["kind"] == "debit" and r["category"] not in SKIP_OUT
                 and not (r["category"] == "Loan EMI / repayment" and float(r["amount"]) >= ONE_OFF_LOAN)]
        used, got_fx = set(), []
        for l in fixed:
            hit = [r for r in spend if id(r) not in used and _match(l, r)]
            used.update(id(r) for r in hit)
            got_fx.append({"plan": _plan(l, m), "actual": round(sum(float(r["amount"]) for r in hit))})
        rest = [r for r in spend if id(r) not in used]
        by = {}
        for r in rest:
            by[r["category"]] = by.get(r["category"], 0) + float(r["amount"])
        earned_plan = sum(x["plan"] for x, l in zip(got_in, inc) if not l.get("borrowed"))
        earned = sum(x["actual"] for x, l in zip(got_in, inc) if not l.get("borrowed"))
        fixed_plan, fixed_act = sum(x["plan"] for x in got_fx), sum(x["actual"] for x in got_fx)
        else_act = round(sum(by.values()))
        out.append({
            "month": m, "income": got_in, "fixed": got_fx,
            "else_plan": earned_plan - fixed_plan, "else_actual": else_act,
            "else_top": [[k, round(v)] for k, v in sorted(by.items(), key=lambda kv: -kv[1])[:6]],
            "earned_plan": earned_plan, "earned": earned,
            "fixed_plan": fixed_plan, "fixed_actual": fixed_act,
            "left": earned - fixed_act - else_act,          # minus = paid for by loans, cash-outs or savings
        })
    return {"months": out, "income": [{k: l.get(k) for k in ("name", "note", "borrowed")} for l in inc],
            "fixed": [{k: l.get(k) for k in ("name", "note", "found")} for l in fixed],
            "save_target": cfg.get("save_target", 0), "note": cfg.get("note", "")}
