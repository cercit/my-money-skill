"""
Local personal-finance pipeline.

  python run.py            # unlock (asks you for passwords), parse, categorise, report
  python run.py --no-unlock

Reads   ..\\statements\\   (files named Bank_YYYY-MM[...].pdf/.xls/.xlsx/.csv)
Writes  ..\\statements\\unlocked\\   unlocked PDF copies (originals untouched)
        ..\\output\\transactions.csv     every parsed transaction with its category
        ..\\output\\monthly_summary.xlsx category x month pivot (+ transactions sheet)
        ..\\output\\report.md            short monthly report

Passwords: first tried from pipeline\\statement-passwords.env (filled in by you; each bank's
published password rule is applied to it), then asked at the prompt (hidden) for any file still
locked. Passwords are never printed or logged.
"""
import argparse, getpass, hashlib, re, sys
from pathlib import Path
import pandas as pd
from rules import all_rules, SMALL_UPI_LIMIT
from money_profile import load_profile, income_category
PROFILE = load_profile()

ROOT = Path(__file__).resolve().parent.parent
STMT = ROOT / "statements"
UNLOCKED = STMT / "unlocked"
OUT = ROOT / "output"


# ---------- 1. unlock ----------
ENV_FILE = Path(__file__).resolve().parent / "statement-passwords.env"

def is_locked(p: Path) -> bool:
    return b"/Encrypt" in p.read_bytes()

def load_env(path: Path = None) -> dict:
    """KEY=value lines from the password file. Blank values and # comments are ignored."""
    path = path or ENV_FILE
    vals = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip().strip('"').strip("'")
            if v:
                vals[k.strip().upper()] = v
    return vals

def candidates(vals: dict) -> list:
    """Passwords that each bank's published rule gives from the env values.
    Every candidate is tried on every locked file, so the order of banks doesn't matter."""
    digits = lambda k: re.sub(r"\D", "", vals.get(k, ""))
    name4 = re.sub(r"[^A-Za-z]", "", vals.get("NAME", ""))[:4].upper()
    dob, mob = digits("DOB_DDMMYYYY"), digits("MOBILE")
    hsbc, axis = digits("HSBC_CARD_LAST6"), digits("AXIS_CARD_LAST4")
    out = []
    if len(dob) == 8:
        ddmm, ddmmyy = dob[:4], dob[:4] + dob[6:]
        out.append(dob)                                   # credit reports (as forwarded)
        out += [f"{dob[:2]}-{dob[2:4]}-{dob[4:]}", f"{dob[:2]}/{dob[2:4]}/{dob[4:]}"]   # payslips: DD-MM-YYYY
        if len(name4) == 4:
            out += [name4 + ddmm, name4 + ddmmyy]         # Axis CC / Jio Payments Bank, IPPB
        if len(mob) >= 5:
            out.append(mob[-5:] + ddmmyy)                 # SBI
        if len(hsbc) >= 6:
            out += [ddmmyy + hsbc[-6:], dob + hsbc[-6:]]  # HSBC CC (email says DDMMYY; DDMMYYYY also tried)
    for last4 in (axis, digits("HDFC_CARD_LAST4")):
        if len(name4) == 4 and len(last4) >= 4:
            out.append(name4 + last4[-4:])                # Axis CC option 2 / HDFC CC
    out += [v for k, v in vals.items() if k.startswith("EXTRA_PASSWORD")]
    # plain per-source passwords, e.g. PAYSLIP=... or ANYTHING_PASSWORD=...
    out += [v for k, v in vals.items() if k in ("PAYSLIP",) or k.endswith("_PASSWORD")]
    return list(dict.fromkeys(out))

RENT_CAT, CASH_CAT = "Rent", "Cash (household)"

