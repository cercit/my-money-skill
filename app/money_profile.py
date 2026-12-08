"""Everything personal lives in profile.json (written by the /money setup interview). This module reads it
and turns it into the tracker the rest of the app already understands.

    load_profile(path)          -> dict, every missing key filled with a default
    tracker_from_profile(p)     -> the tracker.json shape (loans, cards, monthly_budget, routines, ...)
    income_category(desc, amt, p), pause_rule(p), emi_seen(row, loans), feature_on(p, name)

profile.json sits next to the app folder by default; set MONEY_PROFILE to point somewhere else.
"""
import copy
import json
import os
import re
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROFILE = Path(os.environ.get("MONEY_PROFILE", HERE.parent / "profile.json"))

FEATURES = ["passbook", "gaps", "budget", "debt", "cards", "habits", "nudges", "investments", "phone", "daily_update"]
OFF_BY_DEFAULT = {"investments", "phone", "daily_update"}

DEFAULTS = {
    "name": "", "email": "", "app_url": "",
    "salary": {"amount": 0, "day": 1, "employer_words": []},
    "other_income": {"amount": 0},
    "own_words": [],          # your own names / UPI ids / other accounts: money from these is your own money moving
    "cashout_words": [],      # payees that turn card money into cash (gift-voucher sellers and the like)
    "bonus_words": [],        # words in a bonus credit from your employer
    "accounts": [],           # [{id, kind: bank|card, reader, last4}]
    "main_bank": "", "main_card": "",
    "loans": [],              # [{name, emi, emi_day, ends, owed, rate, words}]
    "cards": [],              # [{name, limit, owed, interest}]
    "fixed": [],              # [{name, amount, categories}]
    "goal": "save",           # debt | safety | overspend | save
    "pause": {"label": "Pause spend", "payees": []},
    "daily_limit": 300, "card_cap": 0, "rent_monthly": 0,
    "emergency_target": 0, "save_target": 0,
    "level": 1, "tone": "gentle",
    "features": {f: {"on": f not in OFF_BY_DEFAULT, "why": ""} for f in FEATURES},
    "wants": [],              # the user's own words: what they want this app to do
    "start_balance": None,    # {date, balance}: where the passbook starts
}


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_profile(path=PROFILE):
    data = {}
    if path is not None and Path(path).exists():
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    return _merge(DEFAULTS, data)


def feature_on(p, name):
    return bool(p.get("features", {}).get(name, {"on": True}).get("on", True))


def _words(ws):
    ws = [w for w in (ws or []) if str(w).strip()]
    return "|".join(re.escape(str(w).upper()) for w in ws) if ws else None


def pause_rule(p):
    """(category name, payee regex) for the spending the user wants to pause, or None."""
    pat = _words(p["pause"].get("payees"))
    return (p["pause"].get("label") or "Pause spend", pat) if pat else None


def income_category(desc, amount, p):
    u = desc.upper()
    sal = p["salary"]
    if (b := _words(p.get("bonus_words"))) and re.search(b, u):
        return "Income: bonus"
    if (e := _words(sal.get("employer_words"))) and re.search(e, u) or re.search(r"\bSALARY\b", u):
        want = float(sal.get("amount") or 0)
        if not want or 0.6 * want <= amount <= 1.6 * want:          # small credits from the employer are reimbursements
            return "Income: salary"
    if (c := _words(p.get("cashout_words"))) and re.search(c, u) and amount >= 3000:
        return "Income: card cash-out"
    if re.search(r"MOBIKWIK|@MBK", u) and amount >= 3000:
        return "Income: card cash-out"
    if re.search(r"LOAN|DISBURSE|INSTA", u):
        return "Income: borrowing"
    if (o := _words(p.get("own_words"))) and re.search(o, u) or re.search(r"FD PREMAT|GROWW INVEST|MUTUAL FUND|\bMF\b", u):
        return "Income: own money moved"
    return "Income: other"


def emi_seen(row, loans):
    """A debit counts as a loan EMI when it is tagged as one and within 10% of a loan's EMI (or names the loan)."""
    if row.get("kind") != "debit" or row.get("category") != "Loan EMI / repayment":
        return False
    a, d = float(row["amount"]), str(row.get("description", "")).upper()
    for l in loans or []:
        emi = float(l.get("emi") or 0)
        if emi and abs(a - emi) <= 0.1 * emi:
            return True
        if (w := _words(l.get("words"))) and re.search(w, d):
            return True
    return False


