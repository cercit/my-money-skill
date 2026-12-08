"""slice card PDF: a line 'MERCHANT ₹450.00', then a line '12 Nov '26 • 10:30 AM'."""
import re

from .common import pdf_lines, tx

AMT = r"₹\s?([\d,]+(?:\.\d+)?)"


def parse_lines(lines, source="Slice-Card"):
    rows, pending = [], None
    for l in lines:
        m = re.match(r"^(.+?)\s+" + AMT + r"$", l.strip())
        if m and not re.match(r"(Spends|Refunds|Interest|Surcharge|Total|Min)", m.group(1)):
            pending = (m.group(1), float(m.group(2).replace(",", "")))
            continue
        d = re.match(r"^(\d{1,2} \w{3} '\d{2})\s*•", l.strip())
        if d and pending:
            rows.append(tx(d.group(1).replace("'", "20"), pending[0], pending[1], source))
            pending = None
    return rows


def parse(path, source="Slice-Card"):
    return parse_lines(pdf_lines(path), source)
