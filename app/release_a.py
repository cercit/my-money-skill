"""Data for the 5 new screens on the TEST site (14 Nov 2026): Today, Month, Debt plan, Bills, Goals.

Everything here is worked out from transactions.csv + tracker.json, the same data the main app uses.
build_dashboard.py adds the result as tracker["ra"]; the page does the parts that change live
(bank balance typed on the phone, the debt what-if buttons).

  bills  : repeating payments found in the history (same payee, similar amount, about monthly),
           plus rent/household cash taken out of the ATM, plus the expected salary.
  cycle  : the pay cycle (salary day to the next salary day): plan vs actual, forecast, history.
  week   : this Mon-Sun day-to-day spending.
  debts  : every loan and card with something owed, rate as a number, for the payoff plan.
  goals  : emergency fund in months of fixed costs, and the no-coins challenge.
"""
import re
from datetime import date, timedelta
from statistics import median

from budget import SKIP_OUT, _match, _plan
from cashflow import BANKS, ONE_OFF_LOAN

BILL_CATS = {"Insurance": "insurance", "Mandates (other)": "auto-debit", "Investing": "SIP",
             "Bills & utilities": "bill", "Subscriptions & digital": "subscription", "Loan EMI / repayment": "loan"}
CASH_CATS = {"Rent": "Rent (cash)", "Cash (household)": "Household cash"}
INCOME_EARNED = {"Income: salary", "Income: other", "Income: bonus"}
COINS = __import__("money_profile").load_profile()["pause"]["label"]   # the spending the user pauses


def _d(s):
    return date.fromisoformat(s[:10])


def _add_month(d, day=None):
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    day = day or d.day
    for dd in (day, 30, 29, 28):
        try:
            return date(y, m, dd)
        except ValueError:
            continue


def payee(desc):
    """Same payee across months: 'UPI-AUTOPAY-ICICI PRUDENTIAL LIF-*****' -> 'ICICI PRUDENTIAL LIF'."""
    s = desc.replace("[alert]", "").strip()
    m = re.match(r"(?:UPI-)?(?:AUTOPAY-)?([^-]+?)\s*-", s)
    if s.startswith("ACH D-"):
        return "ACH " + s[6:].split("-")[0].strip()
    if s.startswith("EMI "):
        return " ".join(s.split()[:2])
    if s.startswith("UPI-") and m:
        name = m.group(1)
    else:
        name = " ".join(re.sub(r"[\d#*,./]+", " ", s).split()[:3])
    return re.sub(r"\s+", " ", re.sub(r"[\d*]+", "", name)).strip().upper()


ALIAS = {"JIO MOBILITY": "Jio postpaid", "NETFLIX": "Netflix", "HATHWAY": "Hathway broadband", "TANGEDCO": "Electricity (Tangedco)",
         "YOUTUBE": "YouTube", "APPLE SERVICES": "Apple iCloud",
         "APPLE MEDIA": "Apple subscriptions", "ICCL MUTUAL FUNDS": "Groww SIP"}


def _nice(key):
    for k, v in ALIAS.items():
        if key.startswith(k):
            return v
    return key.replace("ACH ", "").title()


def find_bills(tx, tracker, today):
    """Repeating payments: >=2 months, amounts within 25% of the median, last one in the past 45 days."""
    groups = {}
    for r in tx:
        if r["kind"] != "debit" or r["category"] not in BILL_CATS:
            continue
        a = float(r["amount"])
        if r["category"] == "Loan EMI / repayment" and a >= ONE_OFF_LOAN:
            continue
        if re.search(r"PRECL|INTEREST|PRECLO", r["description"]):
            continue
        groups.setdefault((payee(r["description"]), r["source"]), []).append(r)
    loans = {str(l.get("ref", "")): l for l in tracker.get("loans", [])}
    out = []
    for (key, src), rows in groups.items():
        rows.sort(key=lambda r: r["date"])
        last = rows[-1]
        months = {r["month"] for r in rows}
        amts = [float(r["amount"]) for r in rows[-4:]]
        med = median(amts)
        fin = re.search(r"(\d+)\s*/\s*(\d+)", last["description"])
        if fin and fin.group(1) == fin.group(2):
            continue                                          # last instalment already paid (e.g. 9/9)
        loan = next((l for ref, l in loans.items() if ref and ref[-6:] in key), None) if key.startswith("EMI") else None
        if loan is None and key.startswith("EMI"):
            loan = next((l for l in tracker.get("loans", []) if isinstance(l.get("emi_day"), int)), None)
        regular = len(months) >= 2 and all(abs(a - med) <= 0.25 * med for a in amts)
        if not (regular or loan):
            continue
        if (today - _d(last["date"])).days > 45:
            continue
        if any(c.upper() in key for c in tracker.get("cancelled_mandates", [])):
            continue                                          # the user cancelled it
        amount = float(loan["emi"]) if loan else round(med, 2)
        day = loan["emi_day"] if loan and isinstance(loan.get("emi_day"), int) else _d(last["date"]).day
        nxt = _add_month(_d(last["date"]), day)
        while nxt < today:
            nxt = _add_month(nxt, day)
        nm = loan["name"] if loan else _nice(key) + ("" if src in BANKS or _nice(key).startswith('AMEX') else f" ({src.split('-')[0].replace('CC', '')} card)")
        if any(b["name"] == nm for b in out):
            continue                                          # same loan seen under two descriptions
        out.append({"name": nm, "amount": amount, "next": nxt.isoformat(),
                    "kind": BILL_CATS[last["category"]], "source": src, "category": last["category"],
                    "seen": len(rows), "found": True,
                    "unknown": last["category"] == "Mandates (other)"})
    # rent and household cash: one ATM trip a month, on about the same day
    for cat, name in CASH_CATS.items():
        rows = sorted([r for r in tx if r["kind"] == "debit" and r["category"] == cat], key=lambda r: r["date"])
        if not rows:
            continue
        per_month = {}
        for r in rows:
            per_month[r["month"]] = per_month.get(r["month"], 0) + float(r["amount"])
        recent = [per_month[m] for m in sorted(per_month)[-3:]]
        day = round(median(_d(r["date"]).day for r in rows[-6:]))
        nxt = _add_month(_d(rows[-1]["date"]), day)
        while nxt < today:
            nxt = _add_month(nxt, day)
        out.append({"name": name, "amount": round(median(recent)), "next": nxt.isoformat(), "kind": "cash",
                    "source": "HDFC-Savings", "category": cat, "seen": len(per_month), "found": True, "unknown": False})
    out.sort(key=lambda b: b["next"])
    return out