def split_rent(df):
    """Rent is paid in cash, so the first rent_monthly (tracker.json, default 13,000) of each month's cash
    withdrawals is 'Rent' and the rest stays 'Cash (household)'. A withdrawal that crosses the line is split into
    two rows. Older re-tags to the old combined category count as household cash."""
    import json
    try:
        rent = float(json.loads((Path(__file__).resolve().parent / "tracker.json").read_text(encoding="utf-8")).get("rent_monthly", 13000))
    except Exception:
        rent = 13000.0
    df.loc[df.category == "Cash (rent + household)", "category"] = CASH_CAT
    cash = df[(df.category == CASH_CAT) & (df.kind == "debit")].sort_values(["date", "amount"])
    extra = []
    for _, idx in cash.groupby(cash.date.dt.strftime("%Y-%m")).groups.items():
        left = rent
        for i in sorted(idx, key=lambda i: (df.at[i, "date"], -df.at[i, "amount"])):
            if left <= 0:
                break
            amt = float(df.at[i, "amount"])
            if amt <= left:
                df.at[i, "category"] = RENT_CAT
                left -= amt
            else:
                row = df.loc[i].copy()
                row["amount"], row["category"] = round(left, 2), RENT_CAT
                row["note"] = "rent part of this cash withdrawal"
                df.at[i, "amount"] = round(amt - left, 2)
                extra.append(row)
                left = 0
    if extra:
        df = pd.concat([df, pd.DataFrame(extra)], ignore_index=True)
    return df


class Unreadable(Exception):
    """The file is damaged or not a normal PDF; no password will open it."""

def try_unlock(src: Path, dest: Path, pw: str) -> bool:
    import pikepdf
    try:
        with pikepdf.open(src, password=pw) as pdf:
            pdf.save(dest)   # saved without encryption
        return True
    except pikepdf.PasswordError:
        return False
    except Exception as e:
        dest.unlink(missing_ok=True)   # never leave a half-written copy that looks "done"
        raise Unreadable(type(e).__name__) from None

def env_check(vals: dict) -> str:
    """Which fields of the password file are usable. Never prints the values."""
    n = lambda k: len(re.sub(r"\D", "", vals.get(k, "")))
    name_ok = len(re.sub(r"[^A-Za-z]", "", vals.get("NAME", ""))) >= 4
    return ("Password file check: "
            f"NAME {'ok' if name_ok else 'MISSING'}, "
            f"DOB_DDMMYYYY {'ok' if n('DOB_DDMMYYYY') == 8 else 'NOT 8 DIGITS'}, "
            f"HSBC_CARD_LAST6 {'ok' if n('HSBC_CARD_LAST6') >= 6 else 'missing'}")

def unlock_all(interactive=True):
    UNLOCKED.mkdir(exist_ok=True)
    vals = load_env()
    print(env_check(vals) if ENV_FILE.exists() else f"No {ENV_FILE.name} found; you'll be asked for each password.")
    skip = {s.strip().lower() for s in vals.get("SKIP_FILES", "").split(",") if s.strip()}
    locked = [p for p in sorted(STMT.glob("*.pdf")) if is_locked(p)]
    skipped = [p for p in locked if p.name.split("_")[0].lower() in skip]
    todo = [p for p in locked if p not in skipped and not (UNLOCKED / p.name.replace("_LOCKED", "")).exists()]
    if skipped:
        print(f"Leaving {len(skipped)} file(s) locked (SKIP_FILES in {ENV_FILE.name}).")
    if not todo:
        print("No new locked PDFs to unlock.")
        return
    auto = candidates(vals)
    print(f"{len(todo)} locked PDF(s)." + (f" Trying {ENV_FILE.name} first." if auto else ""))
    cache, asked = {}, False  # cache: bank -> password that worked; memory only, this run only
    for p in todo:
        bank = p.name.split("_")[0]
        dest = UNLOCKED / p.name.replace("_LOCKED", "")
        tries = ([cache[bank]] if bank in cache else []) + [c for c in auto if c != cache.get(bank)]
        try:
            pw_ok = next((pw for pw in tries if try_unlock(p, dest, pw)), None)
            if pw_ok is None and not interactive:
                print(f"  {p.name}: no saved password worked, left locked (unattended run)")
            elif pw_ok is None:
                if not asked:
                    print("  Type the password for each file below (hidden). Press Enter on an empty line to skip a file.")
                    asked = True
                while True:
                    pw = getpass.getpass(f"  Password for {p.name}: ")
                    if not pw:
                        print("    skipped"); break
                    if try_unlock(p, dest, pw):
                        pw_ok = pw; break
                    print("    wrong password, try again (Enter to skip)")
        except Unreadable as e:
            print(f"  {p.name}: could not read this file ({e}), skipped")
            continue
        if pw_ok is not None:
            cache[bank] = pw_ok
            print(f"  unlocked -> statements\\unlocked\\{dest.name}")
    cache.clear(); auto.clear()
    left = [p.name for p in todo if not (UNLOCKED / p.name.replace("_LOCKED", "")).exists()]
    print(f"\nUnlocked {len(todo) - len(left)} of {len(todo)} file(s)."
          + (f" Still locked: {', '.join(left)}" if left else ""))


