"""Card statements -> what is due on each card and by when (26 Nov 2026).

The 6 AM task reads statement emails and puts one row per statement in inbox/statements.json;
ingest.py checks it and saves it to card_statements.csv. This module takes the latest statement
for each card, subtracts payments made since the statement date, and writes the result onto the
card in tracker["cards"]: c["owed"] = what is still due, c["stmt"] = the statement details.

A payment counts for a card when it is a "Card bill payments" debit from the bank on or after the
statement date and either names the card (AMEX, HSBC, AXIS, SLICE, HDFC) or is within Rs 5 of the
amount due or minimum due (CRED payments don't name the card). Credits on the card itself count too.
"""
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILE = HERE / "card_statements.csv"
HEADER = ["card", "statement_date", "total_due", "min_due", "due_date", "ref"]
CARDS = {                       # statement source -> (word in tracker card name, words in a bank payment)
    "AMEX-Card": ("AMEX", ("AMERICAN EXPRESS", "AMEX")),
    "HSBC-Card": ("HSBC", ("HSBC",)),
    "HDFC-Card": ("HDFC", ("HDFC CARD", "HDFC CREDIT")),
    "AxisCC": ("Axis", ("AXIS BANK CREDIT", "AXIS CC", "FLIPKART AXIS")),
    "Slice-Card": ("slice", ("SLICE",)),
}
for _a in __import__("money_profile").load_profile()["accounts"]:      # "CC 1234" in a bill payment names the card
    if _a.get("kind") == "card" and _a.get("last4") and _a["id"] in CARDS:
        CARDS[_a["id"]] = (CARDS[_a["id"]][0], CARDS[_a["id"]][1] + (f"CC {_a['last4']}", _a["last4"]))
TOL = 5.0


def latest():
    if not FILE.exists():
        return {}
    with open(FILE, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    out = {}
    for r in rows:
        if r["card"] not in out or r["statement_date"] > out[r["card"]]["statement_date"]:
            out[r["card"]] = r
    return out


def paid_since(tx, src, st):
    total, mn = float(st["total_due"]), float(st["min_due"] or 0)
    words = CARDS[src][1]
    paid, rows = 0.0, []
    for r in tx:
        if r["date"] < st["statement_date"]:
            continue
        a = float(r["amount"])
        d = r["description"].upper()
        bank_pay = r["kind"] == "debit" and r["category"] == "Card bill payments" and (
            any(w in d for w in words) or abs(a - total) <= TOL or (mn and abs(a - mn) <= TOL))
        card_credit = r["kind"] == "credit" and r["source"] == src and r["category"] != "Income: card cash-out"
        if bank_pay or card_credit:
            paid += a
            rows.append([r["date"], r["description"][:40], round(a, 2)])
    return round(paid, 2), rows


def apply(tracker, tx):
    st_all = latest()
    for src, st in st_all.items():
        word = CARDS[src][0]
        card = next((c for c in tracker.get("cards", []) if word.lower() in c["name"].lower()), None)
        if not card:
            continue
        total = float(st["total_due"])
        paid, rows = paid_since(tx, src, st)
        left = round(max(0.0, total - paid), 2)
        if left <= TOL:
            left = 0.0
        card["owed"] = left
        card["stmt"] = {"date": st["statement_date"], "total": total, "min": float(st["min_due"] or 0),
                        "due": st["due_date"], "paid": paid, "paid_rows": rows, "left": left}
    return st_all


if __name__ == "__main__":
    import json, sys
    sys.stdout.reconfigure(encoding="utf-8")
    tx = list(csv.DictReader(open(HERE.parent / "output" / "transactions.csv", encoding="utf-8-sig")))
    tr = json.loads((HERE / "tracker.json").read_text(encoding="utf-8"))
    apply(tr, tx)
    for c in tr["cards"]:
        print(c["name"], c.get("owed"), c.get("stmt"))
