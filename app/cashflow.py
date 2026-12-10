"""Monthly cash-flow register: what came in, what went out, surplus or gap, and how the gap was filled.

Bank accounts only (HDFC savings + slice savings). Card spending shows up here as the card bill paid.
Used by run.py (Excel sheet "Cash flow") and build_dashboard.py (dashboard tab), so both always agree.
"""

FIXED = ["Loan EMI / repayment", "Insurance", "Mandates (other)", "Rent", "Cash (household)",
         "Bills & utilities", "Subscriptions & digital"]
CARD_BILLS = ["Card bill payments"]
COINS = [__import__("money_profile").load_profile()["pause"]["label"]]   # the spending the user pauses
SAVED = ["Investing"]
SKIP = ["Self transfers", "Refunded purchase"]            # moving money between his own accounts: neither in nor out
def _banks():
    """The user's bank accounts from profile.json; the old two names if the profile lists none."""
    ids = [a["id"] for a in __import__("money_profile").load_profile()["accounts"] if a.get("kind", "bank") == "bank"]
    return ids or ["HDFC-Savings", "slice-Savings"]


BANKS = _banks()
ONE_OFF_LOAN = 50000                 # a single loan payment this big is a payoff, not an EMI

COLUMNS = [
    ("month", "Month"),
    ("salary", "Salary"),
    ("other_in", "Other income"),
    ("earned", "Total earned"),
    ("fixed", "Fixed (EMI, rent, bills, insurance, subs)"),
    ("card_bills", "Card bills paid"),
    ("everyday", "Everyday (UPI, food, travel, shopping)"),
    ("coins", __import__("money_profile").load_profile()["pause"]["label"]),
    ("spent", "Total spent"),
    ("surplus", "Surplus / gap"),
    ("rate", "Saved % of earnings"),
    ("borrowed", "Gap filled by: loans"),
    ("cashout", "Gap filled by: card cash-outs"),
    ("own", "Own money moved in (FD, MF, own a/c)"),
    ("debt_paid", "One-off loan payoffs (debt swapped)"),
    ("invested", "Put into investments"),
    ("running", "Running surplus since Apr"),
]


def cashflow_rows(rows):
    """rows: iterable of dicts with month, source, kind, category, amount. Returns one dict per month."""
    by = {}
    for r in rows:
        if r["source"] not in BANKS:
            continue
        m = by.setdefault(r["month"], {k: 0.0 for k, _ in COLUMNS if k != "month"})
        a, c = float(r["amount"]), r["category"]
        if r["kind"] == "credit":
            if c == "Income: salary": m["salary"] += a
            elif c == "Income: borrowing": m["borrowed"] += a
            elif c == "Income: card cash-out": m["cashout"] += a
            elif c == "Income: own money moved": m["own"] += a
            elif c == "Refund": continue           # cancels a payment already left out
            else: m["other_in"] += a
        else:
            if c in SKIP: continue
            if c in SAVED: m["invested"] += a
            # a loan cleared in one go (e.g. 4.66L Groww Credit paid with the new PL in May) is debt being
            # swapped, not monthly spending; regular EMIs stay in Fixed
            elif c == "Loan EMI / repayment" and a >= ONE_OFF_LOAN: m["debt_paid"] += a
            elif c in FIXED: m["fixed"] += a
            elif c in CARD_BILLS: m["card_bills"] += a
            elif c in COINS: m["coins"] += a
            else: m["everyday"] += a
    out, run = [], 0.0
    for month in sorted(by):
        m = by[month]
        m["earned"] = m["salary"] + m["other_in"]
        m["spent"] = m["fixed"] + m["card_bills"] + m["everyday"] + m["coins"]
        m["surplus"] = m["earned"] - m["spent"]
        m["rate"] = (m["surplus"] / m["earned"] * 100) if m["earned"] else 0.0
        run += m["surplus"]
        m["running"] = run
        out.append({"month": month, **{k: round(v, 2) for k, v in m.items()}})
    return out


# ---------------- weekly (Monday to Sunday) ----------------
# Counts real spending wherever it happened: bank UPI/cash AND card purchases.
# Card bill payments are left out (the card purchases are already counted), as are
# moving your own money, investing, card cash-outs and one-off loan payoffs.
WEEK_SKIP = ["Self transfers", "Refunded purchase", "Investing", "Card bill payments", "Card cash-out (CRED / wallet)"]
WEEK_IN = ["Income: salary", "Income: other", "Income: bonus"]

WEEK_COLUMNS = [
    ("week", "Week (Mon)"),
    ("label", "Dates"),
    ("money_in", "Money in (salary + other)"),
    ("fixed", "Fixed paid (EMI, rent, bills, insurance, subs)"),
    ("daily", "Day-to-day spend (food, travel, shopping, UPI)"),
    ("allowance", "Day-to-day allowance"),
    ("left", "Left / over allowance"),
    ("total", "Total spent"),
    ("top", "Biggest category"),
]


def _d(x):
    from datetime import date, datetime
    if isinstance(x, datetime): return x.date()
    if isinstance(x, date): return x
    return datetime.strptime(str(x)[:10], "%Y-%m-%d").date()


def week_bucket(r):
    """'fixed', 'daily', 'in' or None (not counted) for one transaction."""
    c, a = r["category"], float(r["amount"])
    if r["kind"] == "credit":
        return "in" if (r["source"] in BANKS and c in WEEK_IN) else None
    if c in WEEK_SKIP or (c == "Loan EMI / repayment" and a >= ONE_OFF_LOAN):
        return None
    return "fixed" if c in FIXED else "daily"


def weekly_rows(rows, allowance):
    from datetime import timedelta
    by, cats = {}, {}
    for r in rows:
        b = week_bucket(r)
        if not b or r.get("date") in (None, "") or str(r["date"]) == "NaT":
            continue
        d = _d(r["date"]); mon = d - timedelta(days=d.weekday())
        w = by.setdefault(mon, {"money_in": 0.0, "fixed": 0.0, "daily": 0.0})
        a = float(r["amount"])
        w[{"in": "money_in"}.get(b, b)] += a
        if b == "daily":
            cats.setdefault(mon, {}); cats[mon][r["category"]] = cats[mon].get(r["category"], 0) + a
    out = []
    for mon in sorted(by):
        w, sun = by[mon], mon + timedelta(days=6)
        top = max(cats.get(mon, {"-": 0}).items(), key=lambda kv: kv[1])[0]
        out.append({"week": mon.isoformat(),
                    "label": f"{mon.day} {mon:%b} - {sun.day} {sun:%b %y}",
                    "money_in": round(w["money_in"], 2), "fixed": round(w["fixed"], 2), "daily": round(w["daily"], 2),
                    "allowance": allowance, "left": round(allowance - w["daily"], 2),
                    "total": round(w["fixed"] + w["daily"], 2), "top": top})
    return out
