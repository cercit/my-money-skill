"""5:45 AM job (Windows Task Scheduler): download new statement PDFs from Gmail into the statements folder.

Only these senders, only PDF attachments. Uses IMAP with a Gmail *app password* kept in Windows
Credential Manager (set once with setup-gmail-fetch.bat). Claude never sees it.
After this, fetch-statements.bat runs `run.py --unattended`, which unlocks with the saved password file
(no prompts) and rebuilds. The 6 AM Claude task then publishes.

  python fetch_statements.py          fetch new statements
  python fetch_statements.py --setup  save the Gmail app password (box) and test the login
"""
import csv, email, email.header, hashlib, html, imaplib, json, re, sys
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
STMT = HERE.parent / "statements"
STATE = HERE / "fetch_state.json"
LOG = HERE / "auto-update.log"
GMAIL = __import__("money_profile").load_profile()["email"]
VAULT = ("my-money-gmail", GMAIL)

# file prefix run.py understands  <-  statement sender
SENDERS = {
    "HSBCCC": "creditcardstatement@mail.hsbc.bank.in",
    "SliceCC": "noreply@slice.bank.in",
    "AxisCC": "cc.statements@axis.bank.in",
    "SBI": "cbssbi.cas@alerts.sbi.bank.in",
    "IPPB": "estatement@ippbonline.co.in",
    "JioPaymentsBank": "estatements@jiopayments.bank.in",
    "CDSL-CAS": "ecas@cdslstatement.com",      # monthly statement of every mutual fund and share (locked with the PAN)
}
NEW_SENDERS = {"CDSL-CAS"}       # added later: their first run looks back BACKFILL_DAYS
BACKFILL_DAYS = 120
MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}

# ---- investment alert mails: the text is read into invest_alerts.csv (no attachment, no password) ----
ALERTS = HERE / "invest_alerts.csv"
ALERT_COLS = ["date", "kind", "name", "amount", "units", "nav", "ref"]
ALERT_MAILS = [                  # (sender, words in the subject, reader)
    ("noreply@groww.in", "Units allocated", "sip"),
    ("services@cdslindia.co.in", "Transactions In Your Demat Account", "demat"),
    ("donotreply@camsnps.com", "Contribution Confirmation", "nps"),
]
IST = timezone(timedelta(hours=5, minutes=30))
_num = lambda s: float(str(s).replace(",", ""))
_N = r"([\d,]+(?:\.\d+)?)"


def body_text(msg):
    """All readable text of a mail as one line (tags, table bars and extra spaces removed)."""
    parts = []
    for part in msg.walk():
        if part.get_content_maintype() != "text":
            continue
        raw = part.get_payload(decode=True) or b""
        txt = raw.decode(part.get_content_charset() or "utf-8", errors="replace")
        if part.get_content_subtype() == "html":
            txt = re.sub(r"(?is)<(script|style).*?</\1>", " ", txt)
            txt = re.sub(r"(?s)<[^>]+>", " ", txt)
        parts.append(html.unescape(txt))
    return re.sub(r"[\s|*]+", " ", " ".join(parts)).strip()


