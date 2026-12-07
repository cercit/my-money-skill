"""Notes the user types in the app's "Tell the app" box (14 Nov 2026).

The app saves them, encrypted, in the same sync store as the habit ticks. The 6 AM Claude task uses:
  python notes.py                                   -> prints the new notes, writes notes_inbox.json
  python notes.py --cats                            -> the categories a re-tag may use
  python notes.py --gaps                            -> open ledger gaps (ref, dates, amount) for "Ledger ..." answers
  python notes.py --cash DATE AMOUNT "WHAT" ID      -> cash_log.csv (cash is already counted when it was
                                                       withdrawn; this only records what it was used for)
  python notes.py --retag DATE AMOUNT SOURCE "DESCRIPTION" "CATEGORY" ID
                                                    -> note_retags.json (overrides.apply reads it; the app's own re-tags win)
  python notes.py --task ACTION_ID ID               -> marks that tracker.json action done
  python notes.py --pocket AMOUNT ID                -> pocket_set.json (cash in wallet, from a chat message)
  python notes.py --balance DATE AMOUNT ACCOUNT ID  -> balance_alerts.csv (a balance from a pasted bank SMS)
  python notes.py --mark ID done|needs-you "RESULT" -> just records what happened
Every command also marks the note in notes_state.json, and the app shows that status next to the note.
"""
import base64, csv, hashlib, json, re, sys, urllib.request
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STATE = HERE / "notes_state.json"
INBOX = HERE / "notes_inbox.json"
CASH = HERE / "cash_log.csv"
RETAGS = HERE / "note_retags.json"
sys.path.insert(0, str(HERE))


def _rw_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _save_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def mark(nid, status, result):
    if status not in ("done", "needs-you"):
        sys.exit("status must be done or needs-you")
    ns = _rw_json(STATE, {})
    ns[nid] = {"status": status, "result": result[:200], "at": date.today().isoformat()}
    _save_json(STATE, ns)
    print(f"note {nid}: {status} - {result}")


def pull():
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from build_mobile import vault_load
    keys = vault_load()
    if not keys:
        sys.exit("notes: no key in Windows Credential Manager (run publish-phone.bat once).")
    cfg = json.loads((HERE / "sync-config.json").read_text(encoding="utf-8"))
    sk = keys["sk"]; sid = hashlib.sha256(sk + b"|id").hexdigest()
    req = urllib.request.Request(f"{cfg['url']}/rest/v1/rpc/pf_sync_get", data=json.dumps({"p_id": sid}).encode(),
                                 headers={"apikey": cfg["key"], "Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        rows = json.loads(r.read() or "null")
    if not rows:
        return {}
    iv, ct = rows[0]["blob"].split(".")
    state = json.loads(AESGCM(sk).decrypt(base64.b64decode(iv), base64.b64decode(ct), None))
    return state.get("notes", {})


def categories():
    with open(ROOT / "output" / "transactions.csv", encoding="utf-8-sig", newline="") as f:
        return sorted({r["category"] for r in csv.DictReader(f)})


def main(a):
    if not a:
        notes, ns = pull(), _rw_json(STATE, {})
        new = [{"id": k, "at": n.get("at"), "text": n.get("text", ""), "kind": n.get("kind"), "cat": n.get("cat")} for k, n in notes.items()
               if not n.get("del") and k not in ns]
        new.sort(key=lambda n: n["at"] or 0)
        _save_json(INBOX, new)
        for n in new:
            when = date.fromtimestamp((n["at"] or 0) / 1000).isoformat()
            remark = f" | user says: {n['kind']}" + (f" / {n['cat']}" if n["cat"] else "") if n["kind"] else ""
            print(f"--- {n['id']} | {when}{remark}\n{n['text']}")
        print(f"notes: {len(new)} new")
    elif a[0] == "--cats":
        print("\n".join(categories()))
    elif a[0] == "--gaps":                          # open ledger gaps (ledger.py): what a "Ledger ..." chat answer is about
        import ledger
        with open(ROOT / "output" / "transactions.csv", encoding="utf-8-sig", newline="") as f:
            L = ledger.build(list(csv.DictReader(f)))
        for g in L["open_gaps"]:
            kind = "debit" if g["gap"] < 0 else "credit"
            print(f'{g["ref"]} | {g["from"]} to {g["to"]} | amount {abs(g["gap"]):.2f} | kind {kind} | date {g["to"]}')
        if not L["open_gaps"]:
            print("no open gaps")
    elif a[0] == "--cash" and len(a) == 5:
        d, amt, what, nid = a[1], float(a[2]), a[3], a[4]
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", d) or amt <= 0:
            sys.exit("--cash needs DATE as YYYY-MM-DD and an amount above 0")
        new_file = not CASH.exists()
        with open(CASH, "a", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            if new_file:
                w.writerow(["date", "amount", "what", "note"])
            w.writerow([d, f"{amt:.2f}", what, nid])
        mark(nid, "done", f"Cash ₹{amt:,.0f} on {what} noted ({d})")
    elif a[0] == "--retag" and len(a) == 7:
        from overrides import tx_key
        d, amt, src, desc, cat, nid = a[1], float(a[2]), a[3], a[4], a[5], a[6]
        if cat not in categories():
            sys.exit(f"unknown category {cat!r}; see --cats")
        o = _rw_json(RETAGS, {"tx": {}})
        o.setdefault("tx", {})[tx_key(d, amt, src, desc)] = cat
        _save_json(RETAGS, o)
        mark(nid, "done", f"₹{amt:,.0f} on {d} now tagged {cat}")
    elif a[0] == "--task" and len(a) == 3:
        aid, nid = a[1], a[2]
        tf = HERE / "tracker.json"
        raw = tf.read_bytes(); crlf = b"\r\n" in raw; end_nl = raw.endswith(b"\n")
        t = json.loads(raw.decode("utf-8"))
        hit = [x for x in t["actions"] if x["id"] == aid]
        if not hit:
            sys.exit(f"no action {aid!r} in tracker.json")
        hit[0]["status"] = "done"
        text = json.dumps(t, indent=2, ensure_ascii=False) + ("\n" if end_nl else "")
        tf.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))
        mark(nid, "done", f"Marked done: {hit[0]['task'][:90]}")
    elif a[0] == "--pocket" and len(a) == 3:       # cash in wallet told in chat -> pocket_set.json (the app uses the newest count)
        import time
        amt, nid = float(a[1]), a[2]
        _save_json(HERE / "pocket_set.json", {"a": amt, "at": int(time.time() * 1000)})
        mark(nid, "done", f"Cash in wallet set to ₹{amt:,.0f}")
    elif a[0] == "--balance" and len(a) == 5:      # a bank balance from a pasted SMS -> balance_alerts.csv (balances.py uses the newest)
        d, amt, acct, nid = a[1], float(a[2]), a[3], a[4]
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", d) or amt < 0:
            sys.exit("--balance needs DATE as YYYY-MM-DD and an amount")
        bf = HERE / "balance_alerts.csv"; new_file = not bf.exists()
        with open(bf, "a", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            if new_file:
                w.writerow(["date", "account", "balance"])
            w.writerow([d, acct, f"{amt:.2f}"])
        mark(nid, "done", f"Bank balance ₹{amt:,.2f} on {d} saved; the Bank figure starts from it")
    elif a[0] == "--mark" and len(a) == 4:
        mark(a[1], a[2], a[3])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
