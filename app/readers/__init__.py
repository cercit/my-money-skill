"""Statement readers: one file per bank format, plus csv_map for every other bank.

    READERS[name](path, source) -> list of rows {date, description, amount, source, kind}
    reader_for(filename, profile) -> (reader name, source id, column map) or None
    read(path, reader, source, cmap=None, expect_month=None, log=print) -> rows; never raises,
        logs one plain line instead ("<file>: locked", "no rows", "dated 2026-10, expected 2026-11", "could not read: ...")
"""
from pathlib import Path

from . import amex_pdf, csv_map, generic_pdf, hdfc_xls, hdfccc_pdf, hsbc_pdf, slice_pdf
from .common import is_locked, parse_amount, tx

READERS = {
    "hdfc_xls": hdfc_xls.parse,
    "slice_pdf": slice_pdf.parse,
    "hsbc_pdf": hsbc_pdf.parse,
    "amex_pdf": amex_pdf.parse,
    "hdfccc_pdf": hdfccc_pdf.parse,
    "axis_pdf": generic_pdf.parse,
    "generic_pdf": generic_pdf.parse,
    "csv_map": csv_map.parse,
}

# file-name prefix -> (reader, source) for files not named in the profile (the old naming, still understood)
_OLD = [("HDFCCC", ".pdf", "hdfccc_pdf", "HDFC-Card"), ("HSBC", ".pdf", "hsbc_pdf", "HSBC-Card"),
        ("AMEX", ".pdf", "amex_pdf", "AMEX-Card"), ("SLICE", ".pdf", "slice_pdf", "Slice-Card"),
        ("AXIS", ".pdf", "axis_pdf", "AxisCC")]


def reader_for(filename, profile):
    name = Path(filename).name
    prefix, suf = name.split("_")[0], Path(name).suffix.lower()
    for a in (profile or {}).get("accounts", []):
        if a.get("reader") and prefix.upper() == str(a.get("file_prefix") or a["id"]).upper():
            return a["reader"], a["id"], a.get("cmap")
    up = prefix.upper()
    if suf == ".pdf":
        for p, _, reader, source in _OLD:
            if up.startswith(p):
                return reader, source, None
        return "generic_pdf", prefix, None
    if suf in (".xls", ".xlsx") and up.startswith("HDFC") and not up.startswith("HDFCCC"):
        return "hdfc_xls", "HDFC-Savings", None
    if suf in (".xls", ".xlsx", ".csv"):
        return "csv_map", prefix, None
    return None


def read(path, reader, source, cmap=None, expect_month=None, log=print):
    path = Path(path)
    if path.suffix.lower() == ".pdf" and is_locked(path):
        log(f"{path.name}: locked (type its password into passwords.env, then run again)")
        return []
    try:
        fn = READERS[reader]
        rows = fn(path, source, cmap) if reader == "csv_map" else fn(path, source)
    except Exception as e:                         # a wrong or damaged file gives a message, not a crash
        log(f"{path.name}: could not read: {e}")
        return []
    rows = [r for r in rows if r["date"] is not None and str(r["date"]) != "NaT"]
    if not rows:
        log(f"{path.name}: no rows")
        return []
    if expect_month:
        months = [r["date"].strftime("%Y-%m") for r in rows]
        top = max(set(months), key=months.count)
        if top != expect_month:
            log(f"{path.name}: dated {top}, expected {expect_month}")
            return []
    return rows
