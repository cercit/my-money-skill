import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import money_profile as P
from run import categorise


def prof(**kw):
    p = P.load_profile(None)
    p.update(kw)
    return p


def test_pause_payee_tagged():
    p = prof(pause={"label": "Food delivery", "payees": ["SWIGGY", "ZOMATO"]})
    assert categorise("UPI-SWIGGY LIMITED-swiggy@icici", 450, "debit", p) == "Food delivery"
    assert categorise("UPI-SWIGGY LIMITED-swiggy@icici", 450, "debit", prof()) == "Food delivery & groceries"


def test_pause_wins_over_starter_rules():
    p = prof(pause={"label": "Gadgets", "payees": ["AMAZON"]})
    assert categorise("UPI-AMAZON PAY-x@apl", 2000, "debit", p) == "Gadgets"


def test_starter_rules_common():
    p = prof()
    cases = {
        "UPI-UBER INDIA-uber@axis": "Travel / commute",
        "UPI-RAPIDO-rapido@ybl": "Travel / commute",
        "UPI-AMAZON PAY-x@apl": "Shopping",
        "NETFLIX.COM": "Subscriptions & digital",
        "UPI-HPCL PETROL PUMP-x@ybl": "Travel / commute",
        "UPI-PHARMEASY-x@ybl": "Health",
        "EMI 123456 LOAN INSTALLMENT": "Loan EMI / repayment",
    }
    for desc, cat in cases.items():
        assert categorise(desc, 500, "debit", p) == cat, desc


def test_small_upi_and_people():
    p = prof()
    assert categorise("UPI-RAVI KUMAR-ravi@ybl", 40, "debit", p).startswith("Small UPI")
    assert categorise("UPI-RAVI KUMAR-ravi@ybl", 4000, "debit", p) == "UPI to people/shops"


def test_salary_neft_uses_profile():
    p = prof(salary={"amount": 60000, "day": 1, "employer_words": ["ACME CORP"]})
    assert categorise("NEFT CR-ACME CORP-NOV SAL", 60000, "credit", p) == "Income: salary"
    assert categorise("NEFT CR-OTHER CO", 60000, "credit", p) == "Income: other"