# ---------- 2. parsers ----------
def tx(date, desc, amount, source, kind="debit"):
    # ISO dates (2026-09-12) must not be read day-first, or 12 Sep becomes 9 Dec
    iso = isinstance(date, str) and re.match(r"^\d{4}-\d{2}-\d{2}", date.strip())
    return dict(date=pd.to_datetime(date, format="ISO8601" if iso else None, dayfirst=not iso, errors="coerce"),
                description=str(desc).strip(), amount=float(amount), source=source, kind=kind)

def parse_hdfc_xls(p: Path):
    raw = pd.read_excel(p, header=None)
    rows = []
    for _, r in raw.iterrows():
        d = str(r[0]).strip()
        if not re.fullmatch(r"\d{2}/\d{2}/\d{2,4}", d):
            continue
        wd = pd.to_numeric(r[4], errors="coerce"); dep = pd.to_numeric(r[5], errors="coerce")
        if pd.notna(wd) and wd > 0: rows.append(tx(d, r[1], wd, "HDFC-Savings"))
        if pd.notna(dep) and dep > 0: rows.append(tx(d, r[1], dep, "HDFC-Savings", "credit"))
    return rows

AMT = r"₹\s?([\d,]+(?:\.\d+)?)"
def parse_slice_pdf(p: Path):
    import pdfplumber
    rows, pending = [], None
    with pdfplumber.open(p) as pdf:
        lines = [l for pg in pdf.pages for l in (pg.extract_text() or "").splitlines()]
    for l in lines:
        m = re.match(r"^(.+?)\s+" + AMT + r"$", l.strip())
        if m and not re.match(r"(Spends|Refunds|Interest|Surcharge|Total|Min)", m.group(1)):
            pending = (m.group(1), float(m.group(2).replace(",", "")))
            continue
        d = re.match(r"^(\d{1,2} \w{3} '\d{2})\s*•", l.strip())
        if d and pending:
            rows.append(tx(d.group(1).replace("'", "20"), pending[0], pending[1], "Slice-Card"))
            pending = None
    return rows

def parse_hsbc_pdf(p: Path):
    """HSBC card: lines 'DDMON DETAILS AMOUNT [CR]'. An instalment line is followed by
    '6TH OF 24 INSTALLMENTS PRINCIPAL/INTEREST'. Each EMI appears twice (CR on the loan side,
    debit on the purchase side), so only the debit counts as money spent; ADJUSTMENT pairs cancel and are dropped."""
    import pdfplumber
    months = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
    with pdfplumber.open(p) as pdf:
        lines = [l.strip() for pg in pdf.pages for l in (pg.extract_text() or "").splitlines()]
    end = next((m for m in (re.search(r"To \d{2} ([A-Z]{3}) (\d{4})", l) for l in lines) if m), None)
    if not end:
        return []
    end_mon, end_year = months.index(end.group(1)), int(end.group(2))
    rows = []
    for i, l in enumerate(lines):
        m = re.match(r"^(\d{2})([A-Z]{3}) (.+?) ([\d,]+\.\d{2})( CR)?$", l)
        if not m or m.group(2) not in months:
            continue
        desc = m.group(3)
        if i + 1 < len(lines) and "INSTALLMENTS" in lines[i + 1]:
            desc += " " + lines[i + 1]
        if "ADJUSTMENT" in desc or "OUTSTANDING" in desc:
            continue
        mon = months.index(m.group(2))
        year = end_year - (1 if mon > end_mon else 0)
        kind = "credit" if m.group(5) else "debit"
        rows.append(tx(f"{m.group(1)} {m.group(2).title()} {year}", desc, m.group(4).replace(",", ""), "HSBC-Card", kind))
    return rows

