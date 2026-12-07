import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import money_profile as P


def ids(tracker):
    return {r["id"] for grp in ("daily", "weekly", "monthly", "longterm") for r in tracker["routines"][grp]}


def test_minimal_profile_builds(tmp_path):
    f = tmp_path / "profile.json"
    f.write_text(json.dumps({"name": "Priya"}), encoding="utf-8")
    p = P.load_profile(f)
    t = P.tracker_from_profile(p)
    assert p["name"] == "Priya" and p["pause"]["label"] == "Pause spend"
    assert t["loans"] == [] and t["cards"] == [] and t["actions"] == [] and t["assets"] == {"items": []}
    assert t["weekly_spend_allowance"] == p["daily_limit"] * 7
    assert set(t["routines"]) >= {"daily", "weekly", "monthly", "longterm", "retired"}


def test_missing_file_gives_defaults(tmp_path):
    p = P.load_profile(tmp_path / "nope.json")
    assert p["name"] == "" and p["features"]["passbook"]["on"] is True


def test_no_salary_month_is_zero():
    t = P.tracker_from_profile(P.load_profile(None))
    sal = t["monthly_budget"]["income"][0]
    assert sal["name"] == "Salary" and sal["plan"] == 0


def test_empty_lines_hidden():
    p = P.load_profile(None)
    p["fixed"] = [{"name": "Rent", "amount": 0, "categories": ["Rent"]}, {"name": "Gym", "amount": 1500, "categories": ["Health"]}]
    names = [x["name"] for x in P.tracker_from_profile(p)["monthly_budget"]["fixed"]]
    assert names == ["Gym"]                                   # no loans -> no EMI line; rent 0 -> hidden


def test_emi_rule_uses_profile_loans():
    loans = [{"name": "Car loan", "emi": 12000}]
    row = lambda a, d="EMI 123 LOAN INSTALLMENT": {"kind": "debit", "amount": a, "description": d, "category": "Loan EMI / repayment"}
    assert P.emi_seen(row(12500), loans)
    assert P.emi_seen(row(10900), loans)
    assert not P.emi_seen(row(9000), loans)
    assert not P.emi_seen(row(12000), [])


def test_goal_picks_habits():
    base = P.load_profile(None)
    debt = P.tracker_from_profile({**base, "goal": "debt"})
    safety = P.tracker_from_profile({**base, "goal": "safety"})
    assert {"d-card", "m-emi"} <= ids(debt)
    assert "w-left" in ids(safety)


def test_goal_habits_follow_features():
    p = P.load_profile(None)
    p["goal"] = "debt"
    p["features"]["habits"] = {"on": False, "why": "streaks feel childish"}
    assert ids(P.tracker_from_profile(p)) == set()


def test_income_rules_from_profile():
    p = P.load_profile(None)
    p["salary"].update({"amount": 60000, "employer_words": ["ACME CORP"]})
    p["own_words"] = ["PRIYA SHARMA", "priya@okaxis"]
    assert P.income_category("NEFT CR-ACME CORP SAL NOV", 59000, p) == "Income: salary"
    assert P.income_category("NEFT CR-ACME CORP REIMB", 1200, p) == "Income: other"     # far below salary: not salary
    assert P.income_category("UPI-PRIYA SHARMA-priya@okaxis", 5000, p) == "Income: own money moved"
    assert P.income_category("UPI-SOMEONE ELSE", 5000, p) == "Income: other"


def test_pause_payees_regex():
    p = P.load_profile(None)
    p["pause"] = {"label": "Food delivery", "payees": ["SWIGGY", "ZOMATO"]}
    assert P.pause_rule(p) == ("Food delivery", "SWIGGY|ZOMATO")
    p["pause"]["payees"] = []
    assert P.pause_rule(p) is None


def test_feature_switch():
    p = P.load_profile(None)
    assert P.feature_on(p, "passbook")
    p["features"]["budget"] = {"on": False, "why": "I don't budget"}
    assert not P.feature_on(p, "budget")
    assert P.feature_on(p, "something-new")                    # unknown features default to on
