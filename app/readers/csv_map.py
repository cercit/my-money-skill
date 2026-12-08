"""Any bank's CSV or Excel export.

cmap (optional, from the account in profile.json) names the columns:
    {"date_col", "desc_col", "amount_col" | ("debit_col", "credit_col"), "date_format"}
Without it the columns are guessed from their names. Dates like 03/04/2026 could be 3 April or 4 March: if every
date in the file could be read both ways, the file is refused until date_format is set. Never guessed.
"""
import re
from pathlib import Path

import pandas as pd

from .common import parse_amount, tx

DESC_WORDS = ("narration", "description", "particular", "details", "remarks", "what")


def _guess(cols):
    low = {c.lower().strip(): c for c in cols}
    pick = lambda *ks: next((low[c] for c in low for k in ks if k in c), None)
    return {"date_col": pick("date"), "desc_col": pick(*DESC_WORDS), "debit_col": pick("debit", "withdrawal"),
            "credit_col": pick("credit", "deposit"), "amount_col": pick("amount")}


def _day_first(dates):
    """True / False from dates like 25/04/2026; ValueError if every date reads both ways."""
    parts = [m.groups() for d in dates if (m := re.match(r"^\s*(\d{1,2})[/.-](\d{1,2})[/.-]\d{2,4}", str(d)))]
    if not parts:
        return True                                    # ISO or month names: no ambiguity
    if any(int(a) > 12 for a, _ in parts):
        return True
    if any(int(b) > 12 for _, b in parts):
        return False
    raise ValueError("every date could be day/month or month/day: set date_format in the account's column map")


def parse(path, source, cmap=None):
    path = Path(path)
    df = pd.read_csv(path, dtype=str, encoding="utf-8-sig") if path.suffix.lower() == ".csv" else pd.read_excel(path, dtype=str)
    m = {**_guess(df.columns.astype(str)), **(cmap or {})}
    dc, nc = m.get("date_col"), m.get("desc_col")
    wc, cc, ac = m.get("debit_col"), m.get("credit_col"), m.get("amount_col")
    if not (dc and nc and (wc or ac)):
        raise ValueError("couldn't find date / description / amount columns: add a column map for this account")
    df = df[df[dc].notna() & (df[dc].astype(str).str.strip() != "")]
    fmt = m.get("date_format")
    dayfirst = True if fmt else _day_first(df[dc].tolist())
    rows = []
    for _, r in df.iterrows():
        w = parse_amount(r[wc]) if wc else None
        c = parse_amount(r[cc]) if cc else None
        if w and w[0] > 0:
            rows.append(tx(r[dc], r[nc], w[0], source, "debit", dayfirst, fmt))
        elif c and c[0] > 0:
            rows.append(tx(r[dc], r[nc], c[0], source, "credit", dayfirst, fmt))
        elif ac:
            a = parse_amount(r[ac])
            if a and a[0] > 0:
                rows.append(tx(r[dc], r[nc], a[0], source, a[1] or "debit", dayfirst, fmt))
    return rows
