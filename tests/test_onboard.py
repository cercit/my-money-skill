"""Step 5: the /money setup interview. Claude asks the questions (references/onboarding.md), saves the answers
to a file, and scripts/onboard.py checks them and writes profile.json."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "scripts"))
import money_profile as P
import onboard as O

TODAY = "2026-12-08"


def ok(**kw):
    return {"privacy_ok": True, **kw}


def test_skip_everything_gives_a_working_profile(tmp_path):
    skip_all = ok(name="skip", wants="skip", goal="skip", tone="skip",
                  features={f: {"choice": "skip"} for f in P.FEATURES},
                  facts={k: "skip" for k in O.FACT_NEEDS}, accounts="skip", start_balance="skip")
    p, notes = O.build_profile(skip_all, today=TODAY)
    assert p["features"] == P.DEFAULTS["features"]
    assert p["start_balance"] is None and p["wants"] == [] and p["accounts"] == []
    out = tmp_path / "profile.json"
    out.write_text(json.dumps(p), encoding="utf-8")
    t = P.tracker_from_profile(P.load_profile(out))          # the rest of the app accepts it
    assert t["features"]["passbook"]["on"] is True
    assert "Passbook" in O.playback(p)


def test_dont_want_with_a_why_is_saved_and_sets_the_tone():
    p, _ = O.build_profile(ok(features={"habits": {"choice": "dont", "why": "streaks feel childish"}}), today=TODAY)
    assert p["features"]["habits"] == {"on": False, "why": "streaks feel childish"}
    assert p["tone"] == "straight"
    assert "streaks feel childish" in O.playback(p)


def test_dont_want_without_a_why_is_sent_back():
    with pytest.raises(O.OnboardError, match="habits"):
        O.build_profile(ok(features={"habits": {"choice": "dont"}}), today=TODAY)


def test_dont_want_why_can_be_skipped():
    p, _ = O.build_profile(ok(features={"budget": {"choice": "dont", "why": "skip"}}), today=TODAY)
    assert p["features"]["budget"] == {"on": False, "why": ""}


def test_unsure_keeps_the_default():
    p, _ = O.build_profile(ok(features={"budget": {"choice": "unsure"}, "phone": {"choice": "unsure"}}), today=TODAY)
    assert p["features"]["budget"]["on"] is True and p["features"]["phone"]["on"] is False


def test_passbook_cannot_be_turned_off():
    p, notes = O.build_profile(ok(features={"passbook": {"choice": "dont", "why": "no need"}}), today=TODAY)
    assert p["features"]["passbook"]["on"] is True
    assert any("passbook" in n.lower() for n in notes)


def test_no_privacy_yes_no_profile():
    with pytest.raises(O.OnboardError, match="privacy"):
        O.build_profile({"privacy_ok": False}, today=TODAY)


def test_facts_only_for_features_that_are_on():
    a = ok(features={"budget": {"choice": "dont", "why": "I know my budget"}, "debt": {"choice": "dont", "why": "no loans"}},
           facts={"salary": {"amount": 60000}, "loans": [{"name": "Car", "emi": 9000}], "daily_limit": 400})
    p, notes = O.build_profile(a, today=TODAY)
    assert p["salary"]["amount"] == 0 and p["loans"] == []
    assert p["daily_limit"] == 400                            # habits and nudges are still on
    assert any("salary" in n for n in notes) and any("loans" in n for n in notes)


def test_amounts_in_rupee_words_are_read():
    p, _ = O.build_profile(ok(facts={"salary": {"amount": "₹60,000", "day": 1}, "daily_limit": "400"},
                              start_balance={"balance": "42,000"}), today=TODAY)
    assert p["salary"]["amount"] == 60000 and p["daily_limit"] == 400
    assert p["start_balance"] == {"date": TODAY, "balance": 42000}
    assert "₹42,000" in O.playback(p)


def test_bad_amount_names_the_question():
    with pytest.raises(O.OnboardError, match="daily_limit"):
        O.build_profile(ok(facts={"daily_limit": "a lot"}), today=TODAY)


def test_passwords_are_refused_anywhere():
    for a in (ok(accounts=[{"id": "HDFC-Card", "kind": "card", "reader": "hdfccc_pdf", "password": "x"}]),
              ok(facts={"dob": "x"})):
        with pytest.raises(O.OnboardError, match="password"):
            O.build_profile(a, today=TODAY)


def test_accounts_are_checked():
    p, _ = O.build_profile(ok(accounts=[{"id": "HDFC-Savings", "kind": "bank", "reader": "hdfc_xls"},
                                        {"id": "Kotak", "kind": "bank", "reader": "csv_map"}]), today=TODAY)
    assert [a["id"] for a in p["accounts"]] == ["HDFC-Savings", "Kotak"]
    assert p["main_bank"] == "HDFC-Savings"                   # the first bank, unless they name one
    with pytest.raises(O.OnboardError, match="reader"):
        O.build_profile(ok(accounts=[{"id": "X", "kind": "bank", "reader": "nope"}]), today=TODAY)
    with pytest.raises(O.OnboardError, match="last4"):
        O.build_profile(ok(accounts=[{"id": "C", "kind": "card", "reader": "generic_pdf", "last4": "12"}]), today=TODAY)


def test_main_checks_then_writes_and_will_not_overwrite(tmp_path, capsys):
    ans, out = tmp_path / "answers.json", tmp_path / "profile.json"
    ans.write_text(json.dumps(ok(wants=["save for a bike"])), encoding="utf-8")
    assert O.main([str(ans), "--out", str(out), "--check"]) == 0 and not out.exists()
    assert "save for a bike" in capsys.readouterr().out
    assert O.main([str(ans), "--out", str(out)]) == 0 and out.exists()
    assert O.main([str(ans), "--out", str(out)]) == 1                       # already there
    assert O.main([str(ans), "--out", str(out), "--replace"]) == 0


def test_main_privacy_no_writes_nothing(tmp_path):
    ans, out = tmp_path / "answers.json", tmp_path / "profile.json"
    ans.write_text(json.dumps({"privacy_ok": False}), encoding="utf-8")
    assert O.main([str(ans), "--out", str(out)]) == 1 and not out.exists()


def test_update_changes_only_what_was_answered(tmp_path):
    out = tmp_path / "profile.json"
    first, _ = O.build_profile(ok(name="Priya", facts={"daily_limit": 400}), today=TODAY)
    out.write_text(json.dumps(first), encoding="utf-8")
    ans = tmp_path / "answers.json"
    ans.write_text(json.dumps(ok(features={"habits": {"choice": "dont", "why": "too much"}})), encoding="utf-8")
    assert O.main([str(ans), "--out", str(out), "--update"]) == 0
    p = json.loads(out.read_text(encoding="utf-8"))
    assert p["name"] == "Priya" and p["daily_limit"] == 400 and p["features"]["habits"]["on"] is False
