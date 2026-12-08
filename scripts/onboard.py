"""Turn the /money setup interview into profile.json.

Claude asks the questions in references/onboarding.md one at a time, saves the answers to a JSON file
(outside the repo, next to profile.json), then runs:

    python scripts/onboard.py answers.json --check            # print the play-back, write nothing
    python scripts/onboard.py answers.json                    # write profile.json (refuses to overwrite)
    python scripts/onboard.py answers.json --replace          # start over
    python scripts/onboard.py answers.json --update           # /money settings: change only what was answered

Answers file (every value may be "skip"):
    {"privacy_ok": true, "name": "...", "wants": ["their words"], "goal": "debt|safety|overspend|save", "tone": "...",
     "features": {"habits": {"choice": "want|dont|unsure", "why": "..."}},
     "facts": {"salary": {"amount": 60000, "day": 1, "employer_words": []}, "daily_limit": 400, ...},
     "accounts": [{"id": "HDFC-Savings", "kind": "bank", "reader": "hdfc_xls", "last4": "1234"}], "main_bank": "...",
     "start_balance": {"balance": 42000, "date": "2026-12-08"}}
"""
import argparse
import copy
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import money_profile as P                                   # noqa: E402
from readers import READERS                                 # noqa: E402


class OnboardError(ValueError):
    """An answer Claude has to go back and ask about again. The message says which one."""


LABELS = {
    "passbook": "Passbook", "gaps": "Missing-money check", "budget": "Monthly budget", "debt": "Debt plan",
    "cards": "Card due dates", "habits": "Daily habits and streaks", "nudges": "Spending nudges and a pause category",
    "investments": "Investments and credit score", "phone": "Phone app", "daily_update": "Daily automatic update",
}

# which features need each fact; None = always asked
FACT_NEEDS = {
    "salary": {"budget"}, "other_income": {"budget"}, "fixed": {"budget"}, "save_target": {"budget"},
    "rent_monthly": {"budget"}, "bonus_words": {"budget"},
    "loans": {"debt", "budget"}, "cards": {"debt", "cards"}, "main_card": {"cards", "habits"},
    "card_cap": {"cards", "habits"}, "pause": {"nudges"}, "daily_limit": {"budget", "habits", "nudges"},
    "emergency_target": {"budget", "habits"},
    "own_words": None, "cashout_words": None,
}
NUMBERS = {"daily_limit", "card_cap", "rent_monthly", "emergency_target", "save_target"}
WORDS = {"own_words", "cashout_words", "bonus_words"}
GOALS = {"debt", "safety", "overspend", "save"}
SECRET_KEYS = re.compile(r"pass(word|wd|code)?$|password|^(m|upi_)?pin$|^otp$|^dob$|birth|^cvv$", re.I)
STRAIGHT = re.compile(r"childish|preach|nag|lectur|patroni|cringe|gamif|silly|kiddish|baby", re.I)


def _skip(v):
    return v is None or (isinstance(v, str) and v.strip().lower() in ("", "skip", "skipped", "-"))


