"""HDFC credit card PDF: lines 'DD/MM/YYYY| HH:MM DESC (Ref# ...) [+] C 1,234.00 l'.
The 'C' is how the rupee sign extracts; a '+' before it marks a payment or credit."""
import re

from .common import pdf_lines, tx


def parse_lines(lines, source="HDFC-Card"):
    rows = []
    for l in lines:
        m = re.match(r"^(\d{2}/\d{2}/\d{4})\| \d{2}:\d{2} (.+?)(?: \(Ref# [^)]*\))? (\+ )?C ?([\d,]+\.\d{2})", l)
        if m:
            rows.append(tx(m.group(1), m.group(2), m.group(4).replace(",", ""), source, "credit" if m.group(3) else "debit"))
    return rows


def parse(path, source="HDFC-Card"):
    return parse_lines(pdf_lines(path), source)
