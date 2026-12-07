"""Money at the bank, for the top of the app (14 Nov 2026).

HDFC savings starts from the newest known balance ("anchor"):
  - the last "Closing Balance" row in the HDFC .xls statement, or
  - a balance stated in an HDFC email, saved by the 6 AM run in pipeline\\balance_alerts.csv (date,account,balance),
whichever is newer, then moves forward by every HDFC-Savings transaction dated after it (from the alert emails,
already de-duplicated in transactions.csv). Alerts can miss money coming in, so if the result is below zero the
page does not show it and asks the user to type today's balance (that typed balance lives in the app's synced ticks).
slice savings has no balance column: it is the sum of every slice-Savings row since the account opened.
Cash in pocket is worked out in the page itself. build_dashboard.py passes the result as tracker["balances"].
"""
import csv, re
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
STMT = HERE.parent / "statements"
BAL_ALERTS = HERE / "balance_alerts.csv"


def hdfc_closing():
    """(date 'YYYY-MM-DD', closing balance) from the newest dated row across HDFC savings .xls files, or None."""
    import pandas as pd
    best = None
    for p in STMT.glob("HDFC*.xls*"):
        if p.name.upper().startswith("HDFCCC"):
            continue
        try:
            raw = pd.read_excel(p, header=None)
        except Exception:
            continue
        for _, r in raw.iterrows():
            d = str(r[0]).strip()
            if not re.fullmatch(r"\d{2}/\d{2}/\d{2,4}", d):
                continue
            bal = pd.to_numeric(r[6], errors="coerce")
            if pd.isna(bal):
                continue
            iso = datetime.strptime(d, "%d/%m/%y" if len(d) == 8 else "%d/%m/%Y").date().isoformat()
            if best is None or iso >= best[0]:     # later rows on the same day carry the later balance
                best = (iso, float(bal))
    return best


def email_balance(account="HDFC-Savings"):
    if not BAL_ALERTS.exists():
        return None
    with open(BAL_ALERTS, encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r.get("account") == account]
    if not rows:
        return None
    r = max(rows, key=lambda r: r["date"])
    return (r["date"][:10], float(r["balance"]))


def compute(tx):
    """tx: rows with date, source, kind, amount. Returns {"accounts": [...], "total": float}."""
    out = []
    st, em = hdfc_closing(), email_balance()
    anchor, src = (em, "bank email") if em and (not st or em[0] >= st[0]) else (st, "statement")
    if anchor:
        d0, bal = anchor
        after = [r for r in tx if r["source"] == "HDFC-Savings" and r["date"][:10] > d0]
        bal += sum(float(r["amount"]) * (1 if r["kind"] == "credit" else -1) for r in after)
        out.append({"name": "HDFC savings", "balance": round(bal, 2), "anchor": d0, "anchor_balance": anchor[1],
                    "as_of": max([d0] + [r["date"][:10] for r in after]), "ok": bal >= 0,
                    "how": f"{src} balance on {d0}" + (f" + {len(after)} payment{'s' if len(after) != 1 else ''} since" if after else "")})
    s = [r for r in tx if r["source"] == "slice-Savings"]
    if s:
        bal = sum(float(r["amount"]) * (1 if r["kind"] == "credit" else -1) for r in s)
        out.append({"name": "slice savings", "balance": round(bal, 2), "anchor": None, "ok": bal >= 0,
                    "as_of": max(r["date"][:10] for r in s), "how": "all slice rows since the account opened"})
    return {"accounts": out, "total": round(sum(a["balance"] for a in out), 2)}


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    from build_dashboard import load_tx
    for a in compute(load_tx())["accounts"]:
        print(f"{a['name']}: {a['balance']:,.2f} as of {a['as_of']} ok={a['ok']} ({a['how']})")