def _no_secrets(obj, where="answers"):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if SECRET_KEYS.search(str(k)):
                raise OnboardError(f"Never save a password, PIN, OTP or date of birth (found '{k}' in {where}). "
                                   "Statement passwords stay in passwords.env, typed by the user.")
            _no_secrets(v, f"{where}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _no_secrets(v, f"{where}[{i}]")


def amount(v, field):
    """₹60,000 / 60000 / '1.5 lakh' / '25k' -> 60000.0. Raises OnboardError naming the field."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        n = float(v)
    else:
        s = str(v).lower().replace("₹", "").replace("rs.", "").replace("rs", "").replace(",", "").strip()
        mult = 1
        for word, m in (("lakhs", 1e5), ("lakh", 1e5), ("lac", 1e5), ("k", 1e3)):
            if s.endswith(word):
                s, mult = s[: -len(word)].strip(), m
                break
        try:
            n = float(s) * mult
        except ValueError:
            raise OnboardError(f"{field}: '{v}' is not an amount. Ask again for a number in rupees, or skip.") from None
    if n < 0:
        raise OnboardError(f"{field}: an amount can't be below zero.")
    return int(n) if n == int(n) else n


def _words(v):
    if isinstance(v, str):
        v = [w for w in re.split(r"[,;]", v)]
    return [str(w).strip() for w in (v or []) if str(w).strip()]


def _list_of(v, field, money):
    if not isinstance(v, list):
        raise OnboardError(f"{field}: expected a list.")
    out = []
    for i, item in enumerate(v):
        if not isinstance(item, dict) or not str(item.get("name", "")).strip():
            raise OnboardError(f"{field}[{i}]: each one needs a name.")
        item = dict(item)
        for k in money:
            if not _skip(item.get(k)):
                item[k] = amount(item[k], f"{field}[{i}].{k}")
            else:
                item.pop(k, None)
        if "words" in item:
            item["words"] = _words(item["words"])
        out.append(item)
    return out


def _fact(key, v):
    if key in NUMBERS:
        return amount(v, key)
    if key in WORDS:
        return _words(v)
    if key == "main_card":
        return str(v).strip()
    if key == "salary":
        v = v if isinstance(v, dict) else {"amount": v}
        out = {"amount": 0, "day": 1, "employer_words": []}
        if not _skip(v.get("amount")):
            out["amount"] = amount(v["amount"], "salary.amount")
        if not _skip(v.get("day")):
            d = int(amount(v["day"], "salary.day"))
            if not 1 <= d <= 31:
                raise OnboardError("salary.day: the day of the month the salary comes, 1 to 31.")
            out["day"] = d
        out["employer_words"] = _words(v.get("employer_words"))
        return out
    if key == "other_income":
        v = v.get("amount") if isinstance(v, dict) else v
        return {"amount": amount(v, "other_income")}
    if key == "loans":
        return _list_of(v, "loans", ("emi", "owed", "rate"))
    if key == "cards":
        return _list_of(v, "cards", ("limit", "owed", "interest"))
    if key == "fixed":
        rows = _list_of(v, "fixed", ("amount",))
        for r in rows:
            r.setdefault("categories", [r["name"]])
        return rows
    if key == "pause":
        v = v if isinstance(v, dict) else {"payees": v}
        return {"label": str(v.get("label") or "Pause spend").strip(), "payees": _words(v.get("payees"))}
    raise OnboardError(f"Unknown fact '{key}'.")


def _accounts(v):
    out = []
    for i, a in enumerate(v):
        if not isinstance(a, dict) or not str(a.get("id", "")).strip():
            raise OnboardError(f"accounts[{i}]: each bank or card needs a short id, like HDFC-Savings.")
        a = {k: val for k, val in a.items() if not _skip(val)}
        if a.get("kind", "bank") not in ("bank", "card"):
            raise OnboardError(f"accounts[{i}].kind: bank or card.")
        a.setdefault("kind", "bank")
        a.setdefault("reader", "csv_map")
        if a["reader"] not in READERS:
            raise OnboardError(f"accounts[{i}].reader: '{a['reader']}' is not a reader. Use one of {', '.join(READERS)}.")
        if "last4" in a and not re.fullmatch(r"\d{4}", str(a["last4"])):
            raise OnboardError(f"accounts[{i}].last4: the last 4 digits of the card, exactly 4 numbers.")
        out.append(a)
    return out


def build_profile(answers, today=None, base=None):
    """answers -> (profile, notes). notes are plain lines to tell the user (what was left out and why)."""
    today = today or date.today().isoformat()
    if answers.get("privacy_ok") is not True:
        raise OnboardError("No privacy yes: stop here, write nothing. Setup needs the user to agree that data stays on this laptop.")
    _no_secrets(answers)
    p = copy.deepcopy(base) if base else P.load_profile(None)
    notes = []

    if not _skip(answers.get("name")):
        p["name"] = str(answers["name"]).strip()
    if not _skip(answers.get("wants")):
        p["wants"] = _words(answers["wants"]) if isinstance(answers["wants"], str) else [str(w).strip() for w in answers["wants"] if str(w).strip()]
    if not _skip(answers.get("goal")):
        if answers["goal"] not in GOALS:
            raise OnboardError(f"goal: one of {', '.join(sorted(GOALS))}.")
        p["goal"] = answers["goal"]

    for name, ans in (answers.get("features") or {}).items():
        if name not in P.FEATURES:
            raise OnboardError(f"features: '{name}' is not a feature. Features: {', '.join(P.FEATURES)}.")
        choice = str((ans or {}).get("choice", "skip")).lower()
        why = (ans or {}).get("why")
        if choice == "want":
            p["features"][name] = {"on": True, "why": ""}
        elif choice == "dont":
            if why is None or (isinstance(why, str) and not why.strip()):
                raise OnboardError(f"features.{name}: they don't want it. Ask why in one line (or they can say skip).")
            why = "" if _skip(why) else str(why).strip()
            if name == "passbook":
                notes.append("The passbook stays on: it is the core of the app. Everything else can go.")
                p["features"][name] = {"on": True, "why": why}
            else:
                p["features"][name] = {"on": False, "why": why}
        # unsure / skip: keep what was there

    on = {f for f in P.FEATURES if p["features"][f]["on"]}
    for key, v in (answers.get("facts") or {}).items():
        if key not in FACT_NEEDS:
            raise OnboardError(f"Unknown fact '{key}'. Facts: {', '.join(FACT_NEEDS)}.")
        if _skip(v):
            continue
        need = FACT_NEEDS[key]
        if need is not None and not (need & on):
            notes.append(f"Left out {key}: {' and '.join(LABELS[n].lower() for n in sorted(need))} "
                         f"{'is' if len(need) == 1 else 'are'} off.")
            continue
        p[key] = _fact(key, v)

    if not _skip(answers.get("accounts")):
        p["accounts"] = _accounts(answers["accounts"])
    if not _skip(answers.get("main_bank")):
        p["main_bank"] = str(answers["main_bank"]).strip()
    elif not p["main_bank"]:
        p["main_bank"] = next((a["id"] for a in p["accounts"] if a["kind"] == "bank"), "")

    sb = answers.get("start_balance")
    if not _skip(sb):
        sb = sb if isinstance(sb, dict) else {"balance": sb}
        if not _skip(sb.get("balance")):
            d = str(sb.get("date") or today)
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
                raise OnboardError("start_balance.date: YYYY-MM-DD.")
            p["start_balance"] = {"date": d, "balance": amount(sb["balance"], "start_balance")}

    if not _skip(answers.get("tone")):
        p["tone"] = str(answers["tone"]).strip()
    elif any(STRAIGHT.search(p["features"][f]["why"] or "") for f in P.FEATURES):
        p["tone"] = "straight"
    return p, notes


def _date_words(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%b %Y')}"


def playback(p, notes=()):
    """What Claude reads back before building: their wants, what is on, what is off and why."""
    lines = []
    if p["wants"]:
        lines.append("You want: " + "; ".join(p["wants"]) + ".")
    on = [LABELS[f] for f in P.FEATURES if p["features"][f]["on"]]
    lines.append("On: " + ", ".join(on) + ".")
    off = []
    for f in P.FEATURES:
        x = p["features"][f]
        if not x["on"]:
            off.append(f"{LABELS[f]} ({x['why']})" if x["why"] else LABELS[f])
    if off:
        lines.append("Off: " + ", ".join(off) + ".")
    if p["accounts"]:
        lines.append("Statements from: " + ", ".join(a["id"] for a in p["accounts"]) + ".")
    sb = p.get("start_balance")
    if sb:
        lines.append(f"Passbook starts at ₹{P._inr(sb['balance'])} on {_date_words(sb['date'])}.")
    else:
        lines.append("Passbook starts from your first bank statement.")
    if p["tone"] == "straight":
        lines.append("Wording: straight, no cheering.")
    lines.extend(notes)
    lines.append("Everything stays on this laptop. No passwords are asked or saved.")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Write profile.json from the setup interview answers.")
    ap.add_argument("answers")
    ap.add_argument("--out", default=str(P.PROFILE))
    ap.add_argument("--check", action="store_true", help="print the play-back only, write nothing")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--replace", action="store_true", help="overwrite an existing profile")
    g.add_argument("--update", action="store_true", help="change only what was answered (for /money settings)")
    a = ap.parse_args(argv)
    out = Path(a.out)
    try:
        answers = json.loads(Path(a.answers).read_text(encoding="utf-8"))
        base = P.load_profile(out) if a.update and out.exists() else None
        prof, notes = build_profile(answers, base=base)
    except (OnboardError, json.JSONDecodeError, OSError) as e:
        print(f"Not saved: {e}")
        return 1
    print(playback(prof, notes))
    if a.check:
        return 0
    if out.exists() and not (a.replace or a.update):
        print(f"Not saved: {out.name} already exists. Use /money settings to change it, or --replace to start over.")
        return 1
    out.write_text(json.dumps(prof, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {out.name}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
