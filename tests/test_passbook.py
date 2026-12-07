import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import ledger


def row(d, amt, kind="debit", cat="Shopping", desc="UPI-SHOP-x@ybl", src="SBI-Savings"):
    return {"date": d, "amount": str(amt), "kind": kind, "category": cat, "description": desc, "source": src}


def setup(monkeypatch, tmp_path, start=None, checks=()):
    monkeypatch.setattr(ledger, "HERE", tmp_path)
    monkeypatch.setattr(ledger, "ACC", "SBI-Savings")
    monkeypatch.setattr(ledger, "PROFILE_START", start)
    with open(tmp_path / "balance_alerts.csv", "w", encoding="utf-8") as f:
        f.write("date,account,balance\n" + "".join(f"{d},SBI-Savings,{b}\n" for d, b in checks))


def test_starts_from_profile_balance(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path, start={"date": "2026-12-01", "balance": 10000})
    tx = [row("2026-12-02", 500), row("2026-12-03", 2000, "credit", "Income: other"), row("2026-11-30", 99)]
    pb = ledger.build(tx)["passbook"]
    assert pb["start"] == {"date": "2026-12-01", "balance": 10000}
    assert [l["type"] for l in pb["lines"]] == ["start", "debit", "credit"]       # 30 Nov is before the start: left out
    assert [l["bal"] for l in pb["lines"]] == [10000, 9500, 11500]
    assert pb["now"] == 11500 and pb["in"] == 2000 and pb["out"] == 500


def test_reasons():
    assert ledger.reason(row("2026-12-02", 1, "credit", "Income: salary")) == "Income: salary"
    assert ledger.reason(row("2026-12-02", 1, cat="Loan EMI / repayment")) == "Repayment: Loan EMI / repayment"
    assert ledger.reason(row("2026-12-02", 1, cat="Investing")) == "Saving: Investing"
    assert ledger.reason(row("2026-12-02", 1, cat="Income: other")) == "Expense: Other (tag looks wrong)"
    assert ledger.reason(row("2026-12-02", 1)) == "Expense: Shopping"


def test_bank_check_and_gap_line(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path, start={"date": "2026-12-01", "balance": 10000},
          checks=[("2026-12-01", 10000), ("2026-12-05", 8000)])
    pb = ledger.build([row("2026-12-02", 500)])["passbook"]
    kinds = [(l["type"], l.get("amount")) for l in pb["lines"]]
    assert ("gap", 1500) in kinds and kinds[-1] == ("check", 8000)
    assert pb["now"] == 8000


def test_no_start_no_passbook(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    assert ledger.build([row("2026-12-02", 500)])["passbook"] is None
