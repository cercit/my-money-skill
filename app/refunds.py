"""Refunds cancel the payment they undo.

A credit is a refund when an earlier debit went to the same payee (same first two words of the name) for the
same amount (within ₹1), on or before the credit and at most 90 days earlier. Both rows are re-tagged:
    the credit -> "Refund"            (not income)
    the debit  -> "Refunded purchase" (not spending)
Each debit pays for at most one refund. Only credits tagged "Income: other..." or loose tags are replaced.
run.py calls pair_refunds right after the user's re-tags are applied.
"""
import pandas as pd

from overrides import payee_key

REFUND, REFUNDED = "Refund", "Refunded purchase"
WINDOW_DAYS = 90
LOOSE = {"Other", "UPI to people/shops", "Small UPI (≤₹200)"}      # tags a refund pair may replace on the debit


KEEP_IN = {"Income: salary", "Income: bonus", "Income: borrowing", "Income: card cash-out", "Income: own money moved", "Self transfers"}


KEEP_OUT = {"Self transfers", "Card bill payments", "Investing", "Loan EMI / repayment", "Card cash-out (CRED / wallet)"}


def _own(desc):
    """Money moved between the user's own accounts, read from the text (a payee re-tag can hide the category)."""
    import re
    from rules import RULES
    from money_profile import load_profile, _words
    pat = next(p for c, p in RULES if c == "Self transfers")
    own = _words(load_profile().get("own_words"))
    u = str(desc).upper()
    return bool(re.search(pat, u) or (own and re.search(own, u)))


def _replaceable_credit(cat):
    """Any credit except real income or own money: a payee re-tag meant for the payment (say "Bills") also lands on its refund."""
    return cat not in KEEP_IN


def pair_refunds(df):
    if df.empty:
        return df
    df = df.copy()
    keys = df.description.map(payee_key)
    used = set()
    own = df.description.map(_own)
    credits = df[(df.kind == "credit") & df.category.map(_replaceable_credit) & ~own].sort_values("date")
    for ci, c in credits.iterrows():
        k = keys[ci]
        if not k:
            continue
        cand = df[(df.kind == "debit") & ~df.category.isin(KEEP_OUT) & ~own & (keys == k) & ((df.amount - c.amount).abs() <= 1)
                  & (df.date <= c.date) & (df.date >= c.date - pd.Timedelta(days=WINDOW_DAYS))]
        cand = cand[~cand.index.isin(used)]
        if cand.empty:
            continue
        di = cand.date.idxmax()                       # the latest payment before the refund
        used.add(di)
        df.at[ci, "category"], df.at[di, "category"] = REFUND, REFUNDED
    if used:
        print(f"Refunds: {len(used)} matched to the payment they undo")
    return df