def read_alert(kind, text, when):
    """One mail's text -> rows for invest_alerts.csv. Returns [] if the mail does not look as expected."""
    rows = []
    if kind == "sip":
        pat = (r"SCHEME NAME\s+(.+?)\s+SIP AMOUNT\s+(?:₹|Rs\.?|INR)?\s*" + _N + r"\s+UNITS ALLOCATED\s+" + _N
               + r"\s+NAV\s+" + _N + r"\s+ORDER ID\s+(\w+)")
        for m in re.finditer(pat, text, re.I):
            rows.append({"date": f"{when:%Y-%m-%d}", "kind": "sip", "name": m.group(1).strip(), "amount": _num(m.group(2)),
                         "units": _num(m.group(3)), "nav": _num(m.group(4)), "ref": m.group(5)})
    elif kind == "demat":
        tail = text.split("Date and Time", 1)[-1]
        pat = r"\b\d{1,3}\s+(.+?)\s+(IN[A-Z0-9]{10})\s+" + _N + r"\s+(Debit|Credit)\s+(\d\d)/(\d\d)/(\d{4})\s+([\d:]+)"
        for m in re.finditer(pat, tail):
            name, isin, qty, side, d, mo, y, t = m.groups()
            rows.append({"date": f"{y}-{mo}-{d}", "kind": "demat-" + side.lower(), "name": name.replace("#", " - ").strip(" -"),
                         "amount": "", "units": _num(qty), "nav": "", "ref": f"{isin}|{y}-{mo}-{d} {t}|{qty}"})
    elif kind == "nps":
        m = re.search(r"contribution of Rs\.?\s*" + _N + r"\s+for\s+T(\d)\s+account.*?NAV of (\d\d)/(\d\d)/(\d{4})", text, re.I)
        if m:
            amt, tier, d, mo, y = m.groups()
            rows.append({"date": f"{y}-{mo}-{d}", "kind": "nps", "name": f"NPS Tier {tier}", "amount": _num(amt),
                         "units": "", "nav": "", "ref": f"nps|{y}-{mo}-{d}|T{tier}|{amt}"})
    return rows


def fetch_alerts(m, state, since):
    """Read new investment alert mails into invest_alerts.csv. Returns how many rows were added."""
    seen = set(state.get("alert_seen", []))
    start = since if state.get("alerts_started") else date.today() - timedelta(days=BACKFILL_DAYS)
    old = []
    if ALERTS.exists():
        with open(ALERTS, encoding="utf-8-sig", newline="") as f:
            old = list(csv.DictReader(f))
    have, new = {r["ref"] for r in old}, []
    for sender, subject, kind in ALERT_MAILS:
        typ, data = m.search(None, f'(FROM "{sender}" SUBJECT "{subject}" SINCE {start.strftime("%d-%b-%Y")})')
        for num in (data[0].split() if typ == "OK" else []):
            typ, msg_data = m.fetch(num, "(BODY.PEEK[])")
            msg = email.message_from_bytes(msg_data[0][1])
            mid = msg.get("Message-ID", "") or f"{kind}-{num.decode()}"
            if mid in seen:
                continue
            when = parsedate_to_datetime(msg["Date"]) if msg["Date"] else datetime.now()
            if when.tzinfo:
                when = when.astimezone(IST)
            for row in read_alert(kind, body_text(msg), when):
                if row["ref"] not in have:
                    have.add(row["ref"]); new.append(row)
            seen.add(mid)
    if new or not ALERTS.exists():
        rows = sorted(old + new, key=lambda r: r["date"])
        with open(ALERTS, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=ALERT_COLS)
            w.writeheader(); w.writerows(rows)
    state["alert_seen"] = sorted(seen)[-800:]
    state["alerts_started"] = True
    return len(new)


def is_encrypted(data: bytes) -> bool:
    return b"/Encrypt" in data[:200000] or b"/Encrypt" in data[-200000:]


def setup():
    import keyring, tkinter as tk
    from tkinter import simpledialog
    root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True)
    pw = simpledialog.askstring("My Money - Gmail app password",
                                "Paste the 16-letter Gmail app password\n(from myaccount.google.com/apppasswords):",
                                show="•", parent=root)
    root.destroy()
    if not pw:
        sys.exit("Cancelled. Nothing saved.")
    pw = pw.replace(" ", "")
    m = imaplib.IMAP4_SSL("imap.gmail.com")
    try:
        m.login(GMAIL, pw)
    except imaplib.IMAP4.error:
        sys.exit("Gmail refused that app password. Nothing saved. Check it and run setup again.")
    m.logout()
    keyring.set_password(*VAULT, pw)
    print("Gmail login works. App password saved in the system password store (Credential Manager or Keychain).")


def all_mail(m):
    """The 'All Mail' folder's name depends on the account language ([Gmail] vs [Google Mail]); find it by its flag."""
    typ, boxes = m.list()
    for b in boxes or []:
        line = b.decode(errors="ignore")
        if r"\All" in line:
            name = line.rsplit(' "/" ', 1)[-1].strip()
            return name if name.startswith('"') else f'"{name}"'
    return "INBOX"


