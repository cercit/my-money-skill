"""Investments page data.

- activity: pipeline\\invest_alerts.csv, filled every morning by fetch_statements.py from three kinds of mail
  (Groww "SIP: Units allocated", CDSL "Transactions In Your Demat Account", CAMS NPS "Contribution Confirmation").
- holdings: output\\holdings.json, written by the CDSL statement reader. That reader is added only after the
  first unlocked CDSL statement has been checked against the statement's own total, so until then it is None
  and the page says so. No guessed numbers.

Money put in and taken out each month is worked out in the page itself from the bank transactions.
build_dashboard.py calls collect() and passes the result to the page as tracker["investments"].
"""
import csv, json, re
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ALERTS = HERE / "invest_alerts.csv"
HOLDINGS = HERE.parent / "output" / "holdings.json"


def _num(v):
    try:
        return round(float(v), 4)
    except (TypeError, ValueError):
        return None


def collect(limit=80):
    activity = []
    if ALERTS.exists():
        with open(ALERTS, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                activity.append({"date": r["date"], "kind": r["kind"], "name": r["name"],
                                 "amount": _num(r.get("amount")), "units": _num(r.get("units")), "nav": _num(r.get("nav"))})
    for r in activity:
        r["name"] = re.sub(r"\s+", " ", r["name"]).strip()
    # A SIP shows up twice: Groww's "units allocated" mail and CDSL's "credited to demat" mail. Keep the SIP one.
    sips = [(date.fromisoformat(r["date"]), r["units"]) for r in activity if r["kind"] == "sip" and r["units"]]
    def is_sip_echo(r):
        if r["kind"] != "demat-credit" or not r["units"]:
            return False
        d = date.fromisoformat(r["date"])
        # older Groww mails round the units to 2 places (47.73 for 47.731), so allow that much difference
        return any(abs(u - r["units"]) < 0.0056 and abs((d - sd).days) <= 4 for sd, u in sips)
    activity = [r for r in activity if not is_sip_echo(r)]
    activity.sort(key=lambda r: r["date"], reverse=True)
    holdings = None
    try:                                   # newest unlocked CDSL statement -> output\holdings.json (only when it changed)
        from cas_holdings import refresh
        refresh()
    except Exception as e:
        print(f"holdings not refreshed: {e}")
    if HOLDINGS.exists():
        try:
            holdings = json.loads(HOLDINGS.read_text(encoding="utf-8"))
        except ValueError:
            holdings = None
    if holdings:                           # the user says they sold these after the statement date: drop them until the next statement
        try:
            sold = {s["isin"] for s in json.loads((HERE / "tracker.json").read_text(encoding="utf-8")).get("holdings_sold", [])}
        except Exception:
            sold = set()
        gone = [i for i in holdings.get("items", []) if i.get("isin") in sold]
        if gone:
            holdings["items"] = [i for i in holdings["items"] if i.get("isin") not in sold]
            holdings["total"] = round(sum(i["value"] for i in holdings["items"]), 2)
            holdings["sold_since"] = [i["name"] for i in gone]
    if holdings:                           # the user's Groww fund values (sent on the 1st of each month) replace the CDSL fund rows
        try:
            mf = json.loads((HERE / "tracker.json").read_text(encoding="utf-8")).get("mf_manual")
        except Exception:
            mf = None
        if mf and mf.get("funds") and mf.get("as_of", "") >= holdings.get("as_of", ""):
            shares = [i for i in holdings.get("items", []) if i.get("type") != "Mutual funds"]
            funds = [{"type": "Mutual funds", "isin": None, "name": f["name"], "units": None, "price": None,
                      "value": f["value"], "cost": f.get("invested"), "from": mf.get("source", "Groww")} for f in mf["funds"]]
            holdings["items"] = funds + shares
            holdings["total"] = round(sum(i["value"] for i in holdings["items"]), 2)
            holdings["as_of_note"] = f"funds on {mf['as_of']} (Groww) · shares on {holdings['as_of']} (CDSL)"
            holdings["shares_as_of"], holdings["as_of"] = holdings["as_of"], mf["as_of"]
    return {"activity": activity[:limit], "holdings": holdings}


if __name__ == "__main__":
    d = collect()
    print(f"{len(d['activity'])} activity rows; holdings: {'yes' if d['holdings'] else 'not yet'}")
