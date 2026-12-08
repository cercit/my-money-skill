"""Shared bits for every reader: one transaction row, PDF text lines, amounts in any Indian format."""
import re
from pathlib import Path

import pandas as pd


def tx(date, desc, amount, source, kind="debit", dayfirst=True, fmt=None):
    """One row. ISO dates (2026-09-12) are never read day-first, or 12 Sep becomes 9 Dec."""
    s = str(date).strip()
    if fmt:
        d = pd.to_datetime(s, format=fmt, errors="coerce")
    elif re.match(r"^\d{4}-\d{2}-\d{2}", s):
        d = pd.to_datetime(s[:10], format="%Y-%m-%d", errors="coerce")
    else:
        d = pd.to_datetime(s, dayfirst=dayfirst, errors="coerce")
    return dict(date=d, description=str(desc).strip(), amount=float(amount), source=source, kind=kind)


def is_locked(p: Path) -> bool:
    try:
        return b"/Encrypt" in Path(p).read_bytes()[:200000]
    except OSError:
        return False


def pdf_lines(p: Path):
    import pdfplumber
    with pdfplumber.open(p) as pdf:
        return [l.strip() for pg in pdf.pages for l in (pg.extract_text() or "").splitlines()]


_AMT = re.compile(r"^\(?-?\s*(?:₹|RS\.?|INR)?\s*([\d,]*\d(?:\.\d+)?)\s*\)?\s*(DR|CR)?\.?$", re.I)


def parse_amount(text):
    """'₹1,23,456.50 Dr' -> (123456.5, 'debit'); '300 Cr' -> (300.0, 'credit'); '99' -> (99.0, None);
    '(1,500)' or '-250' -> debit. Anything else -> None."""
    s = str(text if text is not None else "").strip()
    if not s or s.lower() == "nan":
        return None
    m = _AMT.match(s.replace("₹ ", "₹"))
    if not m:
        return None
    val = float(m.group(1).replace(",", ""))
    sfx = (m.group(2) or "").upper()
    if sfx == "DR" or s.startswith("(") or s.lstrip("(").startswith("-"):
        return val, "debit"
    if sfx == "CR":
        return val, "credit"
    return val, None
