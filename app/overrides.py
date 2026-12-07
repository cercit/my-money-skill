"""Category re-tags the user makes in the app (tap a transaction -> pick a category).

pull()  : read them from the encrypted sync store (vault key) -> category_overrides.json   [6 AM run]
apply() : put them on the transactions after the normal rules                              [run.py]

Keys must match the app (dashboard_template.html payeeKey / txKey):
  payee key = description without " [alert]" and "UPI-", part before the first "-", upper-case,
              digits and symbols removed, first two words
  txn key   = date|amount(2 dp)|source|payee key
A per-transaction re-tag wins over a per-payee one.
"""
import base64, hashlib, json, re, sys, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "category_overrides.json"


def payee_key(desc):
    x = str(desc or "").upper()
    x = re.sub(r" \[ALERT\]$", "", x)
    x = re.sub(r"^UPI-", "", x)
    x = x.split("-")[0]
    x = re.sub(r"[0-9]", " ", x)
    x = re.sub(r"[^A-Z& ]", " ", x)
    x = re.sub(r"\s+", " ", x).strip()
    return " ".join(x.split(" ")[:2])


def tx_key(date, amount, source, desc):
    return f"{str(date)[:10]}|{float(amount):.2f}|{source}|{payee_key(desc)}"


def apply(df):
    """df has date (Timestamp), amount, source, description, category. Returns df with re-tags applied."""
    o = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    tx, pay = o.get("tx", {}), o.get("payee", {})
    nf = HERE / "note_retags.json"                      # re-tags made from notes in the app (notes.py); the app's own win
    ntx = json.loads(nf.read_text(encoding="utf-8")).get("tx", {}) if nf.exists() else {}
    if not tx and not pay and not ntx:
        return df
    n = 0
    cats = []
    for r in df.itertuples():
        k = tx_key(r.date.strftime("%Y-%m-%d") if hasattr(r.date, "strftime") else r.date, r.amount, r.source, r.description)
        c = tx.get(k) or ntx.get(k) or pay.get(payee_key(r.description))
        if c and c != r.category:
            n += 1
        cats.append(c or r.category)
    df = df.copy()
    df["category"] = cats
    print(f"Your re-tags: {n} transaction(s) changed ({len(tx)} single, {len(pay)} payee rules)")
    return df


def _save_typed_balance(bs):
    """The HDFC balance the user types in the app (money bar) -> balance_alerts.csv, so the ledger gets a checkpoint (6 Dec 2026)."""
    try:
        import csv
        from datetime import datetime, timedelta, timezone
        if not bs or not bs.get("at") or float(bs.get("a", -1)) < 0:
            return
        d = datetime.fromtimestamp(bs["at"] / 1000, timezone(timedelta(hours=5, minutes=30))).date().isoformat()
        row = {"date": d, "account": "HDFC-Savings", "balance": round(float(bs["a"]), 2)}
        f = HERE / "balance_alerts.csv"
        seen = set()
        if f.exists():
            with open(f, encoding="utf-8-sig", newline="") as fh:
                seen = {(r["date"], r["account"], float(r["balance"])) for r in csv.DictReader(fh)}
        if (d, "HDFC-Savings", row["balance"]) in seen:
            return
        first = not f.exists()
        with open(f, "a", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["date", "account", "balance"])
            if first:
                w.writeheader()
            w.writerow(row)
        print(f"typed HDFC balance saved for {d}")
    except Exception as e:
        print(f"typed balance skipped: {e}")


def pull():
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    sys.path.insert(0, str(HERE))
    from build_mobile import vault_load
    keys = vault_load()
    if not keys:
        sys.exit("overrides: no key in Windows Credential Manager (run publish-phone.bat once).")
    cfg = json.loads((HERE / "sync-config.json").read_text(encoding="utf-8"))
    sk = keys["sk"]; sid = hashlib.sha256(sk + b"|id").hexdigest()
    req = urllib.request.Request(f"{cfg['url']}/rest/v1/rpc/pf_sync_get", data=json.dumps({"p_id": sid}).encode(),
                                 headers={"apikey": cfg["key"], "Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        rows = json.loads(r.read() or "[]")
    cat = {}
    if rows:
        iv, ct = rows[0]["blob"].split(".")
        state = json.loads(AESGCM(sk).decrypt(base64.b64decode(iv), base64.b64decode(ct), None))
        cat = state.get("cat", {})
        _save_typed_balance((state.get("v") or {}).get("bankset"))
    out ={"tx": {k[2:]: v["c"] for k, v in cat.items() if k.startswith("t:")},
           "payee": {k[2:]: v["c"] for k, v in cat.items() if k.startswith("p:")}}
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"overrides: {len(out['tx'])} single re-tags, {len(out['payee'])} payee rules")


if __name__ == "__main__":
    pull()
