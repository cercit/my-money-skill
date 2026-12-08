"""Three made-up people, for /money demo and the tests. Nothing here is real data.

    python scripts/make_demo.py priya            # build Priya's app in demo/priya/money and print where it is
    python scripts/make_demo.py arjun --out DIR

    priya   salary 60,000, rent 15,000 by UPI, one card, no loans, pauses food delivery
    arjun   salary 55,000, EMIs 16,000 + 6,000 + 3,000, four cards, borrows to clear a card bill
    meena   no salary: 20,000 to 70,000 a month from customers by UPI, mostly UPI and cash, no cards

make(person, out) writes out/statements/*.csv, out/answers.json (the interview answers) and out/expected.json
(earned, fixed, else and left over per month, worked out here from what each row is meant to be).
try_demo(person, dest) makes a fresh copy of the app in dest/money, runs the interview script and the build in it.
"""
import argparse
import csv
import json
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PEOPLE = ["priya", "arjun", "meena"]
MONTHS = ["2026-09", "2026-10", "2026-11"]


def _d(month, day):
    y, m = month.split("-")
    return f"{day:02d}/{m}/{y}"


def _rows(person, rng):
    """(month, day, account, description, amount, kind, bucket). bucket: earned | fixed | else | skip."""
    out = []
    add = lambda m, day, acct, desc, amt, kind, bucket: out.append((m, day, acct, desc, int(amt), kind, bucket))
    for m in MONTHS:
        if person == "priya":
            b, c = "Kotak-Savings", "ICICI-Card"
            add(m, 1, b, "NEFT CR ACME CORP SALARY", 60000, "credit", "earned")
            add(m, 3, b, "UPI R IYER RENT", 15000, "debit", "fixed")
            add(m, 5, c, "NETFLIX.COM", 649, "debit", "fixed")
            for day in (6, 13, 20, 27):
                add(m, day, b, "UPI SWIGGY", rng.randint(250, 600), "debit", "else")
                add(m, day + 1, c, "UBER INDIA", rng.randint(120, 400), "debit", "else")
            add(m, 15, c, "AMAZON PAY INDIA", rng.randint(800, 3000), "debit", "else")
            add(m, 18, b, "UPI SHARMA KIRANA STORE", rng.randint(900, 2500), "debit", "else")
            card_total = sum(r[4] for r in out if r[0] == m and r[2] == c)
            add(m, 25, b, "ICICI CREDIT CARD PAYMENT", card_total, "debit", "skip")
            add(m, 25, c, "PAYMENT RECEIVED THANK YOU", card_total, "credit", "skip")
        elif person == "arjun":
            b = "SBI-Savings"
            cards = ["SBI-Card", "Axis-Card", "OneCard", "Amazon-Pay-Card"]
            add(m, 1, b, "NEFT CR NOVA TECH SALARY", 55000, "credit", "earned")
            add(m, 5, b, "EMI HOUSING LOAN 1182", 16000, "debit", "fixed")
            add(m, 7, b, "EMI BIKE LOAN 2291", 6000, "debit", "fixed")
            add(m, 10, b, "EMI PHONE LOAN 7765", 3000, "debit", "fixed")
            add(m, 14, b, "AIRTEL POSTPAID", 599, "debit", "else")
            for i, c in enumerate(cards):
                add(m, 15 + i, c, "FLIPKART INTERNET", rng.randint(1500, 6000), "debit", "else")
                add(m, 20 + i, c, "ZOMATO ORDER", rng.randint(300, 900), "debit", "else")
            for c in cards:
                due = sum(r[4] for r in out if r[0] == m and r[2] == c and r[5] == "debit")
                add(m, 26, b, f"{c.upper()} CREDIT CARD PAYMENT", due, "debit", "skip")
                add(m, 26, c, "PAYMENT RECEIVED", due, "credit", "skip")
            if m == "2026-11":
                add(m, 24, b, "INSTA LOAN DISBURSAL FASTCASH", 20000, "credit", "skip")   # borrowed, not earned
        else:
            b = "Canara-Savings"
            for i, day in enumerate((2, 9, 16, 23)):
                add(m, day, b, f"UPI CR {['SHAH TEXTILES', 'R MEHTA', 'GOPAL TRADERS', 'NISHA BOUTIQUE'][i]}",
                    rng.randint(5000, 17500), "credit", "earned")
            add(m, 4, b, "ATM WDL CANARA MG ROAD", 4000, "debit", "else")
            add(m, 19, b, "ATM WDL CANARA MG ROAD", 3000, "debit", "else")
            for day in range(3, 29, 3):
                add(m, day, b, f"UPI {rng.choice(['RAVI K', 'FRESH VEG', 'MILK BOOTH', 'SURESH AUTO'])}", rng.randint(60, 900), "debit", "else")
            add(m, 12, b, "BESCOM ELECTRICITY", rng.randint(700, 1400), "debit", "else")
    return out


