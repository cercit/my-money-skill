"""Best effort for any other bank or card PDF (Axis uses this): lines that start with a date and end with an
amount, optionally followed by Dr/Cr."""
import re

from .common import pdf_lines, tx

DATE = r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{1,2} \w{3},? \d{2,4}|\d{1,2}-\w{3}-\d{2,4})"


def parse_lines(lines, source):
    rows = []
    for l in lines:
        m = re.match(DATE + r"\s+(.+?)\s+([\d,]+\.\d{2})\s*(Cr|CR|Dr|DR)?\b", l.strip())
        if m:
            rows.append(tx(m.group(1), m.group(2), m.group(3).replace(",", ""), source,
                           "credit" if (m.group(4) or "").upper() == "CR" else "debit"))
    return rows


def parse(path, source):
    return parse_lines(pdf_lines(path), source)
