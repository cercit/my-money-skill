"""HSBC card PDF: lines 'DDMON DETAILS AMOUNT [CR]'. An instalment line is followed by
'6TH OF 24 INSTALLMENTS ...'. ADJUSTMENT pairs cancel and are dropped. Year from 'To DD MON YYYY'."""
import re

from .common import pdf_lines, tx

MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


def parse_lines(lines, source="HSBC-Card"):
    end = next((m for m in (re.search(r"To \d{2} ([A-Z]{3}) (\d{4})", l) for l in lines) if m), None)
    if not end or end.group(1) not in MONTHS:
        return []
    end_mon, end_year = MONTHS.index(end.group(1)), int(end.group(2))
    rows = []
    for i, l in enumerate(lines):
        m = re.match(r"^(\d{2})([A-Z]{3}) (.+?) ([\d,]+\.\d{2})( CR)?$", l)
        if not m or m.group(2) not in MONTHS:
            continue
        desc = m.group(3)
        if i + 1 < len(lines) and "INSTALLMENTS" in lines[i + 1]:
            desc += " " + lines[i + 1]
        if "ADJUSTMENT" in desc or "OUTSTANDING" in desc:
            continue
        mon = MONTHS.index(m.group(2))
        year = end_year - (1 if mon > end_mon else 0)
        rows.append(tx(f"{year}-{mon + 1:02d}-{m.group(1)}", desc, m.group(4).replace(",", ""), source,
                       "credit" if m.group(5) else "debit"))
    return rows


def parse(path, source="HSBC-Card"):
    return parse_lines(pdf_lines(path), source)
