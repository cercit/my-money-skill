"""Credit score tracker: add or correct one month's scores in tracker.json.

Run:  python credit_score.py 2026-11 CIBIL=742 Experian=751 Equifax=738 CRIF=745
      python credit_score.py                 (shows what is saved; creates the empty block the first time)

- Month is YYYY-MM. Scores must be whole numbers from 300 to 900.
- A bureau you leave out keeps what it had for that month (or stays empty).
- To blank a wrong entry, give it as CIBIL=none.
This only edits tracker.json. It does not rebuild or publish anything.
"""
import json, re, sys
from pathlib import Path

TRACKER = Path(__file__).resolve().parent / "tracker.json"
BUREAUS = ["CIBIL", "Experian", "Equifax", "CRIF"]
ALIAS = {"cibil": "CIBIL", "transunion": "CIBIL", "experian": "Experian", "equifax": "Equifax",
         "crif": "CRIF", "highmark": "CRIF", "crifhighmark": "CRIF"}


def load():
    raw = TRACKER.read_bytes()
    return json.loads(raw.decode("utf-8")), (b"\r\n" in raw), raw.endswith(b"\n")


def save(data, crlf, end_nl):
    # same layout the file already has: 2-space indent, real characters (not \u escapes)
    text = json.dumps(data, indent=2, ensure_ascii=False) + ("\n" if end_nl else "")
    if crlf:
        text = text.replace("\n", "\r\n")
    TRACKER.write_bytes(text.encode("utf-8"))


def show(block):
    months = block["months"]
    if not months:
        print("No scores saved yet.")
        return
    print("month    " + "".join(f"{b:>16}" for b in block["bureaus"]))
    prev = {}
    for m in months:
        cells = []
        for b in block["bureaus"]:
            v = m.get(b)
            if v is None:
                cells.append(f"{'-':>16}")
                continue
            d = "" if b not in prev else f" ({v - prev[b]:+d})"
            cells.append(f"{str(v) + d:>16}")
            prev[b] = v
        print(f"{m['month']}  " + "".join(cells))


def main(argv):
    data, crlf, end_nl = load()
    block = data.setdefault("credit_scores", {"bureaus": BUREAUS, "months": []})
    block.setdefault("bureaus", BUREAUS)
    block.setdefault("months", [])
    if not argv:
        save(data, crlf, end_nl)
        show(block)
        return
    month = argv[0]
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month):
        sys.exit(f"Month must look like 2026-11, got {month!r}. Nothing was changed.")
    new = {}
    for arg in argv[1:]:
        if "=" not in arg:
            sys.exit(f"Give scores as CIBIL=742, got {arg!r}. Nothing was changed.")
        name, val = arg.split("=", 1)
        bureau = ALIAS.get(re.sub(r"[^a-z]", "", name.lower()))
        if not bureau:
            sys.exit(f"Unknown bureau {name!r}. Use one of: {', '.join(BUREAUS)}. Nothing was changed.")
        if val.strip().lower() in ("none", "-", ""):
            new[bureau] = None
            continue
        if not val.strip().isdigit() or not 300 <= int(val) <= 900:
            sys.exit(f"{bureau} score must be a whole number from 300 to 900, got {val!r}. Nothing was changed.")
        new[bureau] = int(val)
    if not new:
        sys.exit("No scores given. Nothing was changed.")
    row = next((m for m in block["months"] if m.get("month") == month), None)
    if row is None:
        row = {"month": month, **{b: None for b in block["bureaus"]}}
        block["months"].append(row)
    row.update(new)
    block["months"].sort(key=lambda m: m["month"])
    save(data, crlf, end_nl)
    show(block)


if __name__ == "__main__":
    main(sys.argv[1:])