def parse_amex_pdf(p: Path):
    """AMEX card: lines 'October 5 MERCHANT CITY [foreign amt] 20,354.00'; a credit has 'CR' at the
    end of the next line. Year comes from 'Statement Period From <Mon> <d> to <Mon> <d>, <yyyy>'.
    Instalment principal + finance charges + GST lines are kept (they are what the bill really charged)."""
    import pdfplumber
    months = ["January", "February", "March", "April", "May", "June", "July", "August",
              "September", "October", "November", "December"]
    with pdfplumber.open(p) as pdf:
        lines = [l.strip() for pg in pdf.pages for l in (pg.extract_text() or "").splitlines()]
    end = next((m for m in (re.search(r"Statement Period From \w+ \d+ to (\w+) \d+, (\d{4})", l) for l in lines) if m), None)
    if not end or end.group(1) not in months:
        return []
    end_mon, end_year = months.index(end.group(1)), int(end.group(2))
    rows = []
    for i, l in enumerate(lines):
        m = re.match(r"^(" + "|".join(months) + r") (\d{1,2}) (.+?) ([\d,]+\.\d{2})$", l)
        if not m:
            continue
        mon = months.index(m.group(1))
        year = end_year - (1 if mon > end_mon else 0)
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        kind = "credit" if nxt.endswith(" CR") or nxt == "CR" else "debit"
        rows.append(tx(f"{int(m.group(2)):02d} {m.group(1)[:3]} {year}", m.group(3),
                       m.group(4).replace(",", ""), "AMEX-Card", kind))
    return rows

def parse_hdfccc_pdf(p: Path):
    """HDFC credit card (Millennia): lines 'DD/MM/YYYY| HH:MM DESC (Ref# ...) [+] C 1,234.00 l'.
    The 'C' is how the rupee sign extracts; a '+' before it marks a payment/credit."""
    import pdfplumber
    with pdfplumber.open(p) as pdf:
        lines = [l.strip() for pg in pdf.pages for l in (pg.extract_text() or "").splitlines()]
    rows = []
    for l in lines:
        m = re.match(r"^(\d{2}/\d{2}/\d{4})\| \d{2}:\d{2} (.+?)(?: \(Ref# [^)]*\))? (\+ )?C ?([\d,]+\.\d{2})", l)
        if m:
            kind = "credit" if m.group(3) else "debit"
            rows.append(tx(m.group(1), m.group(2), m.group(4).replace(",", ""), "HDFC-Card", kind))
    return rows

def parse_generic_pdf(p: Path, source):
    """Best-effort for other bank/card PDFs: lines that start with a date and end with an amount."""
    import pdfplumber
    rows = []
    date_re = r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{1,2} \w{3},? \d{2,4}|\d{1,2}-\w{3}-\d{2,4})"
    with pdfplumber.open(p) as pdf:
        for pg in pdf.pages:
            for l in (pg.extract_text() or "").splitlines():
                m = re.match(date_re + r"\s+(.+?)\s+([\d,]+\.\d{2})\s*(Cr|CR|Dr|DR)?\b", l.strip())
                if m:
                    kind = "credit" if (m.group(4) or "").upper() == "CR" else "debit"
                    rows.append(tx(m.group(1), m.group(2), m.group(3).replace(",", ""), source, kind))
    return rows

