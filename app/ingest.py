"""The only way the 6 AM Claude task adds data (security fix 2, 14 Nov 2026).

The task may WRITE only into pipeline\\inbox\\ and may RUN only this script, notes.py and auto_update.py.
It never writes the real data files or runs its own code, so text inside an email cannot make it do
anything else. This script checks every row before it touches a data file.

Inbox files (JSON lists), all optional:
  inbox\\alerts.json    [{"date":"YYYY-MM-DD","description":"...","amount":123.0,"source":"HDFC-Savings","kind":"debit","ref":"..."}]
  inbox\\rides.json     [{"date":"YYYY-MM-DD","time":"HH:MM","app":"Rapido","fare":40.0}]
  inbox\\balances.json  [{"date":"YYYY-MM-DD","account":"HDFC-Savings","balance":10976.74}]
  inbox\\statements.json [{"card":"AxisCC","statement_date":"YYYY-MM-DD","total_due":3346.92,"min_due":200.0,"due_date":"YYYY-MM-DD","ref":"<gmail id>"}]
Run:  python ingest.py              -> checks, appends new rows, empties the inbox, prints a summary
      python ingest.py --scan-done  -> sets alerts_state.json last_scan to today (only after a clean run)
"""
import csv, json, re, sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
INBOX = HERE / "inbox"
OLD_SOURCES = {"HDFC-Savings", "slice-Savings", "AMEX-Card", "HSBC-Card", "HDFC-Card", "Slice-Card", "AxisCC"}


def sources(profile):
    """(every account id, the card ids) from profile.json accounts; the old fixed names if the profile has none."""
    accts = (profile or {}).get("accounts") or []
    if not accts:
        return set(OLD_SOURCES), {s for s in OLD_SOURCES if s.endswith(("-Card", "CC"))}
    return {a["id"] for a in accts}, {a["id"] for a in accts if a.get("kind") == "card"}
DATE = re.compile(r"\d{4}-\d\d-\d\d$")


def _rows(name):
    f = INBOX / name
    if not f.exists():
        return []
    data = json.loads(f.read_text(encoding="utf-8") or "[]")
    if not isinstance(data, list):
        raise ValueError(f"{name}: must be a JSON list")
    return data


def _num(v, what):
    x = float(v)
    if not (0 <= x < 1e8):
        raise ValueError(f"{what}: amount out of range")
    return round(x, 2)


def _clean_text(s, n=120):
    return re.sub(r"[\r\n\t]+", " ", str(s)).strip()[:n]


def _append(path, header, rows, key):
    existing = set()
    if path.exists():
        with open(path, encoding="utf-8-sig", newline="") as f:
            existing = {key(r) for r in csv.DictReader(f)}
    new = [r for r in rows if key(r) not in existing]
    if new:
        first = not path.exists()
        with open(path, "a", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=header)
            if first:
                w.writeheader()
            w.writerows(new)
    return len(new), len(rows) - len(new)


def main():
    from money_profile import load_profile
    SOURCES, CARDS = sources(load_profile())
    if "--scan-done" in sys.argv:
        sf = HERE / "alerts_state.json"
        st = json.loads(sf.read_text(encoding="utf-8")) if sf.exists() else {}
        st["last_scan"] = date.today().isoformat()
        sf.write_text(json.dumps(st, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"last_scan = {st['last_scan']}")
        return
    bad, out = [], {}
    alerts = []
    for i, r in enumerate(_rows("alerts.json")):
        try:
            assert DATE.match(r["date"]), "date"
            assert r["source"] in SOURCES, "source"
            assert r["kind"] in ("debit", "credit"), "kind"
            alerts.append({"date": r["date"], "description": _clean_text(r["description"]), "amount": _num(r["amount"], "alert"),
                           "source": r["source"], "kind": r["kind"], "ref": _clean_text(r["ref"], 60)})
        except Exception as e:
            bad.append(f"alerts row {i}: {e}")
    rides = []
    for i, r in enumerate(_rows("rides.json")):
        try:
            assert DATE.match(r["date"]) and re.fullmatch(r"\d\d:\d\d", r["time"]), "date/time"
            assert r["app"] in ("Rapido", "Uber"), "app"
            rides.append({"date": r["date"], "time": r["time"], "app": r["app"], "fare": _num(r["fare"], "ride")})
        except Exception as e:
            bad.append(f"rides row {i}: {e}")
    bals = []
    for i, r in enumerate(_rows("balances.json")):
        try:
            assert DATE.match(r["date"]) and r["account"] in SOURCES, "date/account"
            bals.append({"date": r["date"], "account": r["account"], "balance": _num(r["balance"], "balance")})
        except Exception as e:
            bad.append(f"balances row {i}: {e}")
    stmts = []
    for i, r in enumerate(_rows("statements.json")):
        try:
            assert r["card"] in CARDS, "card"
            assert DATE.match(r["statement_date"]) and DATE.match(r["due_date"]), "dates"
            assert r["due_date"] >= r["statement_date"], "due before statement"
            stmts.append({"card": r["card"], "statement_date": r["statement_date"], "total_due": _num(r["total_due"], "statement"),
                          "min_due": _num(r.get("min_due") or 0, "min due"), "due_date": r["due_date"], "ref": _clean_text(r.get("ref", ""), 60)})
        except Exception as e:
            bad.append(f"statements row {i}: {e}")
    out["statements"] = _append(HERE / "card_statements.csv", ["card", "statement_date", "total_due", "min_due", "due_date", "ref"], stmts,
                                lambda r: (r["card"], r["statement_date"]))
    out["alerts"] = _append(HERE / "alerts.csv", ["date", "description", "amount", "source", "kind", "ref"], alerts, lambda r: r["ref"])
    out["rides"] = _append(HERE / "ride_receipts.csv", ["date", "time", "app", "fare"], rides, lambda r: (r["date"], r["time"], r["app"]))
    out["balances"] = _append(HERE / "balance_alerts.csv", ["date", "account", "balance"], bals, lambda r: (r["date"], r["account"], str(float(r["balance"]))))
    for name in ("alerts.json", "rides.json", "balances.json", "statements.json"):
        (INBOX / name).unlink(missing_ok=True)
    for k, (n, dup) in out.items():
        print(f"{k}: {n} added, {dup} already there")
    for b in bad:
        print("REJECTED", b)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    INBOX.mkdir(exist_ok=True)
    main()