ANSWERS = {
    "priya": {
        "privacy_ok": True, "name": "Priya", "wants": ["stop overspending on food delivery", "save for a bike"], "goal": "safety",
        "features": {"habits": {"choice": "dont", "why": "streaks feel childish"}, "investments": {"choice": "unsure"}},
        "facts": {"salary": {"amount": 60000, "day": 1, "employer_words": ["ACME CORP"]},
                  "fixed": [{"name": "Rent", "amount": "15,000", "words": ["R IYER"]},
                            {"name": "Subscriptions", "amount": 650, "categories": ["Subscriptions & digital"]}],
                  "daily_limit": 400, "pause": {"label": "Food delivery", "payees": "SWIGGY, ZOMATO"},
                  "emergency_target": "1 lakh", "save_target": 8000},
        "accounts": [{"id": "Kotak-Savings", "kind": "bank", "reader": "csv_map"},
                     {"id": "ICICI-Card", "kind": "card", "reader": "csv_map", "last4": "4321"}],
        "start_balance": {"date": "2026-08-31", "balance": 42000},
    },
    "arjun": {
        "privacy_ok": True, "name": "Arjun", "wants": ["clear my credit cards"], "goal": "debt",
        "features": {"nudges": {"choice": "dont", "why": "skip"}},
        "facts": {"salary": {"amount": "55k", "day": 1, "employer_words": ["NOVA TECH"]},
                  "loans": [{"name": "Home loan", "emi": 16000, "emi_day": 5, "ends": "2034-03-05", "words": ["HOUSING LOAN"]},
                            {"name": "Bike loan", "emi": 6000, "emi_day": 7, "ends": "2027-06-07", "words": ["BIKE LOAN"]},
                            {"name": "Phone loan", "emi": 3000, "emi_day": 10, "ends": "2027-02-10", "words": ["PHONE LOAN"]}],
                  "cards": [{"name": n, "limit": 50000, "owed": 0} for n in ("SBI-Card", "Axis-Card", "OneCard", "Amazon-Pay-Card")],
                  "main_card": "SBI-Card", "card_cap": 8000, "daily_limit": 350},
        "accounts": [{"id": "SBI-Savings", "kind": "bank", "reader": "csv_map"}] +
                    [{"id": n, "kind": "card", "reader": "csv_map"} for n in ("SBI-Card", "Axis-Card", "OneCard", "Amazon-Pay-Card")],
        "start_balance": {"date": "2026-08-31", "balance": 8000},
    },
    "meena": {
        "privacy_ok": True, "name": "Meena", "wants": ["know where my money goes", "keep a cushion for slow months"], "goal": "overspend",
        "features": {"debt": {"choice": "dont", "why": "no loans"}, "cards": {"choice": "dont", "why": "I don't use cards"},
                     "habits": {"choice": "want"}},
        "facts": {"salary": "skip", "other_income": 40000, "daily_limit": 300, "emergency_target": 60000,
                  "loans": "skip", "cards": [{"name": "should be left out"}]},
        "accounts": [{"id": "Canara-Savings", "kind": "bank", "reader": "csv_map"}],
        "start_balance": "skip",
    },
}