def parse_csv_or_xlsx(p: Path, source):
    """Bank-app exports: needs columns that look like Date / Description / Debit / Credit (or Amount)."""
    df = pd.read_csv(p) if p.suffix.lower() == ".csv" else pd.read_excel(p)
    cols = {c.lower(): c for c in df.columns.astype(str)}
    pick = lambda *ks: next((cols[c] for c in cols for k in ks if k in c), None)
    dc, nc = pick("date"), pick("narration", "description", "particular", "details", "remarks")
    wc, cc, ac = pick("debit", "withdrawal"), pick("credit", "deposit"), pick("amount")
    if not (dc and nc and (wc or ac)):
        print(f"  ! {p.name}: couldn't find date/description/amount columns, skipped"); return []
    rows = []
    for _, r in df.iterrows():
        if wc and pd.notna(pd.to_numeric(r[wc], errors="coerce")) and float(pd.to_numeric(r[wc], errors="coerce")) > 0:
            rows.append(tx(r[dc], r[nc], pd.to_numeric(r[wc], errors="coerce"), source))
        elif cc and pd.notna(pd.to_numeric(r[cc], errors="coerce")) and float(pd.to_numeric(r[cc], errors="coerce")) > 0:
            rows.append(tx(r[dc], r[nc], pd.to_numeric(r[cc], errors="coerce"), source, "credit"))
        elif ac and not wc:
            a = pd.to_numeric(r[ac], errors="coerce")
            if pd.notna(a) and a != 0: rows.append(tx(r[dc], r[nc], abs(a), source, "debit" if a < 0 else "credit"))
    return rows

def parse_all():
    rows, skipped = [], []
    files = [p for p in sorted(STMT.iterdir()) if p.is_file()]
    seen = set()  # byte-identical copies (e.g. HSBC_card_* vs HSBCCC_*) would otherwise double-count
    for p in files:
        name, suf = p.name, p.suffix.lower()
        digest = hashlib.sha1(p.read_bytes()).hexdigest()
        if digest in seen:
            print(f"  {name}: same file as one already read, skipped"); continue
        if name.lower().startswith(("creditreport", "slicesavingsstmt", "payslip_", "cdsl-cas")):   # payslips, CDSL investment statement: read separately, not spending
            continue  # credit reports hold no spending; slice savings comes from the slice-Savings export
        source = name.split("_")[0]
        if suf == ".pdf":
            if is_locked(p):
                u = UNLOCKED / name.replace("_LOCKED", "")
                if not u.exists(): skipped.append(name); continue
                p = u
            if source.lower().startswith("slice"):
                r = parse_slice_pdf(p)
            elif source.upper().startswith("HSBC"):
                r = parse_hsbc_pdf(p)
            elif source.upper().startswith("AMEX"):
                r = parse_amex_pdf(p)
            elif source.upper().startswith("HDFCCC"):
                r = parse_hdfccc_pdf(p)
            else:
                r = parse_generic_pdf(p, source)
        elif suf in (".xls", ".xlsx") and source.upper().startswith("HDFC"):
            r = parse_hdfc_xls(p)
        elif suf in (".xls", ".xlsx", ".csv"):
            r = parse_csv_or_xlsx(p, source)
        else:
            continue
        print(f"  {name}: {len(r)} transactions")
        seen.add(digest)  # only files actually read count; a skipped locked copy must not hide its twin
        if not r and suf == ".pdf": skipped.append(name + " (format not recognised)")
        rows += r
    df = pd.DataFrame(rows).dropna(subset=["date"]).drop_duplicates()
    df = add_alerts(df)
    return df, skipped


ALERTS = Path(__file__).resolve().parent / "alerts.csv"


def add_alerts(df):
    """Bank/card alert emails (written by the daily task) fill the gap after each account's last statement.
    An alert is dropped once a statement for that account covers its date, so nothing is counted twice."""
    if not ALERTS.exists():
        return df
    a = pd.read_csv(ALERTS, dtype=str).fillna("")
    if a.empty:
        return df
    last = df.groupby("source")["date"].max().to_dict()
    keep = []
    for r in a.itertuples():
        d = pd.to_datetime(r.date, format="%Y-%m-%d", errors="coerce")
        if pd.isna(d) or (r.source in last and d <= last[r.source]):
            continue
        keep.append(tx(r.date, f"{r.description} [alert]", float(r.amount), r.source, r.kind or "debit"))
    if keep:
        print(f"  alerts.csv: {len(keep)} transactions newer than the statements")
        df = pd.concat([df, pd.DataFrame(keep)], ignore_index=True)
    return df


