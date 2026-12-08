"""Bank readers. Every statement line here is made up: no real statement ever goes in this repo."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from readers import READERS, read, reader_for, parse_amount
from readers import slice_pdf, hsbc_pdf, amex_pdf, hdfccc_pdf, generic_pdf, hdfc_xls, csv_map


def flat(rows):
    return [(r["date"].strftime("%Y-%m-%d"), r["description"], r["amount"], r["source"], r["kind"]) for r in rows]


# ---------- amounts ----------
@pytest.mark.parametrize("text,want", [
    ("₹1,23,456.50 Dr", (123456.5, "debit")),
    ("Rs. 2,000 CR", (2000.0, "credit")),
    ("INR 99.00", (99.0, None)),
    ("(1,500.00)", (1500.0, "debit")),
    ("-250", (250.0, "debit")),
    ("", None), ("abc", None),
])
def test_amount_formats(text, want):
    assert parse_amount(text) == want


# ---------- one test per bank reader (text lines, made up) ----------
def test_slice_lines():
    lines = ["Spends ₹9,999.00", "GROCERY SHOP ₹450.00", "12 Nov '26 • 10:30 AM", "Total ₹450.00"]
    assert flat(slice_pdf.parse_lines(lines, "Slice-Card")) == [("2026-11-12", "GROCERY SHOP", 450.0, "Slice-Card", "debit")]


def test_hsbc_lines_year_rollover():
    lines = ["Statement period From 13 DEC 2026 To 12 JAN 2027",
             "28DEC ONLINE STORE 1,299.00", "05JAN PAYMENT RECEIVED 5,000.00 CR", "06JAN ADJUSTMENT 10.00"]
    assert flat(hsbc_pdf.parse_lines(lines, "HSBC-Card")) == [
        ("2026-12-28", "ONLINE STORE", 1299.0, "HSBC-Card", "debit"),
        ("2027-01-05", "PAYMENT RECEIVED", 5000.0, "HSBC-Card", "credit")]


def test_amex_lines():
    lines = ["Statement Period From October 19 to November 18, 2026",
             "November 2 CAB RIDE MUMBAI 350.00", "", "October 30 REFUND SHOP 120.00", "CR"]
    assert flat(amex_pdf.parse_lines(lines, "AMEX-Card")) == [
        ("2026-11-02", "CAB RIDE MUMBAI", 350.0, "AMEX-Card", "debit"),
        ("2026-10-30", "REFUND SHOP", 120.0, "AMEX-Card", "credit")]


def test_hdfccc_lines():
    lines = ["05/11/2026| 14:22 FOOD APP LTD (Ref# 123) C 640.00 l", "07/11/2026| 09:00 BILL PAYMENT + C 2,000.00 l"]
    assert flat(hdfccc_pdf.parse_lines(lines, "HDFC-Card")) == [
        ("2026-11-05", "FOOD APP LTD", 640.0, "HDFC-Card", "debit"),
        ("2026-11-07", "BILL PAYMENT", 2000.0, "HDFC-Card", "credit")]


def test_generic_pdf_lines():                                  # Axis and any other bank's PDF
    lines = ["05/11/2026 ONLINE MARKET 2,499.00 Dr", "07/11/2026 PAYMENT RECEIVED 2,499.00 Cr", "Opening balance 0.00"]
    assert flat(generic_pdf.parse_lines(lines, "AxisCC")) == [
        ("2026-11-05", "ONLINE MARKET", 2499.0, "AxisCC", "debit"),
        ("2026-11-07", "PAYMENT RECEIVED", 2499.0, "AxisCC", "credit")]


def test_hdfc_xls(tmp_path):
    f = tmp_path / "HDFC_2026-11.xlsx"
    pd.DataFrame([["Statement of account", None, None, None, None, None, None],
                  ["05/11/26", "UPI-TEA STALL-x@ybl", "ref1", "05/11/26", 20.0, None, 980.0],
                  ["06/11/26", "NEFT CR-EMPLOYER", "ref2", "06/11/26", None, 5000.0, 5980.0]]).to_excel(f, header=False, index=False)
    assert flat(hdfc_xls.parse(f, "HDFC-Savings")) == [
        ("2026-11-05", "UPI-TEA STALL-x@ybl", 20.0, "HDFC-Savings", "debit"),
        ("2026-11-06", "NEFT CR-EMPLOYER", 5000.0, "HDFC-Savings", "credit")]


# ---------- CSV / Excel path for every other bank ----------
def test_csv_map_debit_credit(tmp_path):
    f = tmp_path / "SBI_2026-11.csv"
    f.write_text("Txn Date,Narration,Withdrawal,Deposit\n25/11/2026,UPI-முருகன் கடை-x@ybl,\"1,200.00\",\n"
                 "26/11/2026,SALARY,,\"50,000.00\"\n", encoding="utf-8")
    assert flat(csv_map.parse(f, "SBI-Savings")) == [
        ("2026-11-25", "UPI-முருகன் கடை-x@ybl", 1200.0, "SBI-Savings", "debit"),
        ("2026-11-26", "SALARY", 50000.0, "SBI-Savings", "credit")]


def test_csv_map_single_amount_with_dr_cr(tmp_path):
    f = tmp_path / "X.csv"
    f.write_text("Date,Details,Amount\n2026-11-25,SHOP,₹1,234.50 Dr\n2026-11-26,REFUND,300 Cr\n".replace("₹1,234.50 Dr", "\"₹1,234.50 Dr\""), encoding="utf-8")
    assert flat(csv_map.parse(f, "X")) == [("2026-11-25", "SHOP", 1234.5, "X", "debit"), ("2026-11-26", "REFUND", 300.0, "X", "credit")]


def test_csv_explicit_column_map(tmp_path):
    f = tmp_path / "Y.csv"
    f.write_text("When,What,Out,In\n11/25/2026,SHOP,100,\n", encoding="utf-8")
    cmap = {"date_col": "When", "desc_col": "What", "debit_col": "Out", "credit_col": "In", "date_format": "%m/%d/%Y"}
    assert flat(csv_map.parse(f, "Y", cmap)) == [("2026-11-25", "SHOP", 100.0, "Y", "debit")]


def test_csv_ambiguous_date_refused(tmp_path):
    f = tmp_path / "Z.csv"
    f.write_text("Date,Description,Debit,Credit\n03/04/2026,A,10,\n04/03/2026,B,20,\n", encoding="utf-8")
    with pytest.raises(ValueError, match="set date_format"):
        csv_map.parse(f, "Z")


def test_csv_day_first_inferred(tmp_path):
    f = tmp_path / "W.csv"
    f.write_text("Date,Description,Debit,Credit\n03/04/2026,A,10,\n25/04/2026,B,20,\n", encoding="utf-8")
    assert [r[0] for r in flat(csv_map.parse(f, "W"))] == ["2026-04-03", "2026-04-25"]


# ---------- the wrapper: plain messages, never a crash ----------
def test_locked_or_empty_file_message(tmp_path):
    msgs = []
    empty = tmp_path / "SBI_2026-11.csv"
    empty.write_text("Date,Description,Debit,Credit\n", encoding="utf-8")
    assert read(empty, "csv_map", "SBI-Savings", log=msgs.append) == []
    assert msgs[-1] == "SBI_2026-11.csv: no rows"

    broken = tmp_path / "HSBC_2026-11.pdf"
    broken.write_bytes(b"%PDF-1.7 /Encrypt not really a pdf")
    assert read(broken, "hsbc_pdf", "HSBC-Card", log=msgs.append) == []
    assert msgs[-1].startswith("HSBC_2026-11.pdf: locked")

    f = tmp_path / "SBI_2026-10.csv"
    f.write_text("Date,Description,Debit,Credit\n25/10/2026,A,10,\n26/10/2026,B,20,\n", encoding="utf-8")
    assert read(f, "csv_map", "SBI-Savings", expect_month="2026-11", log=msgs.append) == []
    assert msgs[-1] == "SBI_2026-10.csv: dated 2026-10, expected 2026-11"


def test_reader_for_uses_profile_then_old_names():
    prof = {"accounts": [{"id": "SBI-Savings", "kind": "bank", "reader": "csv_map", "file_prefix": "SBI"}]}
    assert reader_for("SBI_2026-11.csv", prof) == ("csv_map", "SBI-Savings", None)
    assert reader_for("HSBCCC_2026-11.pdf", {"accounts": []})[:2] == ("hsbc_pdf", "HSBC-Card")
    assert reader_for("HDFC_2026-11.xls", {"accounts": []})[:2] == ("hdfc_xls", "HDFC-Savings")
    assert reader_for("HDFCCC_2026-11.pdf", {"accounts": []})[:2] == ("hdfccc_pdf", "HDFC-Card")
    assert reader_for("Kotak_2026-11.pdf", {"accounts": []})[:2] == ("generic_pdf", "Kotak")
    assert reader_for("notes.txt", {"accounts": []}) is None
    assert set(READERS) >= {"hdfc_xls", "slice_pdf", "hsbc_pdf", "amex_pdf", "hdfccc_pdf", "axis_pdf", "generic_pdf", "csv_map"}