def salary(tx, today):
    rows = sorted([r for r in tx if r["category"] == "Income: salary" and r["kind"] == "credit"], key=lambda r: r["date"])
    if not rows:
        return None
    last = _d(rows[-1]["date"])
    month_end = all(_add_month(_d(r["date"]), 1).replace(day=1) - timedelta(days=1) - _d(r["date"]) <= timedelta(days=1)
                    for r in rows[-3:])
    first_next = lambda d: (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    def next_after(d):
        if month_end:                                         # paid on the last day of the month
            return first_next(first_next(d)) - timedelta(days=1)
        return _add_month(d, d.day)
    nxt = next_after(last)
    while nxt <= today:
        nxt = next_after(nxt)
    return {"dates": [r["date"] for r in rows], "last": last.isoformat(), "next": nxt.isoformat(),
            "expected": round(median(float(r["amount"]) for r in rows[-3:])), "month_end": month_end}


def _spend_rows(tx, a, b):
    return [r for r in tx if a <= r["date"] < b and r["kind"] == "debit" and r["category"] not in SKIP_OUT
            and not (r["category"] == "Loan EMI / repayment" and float(r["amount"]) >= ONE_OFF_LOAN)]


def _cycle(tx, cfg, a, b):
    """One pay cycle [a, b): earned, borrowed, fixed (plan lines), day-to-day by category."""
    fixed = cfg["fixed"]
    month = a[:7] if a[8:] < "25" else (_add_month(_d(a), 1).isoformat()[:7])   # salary on 31 Oct pays for November
    spend = _spend_rows(tx, a, b)
    used, fx_act = set(), 0.0
    for l in fixed:
        hit = [r for r in spend if id(r) not in used and _match(l, r)]
        used.update(id(r) for r in hit)
        fx_act += sum(float(r["amount"]) for r in hit)
    by = {}
    for r in spend:
        if id(r) not in used:
            by[r["category"]] = by.get(r["category"], 0) + float(r["amount"])
    inc = [r for r in tx if a <= r["date"] < b and r["kind"] == "credit" and r["source"] in BANKS]
    earned = sum(float(r["amount"]) for r in inc if r["category"] in INCOME_EARNED)
    borrowed = sum(float(r["amount"]) for r in inc if r["category"] in ("Income: borrowing", "Income: card cash-out"))
    return {"from": a, "to": b, "month": month, "earned": round(earned), "borrowed": round(borrowed),
            "fixed_plan": sum(_plan(l, month) for l in fixed), "fixed": round(fx_act),
            "flex": {k: round(v) for k, v in sorted(by.items(), key=lambda kv: -kv[1])},
            "flex_total": round(sum(by.values()))}


def cycles(tx, cfg, sal, today):
    if not sal or not cfg:
        return None
    starts = sal["dates"]
    out = []
    for i, a in enumerate(starts):
        b = starts[i + 1] if i + 1 < len(starts) else (today + timedelta(days=1)).isoformat()
        c = _cycle(tx, cfg, a, b)
        c["left"] = c["earned"] - c["fixed"] - c["flex_total"]
        out.append(c)
    cur = out[-1]
    cur["to"], cur["ends"] = (today + timedelta(days=1)).isoformat(), sal["next"]
    days_total = (_d(sal["next"]) - _d(cur["from"])).days
    days_gone = max(1, (today - _d(cur["from"])).days + 1)
    prev = out[-4:-1]
    usual = {}
    for p in prev:
        for k, v in p["flex"].items():
            usual.setdefault(k, []).append(v)
    usual = {k: round(median(v + [0] * (len(prev) - len(v)))) for k, v in usual.items()}
    lines = []
    for k in sorted(set(usual) | set(cur["flex"]), key=lambda k: -max(usual.get(k, 0), cur["flex"].get(k, 0))):
        now = cur["flex"].get(k, 0)
        proj = round(now + usual.get(k, 0) * max(0, days_total - days_gone) / days_total)   # so far + the usual pace for the days left
        lines.append({"name": k, "now": now, "proj": proj, "usual": usual.get(k, 0)})
    flex_proj = sum(l["proj"] for l in lines)
    forecast = cur["earned"] - max(cur["fixed_plan"], cur["fixed"]) - flex_proj
    biggest = max(lines, key=lambda l: l["proj"] - l["usual"], default=None)
    return {"current": cur, "days_total": days_total, "days_gone": days_gone, "lines": lines[:8],
            "forecast": forecast, "last_left": prev[-1]["left"] if prev else None,
            "biggest": biggest if biggest and biggest["proj"] - biggest["usual"] > 500 else None,
            "history": [{k: c[k] for k in ("from", "earned", "borrowed", "fixed", "flex_total", "left")} for c in out[-6:]]}


def week(tx, today):
    mon = today - timedelta(days=today.weekday())
    days = [(mon + timedelta(days=i)).isoformat() for i in range(7)]
    fixed_cats = {"Rent", "Cash (household)", "Loan EMI / repayment", "Insurance", "Investing", "Mandates (other)"}
    rows = [r for r in _spend_rows(tx, days[0], (mon + timedelta(days=7)).isoformat()) if r["category"] not in fixed_cats]
    return {"from": days[0], "days": [round(sum(float(r["amount"]) for r in rows if r["date"] == d)) for d in days]}


def _rate(s):
    nums = re.findall(r"(\d+(?:\.\d+)?)\s*%", str(s or ""))
    return float(nums[-1]) if nums else 0.0


def debts(tracker):
    out = []
    for l in tracker.get("loans", []):
        if (l.get("owed") or 0) > 0:
            out.append({"name": l["name"], "owed": float(l["owed"]), "rate": _rate(l.get("rate")), "emi": float(l.get("emi") or 0),
                        "kind": "loan", "from_salary": l.get("emi_day") == "salary", "ends": l.get("ends")})
    for c in tracker.get("cards", []):
        if (c.get("owed") or 0) > 0 and not any(c["name"].split()[0] in d["name"] for d in out):
            out.append({"name": c["name"], "owed": float(c["owed"]), "rate": _rate(c.get("interest")), "emi": float(c["owed"]),
                        "kind": "card", "from_salary": False, "ends": None})
    return out


def goals(tx, tracker, cfg, today):
    ef = tracker.get("emergency_fund", {})
    month = today.isoformat()[:7]
    fixed = sum(_plan(l, month) for l in (cfg or {}).get("fixed", [])) or 1
    coins = sorted(r["date"] for r in tx if r["category"] == COINS and r["kind"] == "debit")
    last = _d(coins[-1]) if coins else None
    since = (today - last).days if last else None
    past = [float(r["amount"]) for r in tx if r["category"] == COINS and r["kind"] == "debit"
            and (today - _d(r["date"])).days <= 90]
    per_day = sum(past) / 90 if past else 0
    return {"ef_saved": ef.get("saved", 0), "ef_target": ef.get("target", 0), "fixed_month": fixed,
            "ef_months": round(ef.get("saved", 0) / fixed, 1), "ef_goal_months": 3,
            "coins_last": last.isoformat() if last else None, "coins_days": since,
            "coins_saved": round(per_day * min(since or 0, 14)), "coins_per_day": round(per_day)}


def build(tx, tracker, today=None):
    today = today or date.today()
    cfg = tracker.get("monthly_budget")
    sal = salary(tx, today)
    return {"today": today.isoformat(), "salary": sal, "bills": find_bills(tx, tracker, today),
            "cycle": cycles(tx, cfg, sal, today), "week": week(tx, today), "debts": debts(tracker),
            "goals": goals(tx, tracker, cfg, today), "weekly_allowance": tracker.get("weekly_spend_allowance", 1600)}


if __name__ == "__main__":
    import csv, json, sys
    from pathlib import Path
    sys.stdout.reconfigure(encoding="utf-8")
    here = Path(__file__).resolve().parent
    tx = list(csv.DictReader(open(here.parent / "output" / "transactions.csv", encoding="utf-8-sig")))
    tr = json.loads((here / "tracker.json").read_text(encoding="utf-8"))
    print(json.dumps(build(tx, tr), indent=1, ensure_ascii=False)[:6000])
