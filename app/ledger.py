"""Daily balance ledger for HDFC savings (6 Dec 2026).

Every real balance we learn (HDFC email alerts that state the balance, balances the user types in the chat,
the HDFC .xls statement) is a checkpoint. Between two checkpoints the money that came in and went out
should explain the change. If it doesn't, the difference is a "gap": money that moved with no record.
The app lists each gap in Needs you and asks the user where it went; his chat answer becomes a row with ref
LEDGER-<from>-<to> (added by the 6 AM run through inbox/alerts.json), which closes the gap.

A balance on day D is taken as the end-of-day balance (after every row dated D).
build_dashboard.py passes the result as tracker["ledger"].
"""
import csv
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
_P = __import__("money_profile").load_profile()
ACC = _P["main_bank"] or next((a["id"] for a in _P["accounts"] if a.get("kind") == "bank"), "HDFC-Savings")
PROFILE_START = _P["start_balance"]      # {date, balance} the user gave at setup
TOL = 10.0          # rupees: smaller differences are rounding / timing noise
DAYS = 45           # how far back the day-by-day view goes
GAP_PENALTY = 500.0  # each extra gap costs this much: one real gap is not smeared over many periods (6 Dec 2026)


def checkpoints():
    pts = {}
    f = HERE / "balance_alerts.csv"
    if f.exists():
        with open(f, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                if r.get("account") == ACC:
                    pts[r["date"][:10]] = float(r["balance"])          # later rows for the same day win
    if ACC.startswith("HDFC"):                       # the HDFC statement's closing balance only checks an HDFC account
        try:
            from balances import hdfc_closing
            st = hdfc_closing()
            if st and st[0] not in pts:
                pts[st[0]] = st[1]
        except Exception:
            pass
    return sorted(pts.items())


def build(tx, today=None):
    today = today or date.today()
    rows = sorted((r for r in tx if r["source"] == ACC), key=lambda r: r["date"])
    sgn = lambda r: float(r["amount"]) * (1 if r["kind"] == "credit" else -1)
    pts = checkpoints()
    # The balance may have been read partway through a checkpoint day, so some of that day's rows belong after it.
    # Choose, for every checkpoint, which of its day's rows came before the balance so the total of all gaps is
    # smallest (exact search over carry sets; a day with more than 10 rows counts all of them).
    steps = []
    for (d0, b0), (d1, b1) in zip(pts, pts[1:]):
        steps.append((d0, b0, d1, b1, [r for r in rows if d0 < r["date"][:10] < d1], [r for r in rows if r["date"][:10] == d1]))
    beam = [(0.0, [], [])]                     # (total |gap|, carry rows, chosen subsets)
    for d0, b0, d1, b1, mid, day in steps:
        subs = [[r for i, r in enumerate(day) if m >> i & 1] for m in range(1 << len(day))] if len(day) <= 10 else [day]
        nxt = []
        for cost, carry, picks in beam:
            base = b0 + sum(sgn(r) for r in carry + mid)
            for sub in subs:
                g = b1 - (base + sum(sgn(r) for r in sub))
                g = 0.0 if abs(g) <= TOL else g
                nxt.append((cost + abs(g) + (GAP_PENALTY if g else 0) + 0.001 * (len(day) - len(sub)), [r for r in day if r not in sub], picks + [sub]))
        best = {}                              # the next step depends only on which rows carry over: keep the best per carry set
        for c in nxt:
            k = tuple(sorted(id(r) for r in c[1]))
            if k not in best or c[0] < best[k][0]:
                best[k] = c
        beam = sorted(best.values(), key=lambda x: x[0])
    picks = beam[0][2] if steps else []
    periods, carry = [], []
    for (d0, b0, d1, b1, mid, day), used in zip(steps, picks):
        counted = carry + mid + used
        carry = [r for r in day if r not in used]
        inn = sum(float(r["amount"]) for r in counted if r["kind"] == "credit")
        out = sum(float(r["amount"]) for r in counted if r["kind"] == "debit")
        gap = round(b1 - (b0 + inn - out), 2)
        periods.append({"from": d0, "to": d1, "open": b0, "close": b1, "in": round(inn, 2), "out": round(out, 2),
                        "expected": round(b0 + inn - out, 2), "gap": gap if abs(gap) > TOL else 0.0,
                        "ref": f"LEDGER-{d0}-{d1}", "n": len(counted)})
    gap_on = {p["to"]: p["gap"] for p in periods}
    # day by day for the last DAYS days: running balance from the nearest earlier checkpoint
    start = (today - timedelta(days=DAYS)).isoformat()
    days = []
    if pts:
        cp = dict(pts)
        base_d, bal = next(((d, b) for d, b in reversed(pts) if d <= start), pts[0])
        days.append({"date": base_d, "in": 0, "out": 0, "bal": bal, "check": bal, "gap": 0, "items": []})
        d = date.fromisoformat(base_d) + timedelta(days=1)
        while d <= today:
            ds = d.isoformat()
            todays = [r for r in rows if r["date"][:10] == ds]
            inn = sum(float(r["amount"]) for r in todays if r["kind"] == "credit")
            out = sum(float(r["amount"]) for r in todays if r["kind"] == "debit")
            bal += inn - out
            day = {"date": ds, "in": round(inn, 2), "out": round(out, 2), "bal": round(bal, 2), "check": None, "gap": 0,
                   "items": [[r["kind"], r["description"][:36], round(float(r["amount"]), 2), r["category"]] for r in todays]}
            if ds in cp:                       # a real balance: note any gap, then restart from it
                day["check"], day["gap"] = cp[ds], gap_on.get(ds, 0)
                bal += day["gap"]                  # the unexplained part, so the running balance stays true
                day["bal"] = round(bal, 2)
            if todays or day["check"] is not None:
                days.append(day)
            d += timedelta(days=1)
        days = [x for x in days if x["date"] >= start]
    last = pts[-1] if pts else None
    pb = passbook(rows, pts, steps, picks, periods)
    return {"passbook": pb, "checkpoints": [{"date": d, "balance": b} for d, b in pts], "periods": periods, "days": days,
            "open_gaps": [p for p in periods if p["gap"] and p["to"] >= start],
            "last_check": {"date": last[0], "balance": last[1]} if last else None,
            "days_since_check": (today - date.fromisoformat(last[0])).days if last else None}


def reason(r):
    """Why the money moved, in passbook words: Income / Expense / Repayment / Saving + the category."""
    c = r.get("category") or "Other"
    if r["kind"] == "credit":
        return "Income: " + (c[len("Income: "):] if c.startswith("Income: ") else c)
    if c.startswith("Income: "):                       # a payment out tagged as income: show it plainly as an expense
        return "Expense: Other (tag looks wrong)"
    if c in ("Card bill payments", "Loan EMI / repayment"):
        return "Repayment: " + c
    if c == "Investing":
        return "Saving: " + c
    return "Expense: " + c


def start_point(pts):
    """The one balance the passbook starts from: passbook_start.json if set, else the start balance from setup, else the HDFC statement close,
    else the first checkpoint (7 Dec 2026)."""
    import json
    f = HERE / "passbook_start.json"
    if f.exists():
        s = json.loads(f.read_text(encoding="utf-8"))
        return s["date"][:10], float(s["balance"])
    if PROFILE_START:
        return str(PROFILE_START["date"])[:10], float(PROFILE_START["balance"])
    if ACC.startswith("HDFC"):
        try:
            from balances import hdfc_closing
            st = hdfc_closing()
            if st:
                return st[0], float(st[1])
        except Exception:
            pass
    return pts[0] if pts else None


def passbook(rows, pts, steps, picks, periods):
    """One line per alert from the start balance, like a bank passbook: each adds or takes away with its reason.
    Where the bank told us a real balance, a 'Bank said' line checks it; a 'Not on record' line keeps it true."""
    sp = start_point(pts)
    if not sp:
        return None
    d0, bal = sp
    used = {s[2]: {id(r) for r in u} for s, u in zip(steps, picks)}       # checkpoint day -> rows before its balance
    cp, gap = dict(pts), {p["to"]: p["gap"] for p in periods}
    lines = [{"date": d0, "type": "start", "what": "Start balance", "amount": 0, "bal": round(bal, 2)}]

    def add(r):
        nonlocal bal
        a = float(r["amount"]); bal += a if r["kind"] == "credit" else -a
        lines.append({"date": r["date"][:10], "type": r["kind"], "reason": reason(r), "what": r["description"][:40],
                      "amount": round(a, 2), "bal": round(bal, 2)})
    for day in sorted({r["date"][:10] for r in rows if r["date"][:10] > d0} | {d for d in cp if d > d0}):
        todays = [r for r in rows if r["date"][:10] == day]
        if day in cp:
            before = used.get(day, {id(r) for r in todays})
            for r in todays:
                if id(r) in before:
                    add(r)
            g = gap.get(day, 0)
            if g:
                bal += g
                lines.append({"date": day, "type": "gap", "reason": "Not on record", "what": "Money that moved with no alert",
                              "amount": round(abs(g), 2), "sign": 1 if g > 0 else -1, "bal": round(bal, 2)})
            lines.append({"date": day, "type": "check", "what": "Bank said", "amount": cp[day], "bal": round(bal, 2),
                          "ok": abs(bal - cp[day]) <= TOL})
            bal = cp[day]
            for r in todays:
                if id(r) not in before:
                    add(r)
        else:
            for r in todays:
                add(r)
    inn = sum(x["amount"] for x in lines if x["type"] == "credit")
    out = sum(x["amount"] for x in lines if x["type"] == "debit")
    return {"start": {"date": d0, "balance": sp[1]}, "lines": lines, "in": round(inn, 2), "out": round(out, 2),
            "now": round(bal, 2)}


if __name__ == "__main__":
    import sys, json
    sys.stdout.reconfigure(encoding="utf-8")
    tx = list(csv.DictReader(open(HERE.parent / "output" / "transactions.csv", encoding="utf-8-sig")))
    L = build(tx)
    for p in L["periods"]:
        print(p["from"], "->", p["to"], "open", p["open"], "in", p["in"], "out", p["out"], "expected", p["expected"], "actual", p["close"], "GAP", p["gap"])
    print("open gaps:", len(L["open_gaps"]), "| last check", L["last_check"], L["days_since_check"], "days ago | days listed", len(L["days"]))
