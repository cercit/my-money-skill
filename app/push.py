"""Phone notifications for the My Money PWA (14 Nov 2026).

How it works:
- A VAPID key pair (the app's own push identity) lives in the system password store (Credential Manager or Keychain) ("my-money-push").
  The public half goes into the phone page; the private half never leaves this laptop.
- When the user taps "Turn on notifications" on the phone, the browser makes a push subscription. The page
  stores it in the encrypted sync store (tick key "push"), like every other tick.
- After the morning update, auto_update.py runs  python push.py --morning : it reads the subscription
  from the sync store and sends one short message through Apple's / Google's push service.
- No amounts on the lock screen: the message says the update is ready and how many things need you.

Run:  python push.py --morning      (send the morning message, if a phone has subscribed)
      python push.py --test         (send a test message now)
      python push.py --public-key   (print the public key; creates the key pair the first time)
"""
import base64, hashlib, json, sys, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = ("my-money-push", "vapid")
CONTACT = __import__("money_profile").load_profile()["app_url"] or "https://example.com"   # required contact field; Apple rejects fake mailto domains


def _b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def keys():
    """(public key for the browser, private key PEM). Created once and kept in Credential Manager."""
    import keyring
    v = keyring.get_password(*VAULT)
    if v:
        d = json.loads(v)
        return d["public"], d["private_pem"]
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    priv = ec.generate_private_key(ec.SECP256R1())
    pub = priv.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    pem = priv.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    keyring.set_password(*VAULT, json.dumps({"public": _b64u(pub), "private_pem": pem}))
    return _b64u(pub), pem


def _state():
    """Decrypted sync blob (ticks, notes, push subscription)."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    sys.path.insert(0, str(HERE))
    from build_mobile import vault_load
    k = vault_load()
    if not k:
        return {}
    cfg = json.loads((HERE / "sync-config.json").read_text(encoding="utf-8"))
    sid = hashlib.sha256(k["sk"] + b"|id").hexdigest()
    req = urllib.request.Request(f"{cfg['url']}/rest/v1/rpc/pf_sync_get", data=json.dumps({"p_id": sid}).encode(),
                                 headers={"apikey": cfg["key"], "Content-Type": "application/json"}, method="POST")
    rows = json.loads(urllib.request.urlopen(req, timeout=30).read() or "null")
    if not rows:
        return {}
    iv, ct = rows[0]["blob"].split(".")
    return json.loads(AESGCM(k["sk"]).decrypt(base64.b64decode(iv), base64.b64decode(ct), None))


def send(title, body, badge=None, tag="mm-morning"):
    from pywebpush import webpush, WebPushException
    st = _state()
    sub = (st.get("v") or {}).get("push")
    if not sub or not isinstance(sub, dict) or not sub.get("sub"):
        print("push: no phone has turned on notifications yet")
        return False
    from py_vapid import Vapid01
    _, pem = keys()
    pem = Vapid01.from_pem(pem.encode())   # pywebpush wants a key object, not PEM text
    payload = json.dumps({"title": title, "body": body, "badge": badge, "tag": tag})
    try:
        webpush(subscription_info=sub["sub"], data=payload, vapid_private_key=pem,
                vapid_claims={"sub": CONTACT}, ttl=6 * 3600)
        print(f"push: sent '{title}'")
        return True
    except WebPushException as e:
        code = getattr(e.response, "status_code", None)
        print(f"push: failed ({code}). {'The phone unsubscribed; turn notifications on again in the app.' if code in (404, 410) else e}")
        return False


def need_count():
    """How many chat messages are waiting on the user (the red number on the app icon)."""
    f = HERE / "notes_state.json"
    ns = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    return sum(1 for v in ns.values() if v.get("status") == "needs-you")


def morning():
    ns_f = HERE / "notes_state.json"
    ns = json.loads(ns_f.read_text(encoding="utf-8")) if ns_f.exists() else {}
    from datetime import date
    today = date.today().isoformat()
    need = sum(1 for v in ns.values() if v.get("status") == "needs-you")
    done_today = sum(1 for v in ns.values() if v.get("at") == today and v.get("status") == "done")
    bits = []
    if done_today:
        bits.append(f"{done_today} message{'s' if done_today > 1 else ''} handled")
    if need:
        bits.append(f"{need} need{'s' if need == 1 else ''} you")
    body = " · ".join(bits) or "Open to see today's number and keep your streak."
    return send("Your money update is ready ☀️", body, badge=need)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if a == ["--public-key"]:
        print(keys()[0])
    elif a == ["--test"]:
        send("My Money test 🔔", "Notifications are working.", badge=need_count(), tag="mm-test")
    elif a == ["--morning"]:
        morning()
    else:
        sys.exit(__doc__)
