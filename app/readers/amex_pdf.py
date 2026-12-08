"""AMEX card PDF: lines 'October 5 MERCHANT CITY 20,354.00'; a credit has 'CR' at the end of the next line.
Year from 'Statement Period From <Mon> <d> to <Mon> <d>, <yyyy>'."""
import re

from .common import pdf_lines, tx

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]


def parse_lines(lines, source="AMEX-Card"):
    end = next((m for m in (re.search(r"Statement Period From \w+ \d+ to (\w+) \d+, (\d{4})", l) for l in lines) if m), None)
    if not end or end.group(1) not in MONTHS:
        return []
    end_mon, end_year = MONTHS.index(end.group(1)), int(end.group(2))
    rows = []
    for i, l in enumerate(lines):
        m = re.match(r"^(" + "|".join(MONTHS) + r") (\d{1,2}) (.+?) ([\d,]+\.\d{2})$", l)
        if not m:
            continue
        mon = MONTHS.index(m.group(1))
        year = end_year - (1 if mon > end_mon else 0)
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        rows.append(tx(f"{year}-{mon + 1:02d}-{int(m.group(2)):02d}", m.group(3), m.group(4).replace(",", ""), source,
                       "credit" if nxt.endswith(" CR") or nxt == "CR" else "debit"))
    return rows


def parse(path, source="AMEX-Card"):
    return parse_lines(pdf_lines(path), source)
