"""Step 7: three made-up people. Each one goes through the whole path a new user takes: interview answers ->
onboard.py -> statements -> run.py in a fresh copy of the app -> budget totals that match, to the rupee."""
import csv
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import make_demo as D


@pytest.fixture(scope="module", params=D.PEOPLE)
def built(request, tmp_path_factory):
    dest = tmp_path_factory.mktemp(request.param)
    skill = D.try_demo(request.param, dest)
    return request.param, skill


def test_files_are_made(tmp_path):
    out = D.make("priya", tmp_path)
    stmts = sorted(p.name for p in (out / "statements").iterdir())
    assert stmts and all(n.endswith(".csv") for n in stmts)
    assert (out / "answers.json").exists() and (out / "expected.json").exists()
    assert json.loads((out / "answers.json").read_text(encoding="utf-8"))["privacy_ok"] is True


def test_same_seed_same_files(tmp_path):
    a, b = D.make("meena", tmp_path / "a"), D.make("meena", tmp_path / "b")
    for f in (a / "statements").iterdir():
        assert f.read_bytes() == (b / "statements" / f.name).read_bytes()


def test_budget_matches_to_the_rupee(built):
    person, skill = built
    expected = json.loads((skill / "expected.json").read_text(encoding="utf-8"))
    got = {m["month"]: m for m in D.budget_months(skill)}
    assert set(got) == set(expected), (person, sorted(got))
    for month, want in expected.items():
        g = got[month]
        assert (g["earned"], g["fixed_actual"], g["else_actual"], g["left"]) == \
               (want["earned"], want["fixed"], want["else"], want["left"]), (person, month, g)


def test_app_page_is_built(built):
    person, skill = built
    html = (skill / "dashboard.html").read_text(encoding="utf-8")
    assert "const T  =" in html and len(html) > 10000


def test_every_row_has_a_category(built):
    _, skill = built
    with open(skill / "output" / "transactions.csv", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert rows and all(r["category"] for r in rows)