# ---------- 3. categorise ----------
def categorise(desc, amount, kind, profile=None):
    p = profile if profile is not None else PROFILE
    if kind == "credit":
        return income_category(desc, amount, p)
    u = desc.upper()
    for cat, pat in all_rules(p):
        if re.search(pat, u): return cat
    if u.startswith("UPI"):
        return f"Small UPI (≤₹{SMALL_UPI_LIMIT})" if amount <= SMALL_UPI_LIMIT else "UPI to people/shops"
    return "Other"


RIDES = Path(__file__).resolve().parent / "ride_receipts.csv"

def tag_rides(df):
    """Bike-taxi drivers are paid by UPI to their own names, so those payments look like 'UPI to people'.
    ride_receipts.csv (from the Uber/Rapido receipt emails) lists date + fare. A same-day UPI payment
    between the fare and fare + 15 (the user rounds up as a tip: 47 -> 50) is re-tagged as Travel."""
    import math
    df["note"] = ""
    if not RIDES.exists():
        return df
    rides = pd.read_csv(RIDES)
    day = df.date.dt.strftime("%Y-%m-%d")
    ok = df.source.isin(["HDFC-Savings", "slice-Savings"]) & (df.kind == "debit") & df.description.str.startswith("UPI-") \
         & df.category.isin([f"Small UPI (≤₹{SMALL_UPI_LIMIT})", "UPI to people/shops", "Other"])
    used = set()
    for r in rides.itertuples():
        c = df[ok & (day == r.date) & (df.amount >= math.floor(r.fare)) & (df.amount <= r.fare + 15) & ~df.index.isin(used)]
        if len(c):
            i = (c.amount - r.fare).idxmin(); used.add(i)
            df.at[i, "category"] = "Travel / commute"
            df.at[i, "note"] = f"{r.app} ride {r.time}, fare {r.fare:.2f}, tip {df.at[i, 'amount'] - r.fare:.2f}"
    print(f"Ride receipts: {len(used)} of {len(rides)} matched to UPI payments and tagged Travel")
    return df


