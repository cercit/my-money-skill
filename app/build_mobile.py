"""Build a password-locked copy of dashboard.html for the iPhone (folder ..\\mobile\\).

The whole dashboard is encrypted on this PC with AES-256-GCM. The key comes from your password
(PBKDF2-SHA256, 600,000 rounds). The website only ever holds scrambled data; the phone unlocks it
in the browser after you type the password. The password is never saved in any file.

Run via publish-phone.bat (it asks for the password, builds, then uploads to Vercel).
"""
import base64, getpass, json, os, sys
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SRC = ROOT / "dashboard.html"
OUT = ROOT / "my-money"
TEST_SITE = "--site=test" in sys.argv   # TEST site: same live data (same sync key), own folder and link
if TEST_SITE:
    SRC = ROOT / "dashboard-test.html"
    OUT = ROOT / "my-money-test"
ROUNDS = 600_000

SHELL = r"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex, nofollow">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="My Money">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<link rel="apple-touch-icon" href="icon.png?v=2">
<link rel="icon" href="icon.png?v=2">
<link rel="manifest" href="manifest.webmanifest">
<meta name="theme-color" content="#0b0d12">
<title>My Money</title>
<style>
:root{--bg:#f4f5f7;--card:#fff;--ink:#1d2433;--mute:#6b7280;--acc:#2f5d8a;--bad:#c0392b}
@media (prefers-color-scheme:dark){:root{--bg:#111418;--card:#1b2027;--ink:#e8ebf0;--mute:#9aa3ae;--acc:#7fb0e0;--bad:#ff7b6b}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
min-height:100vh;display:flex;align-items:center;justify-content:center;padding:16px}
.box{background:var(--card);border-radius:14px;padding:28px 22px;width:100%;max-width:360px;box-shadow:0 2px 12px rgba(0,0,0,.08)}
h1{font-size:22px;margin:0 0 4px}p{color:var(--mute);margin:0 0 18px;font-size:14px}
input[type=password]{width:100%;font-size:17px;padding:12px;border:1px solid #c8ced6;border-radius:10px;background:transparent;color:var(--ink)}
button{width:100%;margin-top:12px;font-size:17px;padding:12px;border:0;border-radius:10px;background:var(--acc);color:#fff;font-weight:600}
label{display:flex;gap:8px;align-items:center;margin-top:12px;font-size:14px;color:var(--mute)}
#err{color:var(--bad);font-size:14px;min-height:20px;margin-top:10px}
</style></head><body>
<form class="box" id="f" autocomplete="off">
<h1>My Money</h1><p>Updated __BUILT__. Enter your password to open.</p>
<input type="password" id="pw" placeholder="Password" autofocus>
<label><input type="checkbox" id="rem"> Remember on this phone</label>
<button type="submit" id="go">Open</button>
<div id="err"></div>
</form>
<script>
if ('serviceWorker' in navigator) { navigator.serviceWorker.register('sw.js').catch(() => {}); }   // PWA: offline + notifications
const D = __DATA__;
const b64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
const KEYSTORE = 'mm-key-' + D.salt.slice(0, 8);
async function keyFrom(pw){
  const base = await crypto.subtle.importKey('raw', new TextEncoder().encode(pw), 'PBKDF2', false, ['deriveKey']);
  return crypto.subtle.deriveKey({name:'PBKDF2', salt:b64(D.salt), iterations:D.rounds, hash:'SHA-256'},
    base, {name:'AES-GCM', length:256}, true, ['decrypt']);
}
async function openWith(key){
  const plain = await crypto.subtle.decrypt({name:'AES-GCM', iv:b64(D.iv)}, key, b64(D.ct));
  const html = new TextDecoder().decode(plain);
  document.open(); document.write(html); document.close(); window.scrollTo(0, 0);
}
(async () => {   // saved key from an earlier "Remember on this phone"
  try { const raw = localStorage.getItem(KEYSTORE);
    if (raw) { const k = await crypto.subtle.importKey('raw', b64(raw), 'AES-GCM', false, ['decrypt']); await openWith(k); }
  } catch (e) { try { localStorage.removeItem(KEYSTORE); } catch (_) {} }
})();
document.getElementById('f').onsubmit = async ev => {
  ev.preventDefault();
  const err = document.getElementById('err'), go = document.getElementById('go');
  err.textContent = ''; go.disabled = true; go.textContent = 'Opening…';
  try {
    const key = await keyFrom(document.getElementById('pw').value);
    if (document.getElementById('rem').checked) {
      try { const raw = new Uint8Array(await crypto.subtle.exportKey('raw', key));
        localStorage.setItem(KEYSTORE, btoa(String.fromCharCode(...raw))); } catch (_) {}
    }
    await openWith(key);
  } catch (e) { err.textContent = 'Wrong password.'; go.disabled = false; go.textContent = 'Open'; }
};
</script></body></html>
"""

VERCEL_JSON = {"headers": [{"source": "/(.*)", "headers": [
    {"key": "X-Robots-Tag", "value": "noindex, nofollow"},
    {"key": "Cache-Control", "value": "no-cache"}]}]}


def make_icon(path):
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return False
    img = Image.new("RGB", (180, 180), (47, 93, 138))
    d = ImageDraw.Draw(img)
    try:
        f = ImageFont.truetype("seguisb.ttf", 110)
    except OSError:
        f = ImageFont.load_default()
    d.text((90, 92), "₹", fill="white", font=f, anchor="mm")
    img.save(path)
    return True


SW_JS = r"""const C='mm-v2';
self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('fetch',e=>{
  if(e.request.method!=='GET' || new URL(e.request.url).origin!==location.origin) return;
  e.respondWith(fetch(e.request).then(r=>{ const cp=r.clone(); caches.open(C).then(c=>c.put(e.request,cp)); return r; })
    .catch(()=>caches.match(e.request)));
});
self.addEventListener('push',e=>{
  let d={}; try{ d=e.data.json(); }catch(_){ d={title:'My Money', body:e.data?e.data.text():''}; }
  const jobs=[self.registration.showNotification(d.title||'My Money',{body:d.body||'',icon:'icon-192.png',badge:'icon-192.png',tag:d.tag||'mm',renotify:true,data:{url:'/'}})];
  if(typeof d.badge==='number' && self.navigator && self.navigator.setAppBadge){ jobs.push((d.badge>0? self.navigator.setAppBadge(d.badge) : self.navigator.clearAppBadge()).catch(()=>{})); }
  e.waitUntil(Promise.all(jobs));
});
self.addEventListener('notificationclick',e=>{
  e.notification.close();
  e.waitUntil(clients.matchAll({type:'window',includeUncontrolled:true}).then(ws=>{ for(const w of ws){ if('focus' in w) return w.focus(); } return clients.openWindow('/'); }));
});
"""

MANIFEST = {"name": "My Money", "short_name": "My Money", "start_url": "/", "scope": "/", "display": "standalone",
            "background_color": "#0b0d12", "theme_color": "#0b0d12",
            "icons": [{"src": "icon-192.png?v=2", "sizes": "192x192", "type": "image/png"},
                      {"src": "icon-512.png?v=2", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}]}


def write_pwa_files():
    """Installable app: manifest, service worker (offline copy + push), larger icons from icon.png."""
    m = dict(MANIFEST, name="My Money Test", short_name="Money Test") if TEST_SITE else MANIFEST
    (OUT / "manifest.webmanifest").write_text(json.dumps(m, indent=2), encoding="utf-8")
    (OUT / "sw.js").write_text(SW_JS, encoding="utf-8")
    try:
        from PIL import Image
        src = Image.open(OUT / "icon.png").convert("RGB")
        for n in (192, 512):
            if not (OUT / f"icon-{n}.png").exists():
                src.resize((n, n), Image.LANCZOS).save(OUT / f"icon-{n}.png")
    except Exception as ex:
        print(f"icons skipped: {ex}")


VAULT = ("my-money-phone", "keys")   # the system password store (Credential Manager or Keychain) entry (service, user)


def derive_keys(password):
    """Password -> the keys the phone uses. The salt is chosen once and kept, so a phone that ticked
    'Remember on this phone' stays unlocked across the daily re-uploads."""
    import hashlib
    salt = os.urandom(16)
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ROUNDS).derive(password.encode())
    # tick sync key: fixed salt so the same password always reaches the same saved ticks
    sk = hashlib.pbkdf2_hmac("sha256", password.encode(), b"my-money-tick-sync-v1", ROUNDS)
    return {"salt": salt, "key": key, "sk": sk}


def vault_load():
    try:
        import keyring
        v = keyring.get_password(*VAULT)
        if not v: return None
        d = json.loads(v)
        return {k: base64.b64decode(d[k]) for k in ("salt", "key", "sk")}
    except Exception:
        return None


def vault_save(k):
    import keyring
    keyring.set_password(*VAULT, json.dumps({n: base64.b64encode(k[n]).decode() for n in ("salt", "key", "sk")}))


def build(keys):
    import hashlib
    html = SRC.read_text(encoding="utf-8")
    salt, key, sk, iv = keys["salt"], keys["key"], keys["sk"], os.urandom(12)
    cfg_path = HERE / "sync-config.json"
    if cfg_path.exists():
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        sync = {"url": cfg["url"], "key": cfg["key"], "k": base64.b64encode(sk).decode(),
                "id": hashlib.sha256(sk + b"|id").hexdigest()}
        html = html.replace("/*__SYNC__*/null", json.dumps(sync))
    if TEST_SITE:
        pass                                # no notification sign-up on the test site (keeps main's subscription)
    else:
      try:                                    # phone notifications: public push key (private half stays in Credential Manager)
        from push import keys as push_keys
        html = html.replace("/*__VAPID__*/null", json.dumps(push_keys()[0]))
      except Exception as ex:
        print(f"push key skipped: {ex}")
    ct = AESGCM(key).encrypt(iv, html.encode("utf-8"), None)
    e = lambda b: base64.b64encode(b).decode()
    data = json.dumps({"salt": e(salt), "iv": e(iv), "ct": e(ct), "rounds": ROUNDS})
    built = (html.split('const BUILT = "', 1)[1].split('"', 1)[0]) if 'const BUILT = "' in html else ""
    OUT.mkdir(exist_ok=True)
    (OUT / "index.html").write_text(SHELL.replace("__DATA__", data).replace("__BUILT__", built), encoding="utf-8")
    (OUT / "vercel.json").write_text(json.dumps(VERCEL_JSON, indent=2), encoding="utf-8")
    if not (OUT / "icon.png").exists():
        make_icon(OUT / "icon.png")
    write_pwa_files()
    # sanity: no readable transaction text left in the output
    assert "SALARY" not in (OUT / "index.html").read_text(encoding="utf-8").upper()
    print(f"Locked copy written to {OUT}\\index.html")


def _box(prompt):
    """Small Windows password box (dots instead of letters). The terminal's hidden prompt can miss
    keystrokes in some terminals, so this is tried first."""
    import tkinter as tk
    from tkinter import simpledialog
    root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True)
    v = simpledialog.askstring("My Money - phone password", prompt, show="•", parent=root)
    root.destroy()
    return v


def ask_password():
    try:
        pw = _box("Choose the phone password (8+ characters, longer is safer):")
        if pw is None: sys.exit("Cancelled. Nothing was built.")
        again = _box("Type the same password again:")
    except SystemExit:
        raise
    except Exception:
        pw = getpass.getpass("Choose the phone password (typing is hidden): ")
        again = None
    if not pw:
        sys.exit("No password was received. Nothing was built.")
    if len(pw) < 8:
        sys.exit("That password is shorter than 8 characters. Nothing was built.")
    if again is None:
        again = getpass.getpass("Type it again: ")
    if again != pw:
        sys.exit("The two didn't match. Nothing was built.")
    return pw


if __name__ == "__main__":
    # --test        : throwaway password from MM_PW, never saved (for checks)
    # --auto        : unattended (daily task): use the vault key, fail if there is none
    # --new-password: ask for a password and replace the vault key
    if "--test" in sys.argv:
        build(derive_keys(os.environ["MM_PW"])); sys.exit()
    keys = None if "--new-password" in sys.argv else vault_load()
    if keys is None:
        if "--auto" in sys.argv:
            sys.exit("No saved key yet: run publish-phone.bat once and type the password.")
        keys = derive_keys(ask_password())
        vault_save(keys)
        print("Key saved in the system password store (Credential Manager or Keychain) (not the password). Daily updates can now lock the app.")
    build(keys)