def log(line):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line)


def fetch():
    import keyring
    pw = keyring.get_password(*VAULT)
    if not pw:
        sys.exit("No Gmail app password saved yet: run setup-gmail-fetch.bat once.")
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"since": "2026-11-01", "seen": []}
    since = date.fromisoformat(state["since"]) - timedelta(days=2)
    seen = set(state.get("seen", []))
    have = {hashlib.sha1(p.read_bytes()).hexdigest() for p in STMT.glob("*.pdf")}

    m = imaplib.IMAP4_SSL("imap.gmail.com")
    m.login(GMAIL, pw)
    box = all_mail(m)
    typ, _ = m.select(box, readonly=True)                  # read-only: nothing is marked, moved or deleted
    if typ != "OK":
        raise RuntimeError(f"could not open mailbox {box}")
    saved = []
    done = set(state.get("done") or [p for p in SENDERS if p not in NEW_SENDERS])
    for prefix, sender in SENDERS.items():
        start = since if prefix in done else date.today() - timedelta(days=BACKFILL_DAYS)
        done.add(prefix)
        typ, data = m.search(None, f'(FROM "{sender}" SINCE {start.strftime("%d-%b-%Y")})')
        for num in (data[0].split() if typ == "OK" else []):
            typ, msg_data = m.fetch(num, "(BODY.PEEK[])")
            msg = email.message_from_bytes(msg_data[0][1])
            mid = msg.get("Message-ID", "") or f"{prefix}-{num.decode()}"
            if mid in seen:
                continue
            when = parsedate_to_datetime(msg["Date"]) if msg["Date"] else datetime.now()
            subj = str(email.header.make_header(email.header.decode_header(msg.get("Subject", "")))).lower()
            pre = prefix
            if prefix == "SliceCC" and "credit card" not in subj:
                pre = "SliceSavingsStmt"     # slice also mails the savings-account statement; kept, not parsed
            pdfs = [part for part in msg.walk()
                    if (part.get_filename() or "").lower().endswith(".pdf") or part.get_content_type() == "application/pdf"]
            for i, part in enumerate(pdfs):
                blob = part.get_payload(decode=True) or b""
                h = hashlib.sha1(blob).hexdigest()
                if not blob or h in have:
                    continue
                stamp = f"{when:%Y-%m}"
                cas = re.search(r"for-([a-z]{3})(\d{4})", subj) if prefix == "CDSL-CAS" else None
                if cas and cas.group(1) in MONTHS:            # name it by the statement's month, not the day the mail came
                    stamp = f"{cas.group(2)}-{MONTHS[cas.group(1)]:02d}"
                name = f"{pre}_{stamp}" + (f"-{i+1}" if i else "") + ("_LOCKED" if is_encrypted(blob) else "") + ".pdf"
                n = 2
                while (STMT / name).exists():                 # never overwrite an existing statement
                    name = re.sub(r"(_LOCKED)?\.pdf$", f"-v{n}\\1.pdf", name); n += 1
                (STMT / name).write_bytes(blob)
                have.add(h); saved.append(name)
            seen.add(mid)
    try:                                                    # investment alerts never stop the statement fetch
        alert_note = f"  invest alerts: {fetch_alerts(m, state, since)} new"
    except Exception as e:
        alert_note = f"  invest alerts: FAILED ({type(e).__name__}: {str(e)[:80]})"
    m.logout()
    state["since"] = date.today().isoformat()
    state["seen"] = sorted(seen)[-500:]
    state["done"] = sorted(done)
    STATE.write_text(json.dumps(state, indent=1), encoding="utf-8")
    line = f"{datetime.now():%Y-%m-%d %H:%M}  fetch: {len(saved)} new statement(s)" + (f" ({', '.join(saved)})" if saved else "") + alert_note
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line)


if __name__ == "__main__":
    if "--setup" in sys.argv:
        setup()
    else:
        try:
            fetch()
        except Exception as e:                              # the 6 AM summary reads this line
            log(f"{datetime.now():%Y-%m-%d %H:%M}  fetch: FAILED ({type(e).__name__}: {str(e)[:150]})")
            sys.exit(1)
