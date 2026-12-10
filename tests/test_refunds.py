import sys
from pathlib import Path

import pandas as pd

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
import budget
import cashflow
from refunds import pair_refunds


def frame(rows):
    return pd.DataFrame(
        [dict(date=pd.Timestamp(d), description=desc, amount=a, source="HDFC-Savings", kind=k, category=c)
         for d, desc, a, k, c in rows]
    )


DEBIT = "UPI-ACME STORE-x@ybl"
CREDIT = "UPI-ACME STORE-x@ybl"


def test_pair_eleven_days_apart_gets_both_tags():
    df = frame([("2026-03-01", DEBIT, 2500, "debit", "Shopping"),
                ("2026-03-12", CREDIT, 2500, "credit", "Income: other")])
    out = pair_refunds(df)
    assert out.category.tolist() == ["Refunded purchase", "Refund"]


def test_different_amount_does_not_pair():
    df = frame([("2026-03-01", DEBIT, 2500, "debit", "Shopping"),
                ("2026-03-12", CREDIT, 1800, "credit", "Income: other")])
    out = pair_refunds(df)
    assert out.category.tolist() == ["Shopping", "Income: other"]


def test_credit_before_debit_does_not_pair():
    df = frame([("2026-03-01", CREDIT, 2500, "credit", "Income: other"),
                ("2026-03-12", DEBIT, 2500, "debit", "Shopping")])
    out = pair_refunds(df)
    assert out.category.tolist() == ["Income: other", "Shopping"]


def test_two_refunds_of_one_debit_pair_once():
    df = frame([("2026-03-01", DEBIT, 2500, "debit", "Shopping"),
                ("2026-03-05", CREDIT, 2500, "credit", "Income: other"),
                ("2026-03-09", CREDIT, 2500, "credit", "Income: other")])
    out = pair_refunds(df)
    assert out.category.tolist().count("Refund") == 1
    assert out.category.tolist().count("Refunded purchase") == 1
    assert out.category.tolist()[2] == "Income: other"


def test_salary_credit_is_never_touched():
    df = frame([("2026-03-01", DEBIT, 2500, "debit", "Shopping"),
                ("2026-03-12", CREDIT, 2500, "credit", "Income: salary")])
    out = pair_refunds(df)
    assert out.category.tolist() == ["Shopping", "Income: salary"]


def test_refunded_purchase_left_out_of_spending_and_income():
    assert "Refunded purchase" in budget.SKIP_OUT
    assert "Refunded purchase" in cashflow.SKIP
    assert "Refunded purchase" in cashflow.WEEK_SKIP
    rows = [dict(month="2026-03", source="HDFC-Savings", kind="credit", category="Refund", amount=2500),
            dict(month="2026-03", source="HDFC-Savings", kind="debit", category="Refunded purchase", amount=2500)]
    m = cashflow.cashflow_rows(rows)[0]
    assert m["other_in"] == 0 and m["other_out"] == 0 if "other_out" in m else m["other_in"] == 0


def test_template_isout_excludes_refunded_purchase():
    html = (APP / "template.html").read_text(encoding="utf-8")
    line = next(l for l in html.splitlines() if l.startswith("const isOut"))
    assert "Refunded purchase" in line


def test_own_money_moved_out_and_back_is_not_a_refund():
    df = pair_refunds(frame([("2026-05-07", "UPI-MR TEST PERSON-x@slc-SELF TRANSFER", 2000, "debit", "Self transfers"),
                             ("2026-05-25", "UPI-MR TEST PERSON-x@slc-PAYMENT FROM WALLET", 2000, "credit", "Income: other")]))
    assert list(df.category) == ["Self transfers", "Income: other"]


def test_refund_pairs_even_when_the_payee_was_retagged_as_a_bill():
    df = pair_refunds(frame([("2026-11-25", "UPI-ACME RESEARCH-x@axis", 1500, "debit", "Bills & utilities"),
                             ("2026-12-10", "UPI-ACME RESEARCH refund", 1500, "credit", "Bills & utilities")]))
    assert list(df.category) == ["Refunded purchase", "Refund"]


def test_own_money_moved_is_not_a_refund_even_after_a_payee_retag():
    df = pair_refunds(frame([("2026-05-07", "UPI-MR TEST PERSON-x@slc-SELF TRANSFER", 2000, "debit", "Subscriptions & digital"),
                             ("2026-05-25", "UPI-MR TEST PERSON-x@slc-SELF TRANSFER BACK", 2000, "credit", "Income: other")]))
    assert "Refund" not in set(df.category) and "Refunded purchase" not in set(df.category)