def _inr(n):
    s = str(int(round(n)))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
    return f"{head},{tail}"


AUTO = "ticks itself from your bank data"
ROUTINES = {
    "d-spend": ("daily", lambda p: f"Day-to-day spend under ₹{_inr(p['daily_limit'])} (food, travel, shopping)", AUTO),
    "d-card": ("daily", lambda p: f"Only {p['main_card'] or 'UPI or debit card'}. No CRED, wallet loads, vouchers or loan apps", AUTO),
    "w-card": ("weekly", lambda p: f"{p['main_card']} spend stays under ₹{_inr(p['card_cap'])} (last 30 days)", AUTO),
    "w-left": ("weekly", lambda p: "Move what's left of the weekly allowance to savings", None),
    "m-emi": ("monthly", lambda p: "Every loan EMI went through", AUTO),
    "m-bills": ("monthly", lambda p: "Every card bill paid in full, no interest or late fee", AUTO),
    "l-ef": ("longterm", lambda p: f"Build the emergency fund to ₹{_inr(p['emergency_target'])}", None),
    "l-debtfree": ("longterm", lambda p: "Every card at ₹0 carried balance, every month", None),
}
GOAL_HABITS = {
    "debt": ["d-spend", "d-card", "w-card", "m-emi", "m-bills", "l-debtfree"],
    "safety": ["d-spend", "w-left", "m-bills", "l-ef"],
    "overspend": ["d-spend", "d-card", "w-left", "m-bills"],
    "save": ["d-spend", "w-left", "l-ef"],
}


def _routines(p):
    out = {"daily": [], "weekly": [], "monthly": [], "longterm": [], "retired": []}
    if not feature_on(p, "habits"):
        return out
    for rid in GOAL_HABITS.get(p["goal"], GOAL_HABITS["save"]):
        if rid == "w-card" and not (p["main_card"] and p["card_cap"]):
            continue
        if rid == "l-ef" and not p["emergency_target"]:
            continue
        grp, text, auto = ROUTINES[rid]
        r = {"id": rid, "task": text(p)}
        if auto:
            r["auto"] = auto
        out[grp].append(r)
    return out


def _budget(p):
    fixed = []
    loans = [l for l in p["loans"] if float(l.get("emi") or 0) > 0 and l.get("emi_day") != "salary"]
    if loans:
        fixed.append({"name": "Loan EMIs", "categories": ["Loan EMI / repayment"],
                      "parts": [{"amount": float(l["emi"]), "label": l["name"], **({"until": l["ends"][:7]} if l.get("ends") else {})}
                                for l in loans]})
    for f in p["fixed"]:
        if float(f.get("amount") or 0) > 0:
            fixed.append({"name": f["name"], "plan": float(f["amount"]), "categories": f.get("categories") or ["Other"]})
    return {"start": date.today().strftime("%Y-%m"), "save_target": p["save_target"], "note": "",
            "income": [{"name": "Salary", "plan": float(p["salary"].get("amount") or 0), "categories": ["Income: salary"]},
                       {"name": "Other income", "plan": float(p["other_income"].get("amount") or 0), "categories": ["Income: other"]}],
            "fixed": fixed}


def tracker_from_profile(p):
    today = date.today().isoformat()
    return {
        "as_of": today, "name": p["name"], "tone": p["tone"], "level": p["level"], "goal": p["goal"],
        "features": p["features"], "pause": p["pause"], "wants": p["wants"],
        "plan": {"start": today, "end": None, "name": ""},
        "salary_take_home": p["salary"].get("amount") or 0,
        "weekly_spend_allowance": p["daily_limit"] * 7,
        "card_cap": p["card_cap"], "rent_monthly": p["rent_monthly"],
        "emergency_fund": {"target": p["emergency_target"], "saved": 0},
        "loans": copy.deepcopy(p["loans"]), "cards": copy.deepcopy(p["cards"]),
        "monthly_budget": _budget(p), "routines": _routines(p), "habits_start": today,
        "rules": [], "actions": [], "assets": {"items": []}, "cancelled_mandates": [],
        "main_bank": p["main_bank"], "budget": [], "payoff_order": [], "objectives": {}, "credit_scores": {},
    }