def make(person, out, seed=7):
    out = Path(out)
    rng = random.Random(f"{person}-{seed}")
    rows = _rows(person, rng)
    st = out / "statements"
    st.mkdir(parents=True, exist_ok=True)
    for f in st.glob("*.csv"):
        f.unlink()
    files = {}
    for m, day, acct, desc, amt, kind, _ in rows:
        files.setdefault((acct, m), []).append((day, desc, amt, kind))
    for (acct, m), items in files.items():
        with open(st / f"{acct}_{m}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Date", "Narration", "Debit", "Credit"])
            for day, desc, amt, kind in sorted(items):
                w.writerow([_d(m, day), desc, amt if kind == "debit" else "", amt if kind == "credit" else ""])
    exp = {}
    for m in MONTHS:
        e = {k: sum(r[4] for r in rows if r[0] == m and r[6] == k) for k in ("earned", "fixed", "else")}
        e["left"] = e["earned"] - e["fixed"] - e["else"]
        exp[m] = e
    (out / "expected.json").write_text(json.dumps(exp, indent=2), encoding="utf-8")
    (out / "answers.json").write_text(json.dumps(ANSWERS[person], indent=2, ensure_ascii=False), encoding="utf-8")
    return out


COPY = ["app", "scripts", "references", "agents", "SKILL.md", "HOW-TO-USE.md", "requirements.txt"]
PERSONAL = shutil.ignore_patterns("__pycache__", "*.csv", "*.xls*", "*.pdf", "*.env", "tracker.json", "*_state.json",
                                  "inbox", "passbook_start.json", "*.log", "notes_inbox.json", "note_retags.json",
                                  "category_overrides.json", "pocket_set.json")


def _env():
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    env.pop("MONEY_PROFILE", None)
    return env


def try_demo(person, dest):
    """A fresh copy of the app in dest/money with this person's data, built. Returns that folder."""
    dest = Path(dest)
    data = make(person, dest / "data")
    skill = dest / "money"
    if skill.exists():
        shutil.rmtree(skill)
    skill.mkdir(parents=True)
    for name in COPY:
        src = ROOT / name
        if src.is_dir():
            shutil.copytree(src, skill / name, ignore=PERSONAL)
        elif src.exists():
            shutil.copy2(src, skill / name)
    shutil.copytree(data / "statements", skill / "statements")
    shutil.copy2(data / "expected.json", skill / "expected.json")
    for cmd in ([sys.executable, str(skill / "scripts" / "onboard.py"), str(data / "answers.json"), "--out", str(skill / "profile.json")],
                [sys.executable, "run.py", "--no-unlock"]):
        r = subprocess.run(cmd, cwd=skill / "app", capture_output=True, text=True, encoding="utf-8", errors="replace", env=_env())
        if r.returncode:
            raise RuntimeError(f"{person}: {' '.join(cmd[1:3])} failed\n{r.stdout}\n{r.stderr}")
    return skill


def budget_months(skill):
    """The budget the app shows, run inside that copy (so it reads that copy's profile)."""
    code = ("import csv,json,budget,money_profile as P\n"
            "tx=list(csv.DictReader(open('../output/transactions.csv',encoding='utf-8-sig')))\n"
            "cfg=P.tracker_from_profile(P.load_profile())['monthly_budget']\n"
            "print(json.dumps(budget.simulate(tx,cfg)['months']))")
    r = subprocess.run([sys.executable, "-c", code], cwd=Path(skill) / "app", capture_output=True, text=True,
                       encoding="utf-8", env=_env())
    if r.returncode:
        raise RuntimeError(r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("person", choices=PEOPLE)
    ap.add_argument("--out", default=str(ROOT / "demo"))
    a = ap.parse_args(argv)
    skill = try_demo(a.person, Path(a.out) / a.person)
    print(f"{a.person.title()}'s app: {skill / 'dashboard.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
