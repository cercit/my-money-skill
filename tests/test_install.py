"""Step 6: the skill file, the money-coach agent, the how-to-use guide and the installer."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "scripts"))


def front(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert m, f"{path.name} needs a --- front block"
    return dict(re.findall(r"^(\w+):\s*(.+)$", m.group(1), re.M)), text


def test_skill_file():
    meta, text = front(ROOT / "SKILL.md")
    assert meta["name"] == "money" and len(meta["description"]) > 40
    for sub in ("setup", "update", "settings", "open"):
        assert f"/money {sub}" in text
    assert "references/onboarding.md" in text and "HOW-TO-USE.md" in text


def test_agent_is_locked_down():
    meta, text = front(ROOT / "agents" / "money-coach.md")
    assert meta["name"] == "money-coach"
    assert "WebFetch" not in meta.get("tools", "") and "Agent" not in meta.get("tools", "")
    for cmd in ("ingest.py", "notes.py", "auto_update.py"):
        assert cmd in text
    assert "inbox" in text
    low = text.lower()
    assert "password" in low and "read-only" in low and "one question" in low


def test_how_to_use_has_sample_questions():
    text = (ROOT / "HOW-TO-USE.md").read_text(encoding="utf-8")
    for q in ("Where did my money go this week?", "Can I afford", "Show my passbook", "Which card is due next?",
              "Turn off streaks", "/money setup", "/money settings", "Not on record"):
        assert q in text, q


def run_setup(home, *extra):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "setup.py"), "--home", str(home), "--no-pip", *extra],
                          capture_output=True, text=True, encoding="utf-8")


SKILL_DIRS = {"claude": (".claude", "skills", "money"), "codex": (".codex", "skills", "money"),
              "antigravity": (".gemini", "antigravity", "skills", "money")}


def test_setup_installs_into_every_tool_it_finds(tmp_path):
    for d in (".claude", ".codex", ".gemini"):
        (tmp_path / d).mkdir()
    r = run_setup(tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    for parts in SKILL_DIRS.values():
        text = tmp_path.joinpath(*parts, "SKILL.md").read_text(encoding="utf-8")
        assert "<skill>" not in text and "<python>" not in text
        assert ROOT.as_posix() in text and Path(sys.executable).as_posix() in text
        assert text.startswith("---\nname: money")
    agent = (tmp_path / ".claude" / "agents" / "money-coach.md").read_text(encoding="utf-8")
    assert "<skill>" not in agent and ROOT.as_posix() in agent
    assert not (tmp_path / ".codex" / "agents").exists()             # Codex and Antigravity follow the agent file from the skill
    for word in ("/money setup", "Codex", "Antigravity"):
        assert word in r.stdout


def test_setup_only_one_tool(tmp_path):
    for d in (".claude", ".codex"):
        (tmp_path / d).mkdir()
    assert run_setup(tmp_path, "--only", "codex").returncode == 0
    assert tmp_path.joinpath(*SKILL_DIRS["codex"], "SKILL.md").exists()
    assert not tmp_path.joinpath(*SKILL_DIRS["claude"], "SKILL.md").exists()


def test_setup_with_no_tool_says_what_to_install(tmp_path):
    r = run_setup(tmp_path)
    assert r.returncode == 1 and "Claude Code, Codex or Antigravity" in r.stdout


def test_skill_template_uses_placeholders():
    text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert '"<python>" "<skill>/app/run.py"' in text and "agents/money-coach.md" in text


def test_install_scripts_clone_to_my_money_then_run_setup():
    ps = (ROOT / "install.ps1").read_text(encoding="utf-8")
    sh = (ROOT / "install.sh").read_text(encoding="utf-8")
    for text in (ps, sh):
        assert "cercit/my-money-skill" in text and "setup.py" in text and "my-money" in text
    assert "python3" in sh
    if shutil.which("bash"):
        assert subprocess.run(["bash", "-n", str(ROOT / "install.sh")]).returncode == 0


def test_ingest_accepts_the_users_own_accounts(tmp_path, monkeypatch):
    import ingest
    prof = {"accounts": [{"id": "Kotak-Savings", "kind": "bank", "reader": "csv_map"},
                         {"id": "ICICI-Amazon", "kind": "card", "reader": "generic_pdf"}]}
    banks, cards = ingest.sources(prof)
    assert "Kotak-Savings" in banks and "ICICI-Amazon" in banks and cards == {"ICICI-Amazon"}
    old_banks, old_cards = ingest.sources({"accounts": []})          # no accounts in the profile: the old names still work
    assert "HDFC-Savings" in old_banks and "AxisCC" in old_cards


def test_daily_update_skips_phone_steps_when_phone_is_off():
    text = (ROOT / "app" / "auto_update.py").read_text(encoding="utf-8")
    assert 'feature_on(PROFILE, "phone")' in text
    assert "Windows Credential Manager" not in text