# ---------- 4. report ----------
SALARY_NEXT_MONTH_FROM_DAY = 25   # a salary credit on/after this day belongs to the next month
def report(df, skipped):
    OUT.mkdir(exist_ok=True)
    df["category"] = [categorise(d, a, k) for d, a, k in zip(df.description, df.amount, df.kind)]
    df = tag_rides(df.reset_index(drop=True))
    import overrides; df = overrides.apply(df)   # the user's re-tags from the app win over the rules
    df = split_rent(df)                         # rent share of the cash withdrawals -> 'Rent'
    df["month"] = df.date.dt.strftime("%Y-%m")
    # Salary paid at month end is next month's pay (31 Oct credit = November salary), so it counts there.
    late_pay = (df.category == "Income: salary") & (df.date.dt.day >= SALARY_NEXT_MONTH_FROM_DAY)
    df.loc[late_pay, "month"] = (df.loc[late_pay, "date"] + pd.offsets.MonthBegin(1)).dt.strftime("%Y-%m")
    df = df.sort_values("date")
    df.to_csv(OUT / "transactions.csv", index=False, encoding="utf-8-sig")

    spend = df[df.kind == "debit"]
    # Card bill payments from the bank double-count card spends you've itemised; keep them visible but separate
    pivot = spend.pivot_table(index="category", columns="month", values="amount", aggfunc="sum", fill_value=0).round(0)
    pivot["Total"] = pivot.sum(axis=1)
    pivot = pivot.sort_values("Total", ascending=False)
    income = df[df.kind == "credit"].pivot_table(index="category", columns="month", values="amount", aggfunc="sum", fill_value=0).round(0)

    from cashflow import cashflow_rows, COLUMNS
    cf = pd.DataFrame(cashflow_rows(df.to_dict("records")))
    cf = cf[[k for k, _ in COLUMNS]].rename(columns=dict(COLUMNS))
    with pd.ExcelWriter(OUT / "monthly_summary.xlsx", engine="openpyxl") as xw:
        cf.to_excel(xw, sheet_name="Cash flow", index=False)
        ws = xw.sheets["Cash flow"]
        from openpyxl.styles import Alignment, Font
        for c in ws[1]:
            ws.column_dimensions[c.column_letter].width = 15
            c.alignment = Alignment(wrap_text=True, vertical="top"); c.font = Font(bold=True)
        ws.freeze_panes = "B2"
        for row in ws.iter_rows(min_row=2, min_col=2):
            for c in row:
                c.number_format = '0.0"%";[Red]-0.0"%"' if ws.cell(1, c.column).value == "Saved % of earnings" else '#,##0;[Red]-#,##0'
        from cashflow import weekly_rows, WEEK_COLUMNS
        import json as _j
        allow = _j.loads((ROOT / "pipeline" / "tracker.json").read_text(encoding="utf-8")).get("weekly_spend_allowance", 1600)
        wk = pd.DataFrame(weekly_rows(df.to_dict("records"), allow))
        wk = wk[[k for k, _ in WEEK_COLUMNS]].rename(columns=dict(WEEK_COLUMNS)).iloc[::-1]   # newest week first
        wk.to_excel(xw, sheet_name="Weekly", index=False)
        ws = xw.sheets["Weekly"]
        for c in ws[1]:
            ws.column_dimensions[c.column_letter].width = 16
            c.alignment = Alignment(wrap_text=True, vertical="top"); c.font = Font(bold=True)
        ws.column_dimensions["B"].width = 20; ws.column_dimensions["I"].width = 26
        ws.freeze_panes = "C2"
        for row in ws.iter_rows(min_row=2, min_col=3, max_col=8):
            for c in row:
                c.number_format = '#,##0;[Red]-#,##0'
        pivot.to_excel(xw, sheet_name="Spending by category")
        income.to_excel(xw, sheet_name="Money in")
        df.to_excel(xw, sheet_name="Transactions", index=False)
        df[df.category == "Other"].to_excel(xw, sheet_name="Uncategorised", index=False)

    fmt = lambda v: f"₹{v:,.0f}"
    lines = ["# Monthly spending report", "",
             f"_Generated from {df.source.nunique()} source(s): {', '.join(sorted(df.source.unique()))}. "
             f"{len(df)} transactions, {df.date.min():%d %b %Y} to {df.date.max():%d %b %Y}._", "",
             "Note: if a card statement is included, its spends also appear in the bank's card-bill payment line. "
             "Read 'Card bill payments' as money moved, not extra spending.", "",
             "## Spending by category", "", pivot.map(fmt).to_markdown() if hasattr(pivot, "map") else pivot.to_markdown(), "",
             "## Money in", "", income.map(fmt).to_markdown() if hasattr(income, "map") else income.to_markdown(), ""]
    other = df[(df.category == "Other") & (df.kind == "debit")]
    if len(other):
        lines += ["## Uncategorised (add a rule in rules.py)", "",
                  f"{len(other)} transactions, {fmt(other.amount.sum())}. Biggest:", ""]
        for _, r in other.nlargest(10, "amount").iterrows():
            lines.append(f"- {r.date:%d %b} {r.source}: {r.description[:60]} — {fmt(r.amount)}")
        lines.append("")
    if skipped:
        lines += ["## Not read", ""] + [f"- {s}" for s in skipped] + [""]
    (OUT / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"\nWrote output\\transactions.csv, output\\monthly_summary.xlsx, output\\report.md")
    if skipped: print("Not read (still locked or unknown format): " + ", ".join(skipped))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-unlock", action="store_true", help="skip the password step")
    ap.add_argument("--unattended", action="store_true", help="unlock with saved passwords only, never ask (5:45 AM job)")
    a = ap.parse_args()
    if not a.no_unlock: unlock_all(interactive=not a.unattended)
    print("Parsing statements...")
    df, skipped = parse_all()
    if df.empty: sys.exit("No transactions found.")
    report(df, skipped)
    try:
        import build_dashboard; build_dashboard.build()
    except Exception as e:
        print(f"Dashboard not rebuilt: {e}")
