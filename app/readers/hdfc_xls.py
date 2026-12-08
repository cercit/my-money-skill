"""HDFC savings statement (.xls/.xlsx from net banking): rows that start with DD/MM/YY; column 4 = withdrawal,
column 5 = deposit."""
import re

import pandas as pd

from .common import tx


def parse(path, source="HDFC-Savings"):
    raw = pd.read_excel(path, header=None)
    rows = []
    for _, r in raw.iterrows():
        d = str(r[0]).strip()
        if not re.fullmatch(r"\d{2}/\d{2}/\d{2,4}", d):
            continue
        wd, dep = pd.to_numeric(r[4], errors="coerce"), pd.to_numeric(r[5], errors="coerce")
        if pd.notna(wd) and wd > 0:
            rows.append(tx(d, r[1], wd, source))
        if pd.notna(dep) and dep > 0:
            rows.append(tx(d, r[1], dep, source, "credit"))
    return rows
