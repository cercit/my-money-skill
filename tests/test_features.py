"""Step 4: the features in profile.json turn modules (build_dashboard.py) and panels (template.html) on and off."""
import json
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
import money_profile as P
import build_dashboard as B

ONLY_PASSBOOK = {f: {"on": f == "passbook", "why": "test"} for f in P.FEATURES}
TX_HEAD = "date,description,amount,source,kind,category,month\n"
TX_ROWS = ("2026-12-01,SALARY ACME,60000,HDFC-Savings,credit,Income: salary,2026-12\n"
           "2026-12-02,SWIGGY,450,HDFC-Savings,debit,Food delivery,2026-12\n")


def built_tracker(tmp_path, monkeypatch, features):
    """Run the real build on two rows and return the tracker the page receives."""
    p = P.load_profile(None)
    p["features"] = features
    t = P.tracker_from_profile(p)
    (tmp_path / "tracker.json").write_text(json.dumps(t), encoding="utf-8")
    (tmp_path / "tx.csv").write_text(TX_HEAD + TX_ROWS, encoding="utf-8")
    monkeypatch.setattr(B, "TRACKER", tmp_path / "tracker.json")
    monkeypatch.setattr(B, "TX_CSV", tmp_path / "tx.csv")
    monkeypatch.setattr(B, "OUT", tmp_path / "out.html")
    B.build()
    html = (tmp_path / "out.html").read_text(encoding="utf-8")
    m = re.search(r"const T  = (\{.*?\});\n", html)
    return json.loads(m.group(1)), html


def test_skip_list_everything_off_but_passbook():
    off = B.modules_off({"features": ONLY_PASSBOOK})
    assert off >= {"investments", "card_statements", "budget_sim", "budget2", "gaps"}
    assert "ledger" not in off                      # the passbook lives in the ledger


def test_skip_list_all_on():
    on = {f: {"on": True, "why": ""} for f in P.FEATURES}
    assert B.modules_off({"features": on}) == set()


def test_old_tracker_without_features_keeps_everything():
    assert B.modules_off({}) == set()


def test_build_only_passbook(tmp_path, monkeypatch):
    T, html = built_tracker(tmp_path, monkeypatch, ONLY_PASSBOOK)
    for k in ("investments", "budget_sim", "budget2"):
        assert k not in T, k
    assert T["features"]["passbook"]["on"] is True and T["features"]["budget"]["on"] is False
    assert all(not T["routines"][g] for g in ("daily", "weekly", "monthly", "longterm"))   # habits off
    if "ledger" in T:
        assert T["ledger"].get("open_gaps") == []    # gaps off: the passbook stays, the gap questions go


def test_build_all_on_keeps_modules(tmp_path, monkeypatch):
    on = {f: {"on": True, "why": ""} for f in P.FEATURES}
    T, _ = built_tracker(tmp_path, monkeypatch, on)
    assert "budget_sim" in T and "budget2" in T


def test_template_marks_every_panel_feature():
    html = (APP / "template.html").read_text(encoding="utf-8")
    marked = set(re.findall(r'data-feat="([a-z_]+)"', html))
    assert marked >= {"budget", "debt", "cards", "habits", "investments", "phone"}
    assert marked <= set(P.FEATURES)
    assert "function applyFeatures" in html


def test_template_has_no_personal_leftovers():
    html = (APP / "template.html").read_text(encoding="utf-8")
    assert "Axis EMI" not in html
    assert "75000" not in html and "75,000" not in html
    assert "||1600" not in html
    assert not re.search(r"\bcoins?\b", html, re.I), re.findall(r".{30}\bcoins?\b.{30}", html, re.I)[:5]
    assert "source==='HDFC-Savings'" not in html and "HDFC balance" not in html and "HDFC passbook" not in html
    assert "if(!FEAT('habits')) return;" in html                     # no check-in points when habits are off
