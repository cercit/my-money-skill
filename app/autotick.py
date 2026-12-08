"""Fill in habits the user forgot to tick, but ONLY where the data proves them (decision 9 Nov 2026).

Runs from auto_update.py after the morning rebuild. Reads and writes the same encrypted tick store the
phone app uses (key from the system password store (Credential Manager or Keychain)). It never changes a tick or untick the user made; it only
adds missing ones, marked "auto" (worth half points on the Goals tab).

Proven habits:
  d-spend : day-to-day spending that day (bank + any card data) is at or under the daily limit
  d-card  : no CRED / wallet / voucher / loan-app money that day, and no spend on cards other than HSBC
  m-emi   : the HDFC loan EMI debit is seen in that month
Run with --dry-run to see what it would tick without saving.
"""
import base64, csv, hashlib, json, os, re, sys, time, urllib.request
from datetime import date, timedelta
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from cashflow import week_bucket          # same "day-to-day" definition as the Weekly tab
from build_mobile import vault_load

RISKY = re.compile(r"CRED|DREAMPLUG|MOBIKWIK|WALLET|VOUCHER|SHOPWISE|CUSTCAP|ADD MONEY", re.I)
from money_profile import load_profile, emi_seen
PROFILE = load_profile()
MAIN_CARD = next((a["id"] for a in PROFILE["accounts"] if a.get("kind") == "card" and a.get("name", a["id"]) == PROFILE["main_card"]), None)
OTHER_CARDS = {a["id"] for a in PROFILE["accounts"] if a.get("kind") == "card" and a["id"] != MAIN_CARD}


def rpc(cfg, fn, body):
    req = urllib.request.Request(f"{cfg['url']}/rest/v1/rpc/{fn}", data=json.dumps(body).encode(),
                                 headers={"apikey": cfg["key"], "Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or "null")


def main(dry):
    keys = vault_load()
    if not keys:
        sys.exit("autotick: the phone app isn't set up yet, so there is nothing to read.")
    cfg = json.loads((HERE / "sync-config.json").read_text(encoding="utf-8"))
    sk = keys["sk"]; sid = hashlib.sha256(sk + b"|id").hexdigest(); aes = AESGCM(sk)

    rows = rpc(cfg, "pf_sync_get", {"p_id": sid})
    state = {"v": {}, "t": {}}
    if rows:
        iv, ct = rows[0]["blob"].split(".")
        state = json.loads(aes.decrypt(base64.b64decode(iv), base64.b64decode(ct), None))
    v, t = state.setdefault("v", {}), state.setdefault("t", {})

    tracker = json.loads((HERE / "tracker.json").read_text(encoding="utf-8"))
    start = date.fromisoformat(tracker.get("habits_start", tracker["plan"]["start"]))
    limit = round(tracker.get("weekly_spend_allowance", 1600) / 70) * 10   # Rs 230 for a 1,600 week
    tx = list(csv.DictReader(open(ROOT / "output" / "transactions.csv", encoding="utf-8-sig")))
    by_day = {}
    for r in tx:
        by_day.setdefault(r["date"][:10], []).append(r)

    today, now, added = date.today(), int(time.time() * 1000), []
    d = start
    while d < today:                                   # only finished days
        ds, day = d.isoformat(), by_day.get(d.isoformat(), [])
        k = f"r:d-spend:{ds}"
        if k not in v:
            spent = sum(float(r["amount"]) for r in day if week_bucket(r) == "daily")
            if spent <= limit:
                added.append((k, f"spent Rs {spent:,.0f} (limit {limit})"))
        k = f"r:d-card:{ds}"
        if k not in v:
            bad = [r for r in day if (r["kind"] == "debit" and (RISKY.search(r["description"]) or r["source"] in OTHER_CARDS
                   or r["category"] == "Card cash-out (CRED / wallet)")) or r["category"] == "Income: borrowing"]
            if not bad:
                added.append((k, "no CRED/wallet/loan/other-card money"))
        d += timedelta(days=1)

    months = sorted({r["date"][:7] for r in tx if r["date"][:10] >= start.isoformat()})
    for m in months:
        k = f"r:m-emi:{m}"
        if k not in v and any(r["date"].startswith(m) and emi_seen(r, tracker.get("loans", [])) for r in tx):
            added.append((k, "EMI debit seen"))

    cap = tracker.get("card_cap", 0)                    # weekly: main-card spend in the 30 days to that Sunday under the cap
    mon = start - timedelta(days=start.weekday())
    while mon + timedelta(days=6) < today:
        sun = mon + timedelta(days=6); k = f"r:w-card:w{mon.isoformat()}"
        if k not in v:
            lo = (sun - timedelta(days=29)).isoformat()
            hs = sum(float(r["amount"]) for r in tx if r["source"] == MAIN_CARD and r["kind"] == "debit" and lo <= r["date"][:10] <= sun.isoformat())
            if hs <= cap:
                added.append((k, f"HSBC spend Rs {hs:,.0f} in 30 days (cap {cap:,})"))
        mon += timedelta(days=7)
    for m in months:                                   # monthly: a card bill paid and no card fee/interest that month
        k = f"r:m-bills:{m}"
        if k in v:
            continue
        paid = any(r["kind"] == "debit" and r["date"].startswith(m) and r["category"] == "Card bill payments" for r in tx)
        fees = any(r["kind"] == "debit" and r["date"].startswith(m) and r["category"] == "Fees / charges / interest" for r in tx)
        if paid and not fees:
            added.append((k, "card bill paid, no fee or interest"))

    for k, why in added:
        print(f"  {'would tick' if dry else 'ticked'} {k}: {why}")
        if not dry:
            v[k] = "auto"; t[k] = now
    if added and not dry:
        iv = os.urandom(12)
        blob = base64.b64encode(iv).decode() + "." + base64.b64encode(aes.encrypt(iv, json.dumps(state).encode(), None)).decode()
        rpc(cfg, "pf_sync_put", {"p_id": sid, "p_blob": blob})
    print(f"autotick: {len(added)} habit{'s' if len(added) != 1 else ''} {'to fill' if dry else 'filled'} from data")


if __name__ == "__main__":
    main("--dry-run" in sys.argv)
