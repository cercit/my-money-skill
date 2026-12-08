"""Run once after the my-money folder is on the laptop (install.ps1 / install.sh do this for you).

1. Checks Python is 3.10 or newer.
2. Makes a Python environment inside this folder (.venv) and installs the packages into it.
   (A Mac refuses plain `pip install`; this way nothing touches the system Python.)
3. Adds the `money` skill to every AI tool it finds, with this folder and that Python written in:
     Claude Code   ~/.claude/skills/money/SKILL.md  + ~/.claude/agents/money-coach.md
     Codex         ~/.codex/skills/money/SKILL.md
     Antigravity   ~/.gemini/antigravity/skills/money/SKILL.md

    python scripts/setup.py                      # normal
    python scripts/setup.py --only codex         # just one tool (claude, codex, antigravity)
    python scripts/setup.py --no-pip             # skip the environment and packages (tests)
    python scripts/setup.py --home DIR           # a different home folder (tests)
"""
import argparse
import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

TOOLS = {
    # name: (folder that shows the tool is installed, skill folder under home, how to start)
    "claude": (".claude", (".claude", "skills", "money"), "Claude Code: type /money setup"),
    "codex": (".codex", (".codex", "skills", "money"), "Codex: type $money setup (or ask \"set up my money app\")"),
    "antigravity": (".gemini", (".gemini", "antigravity", "skills", "money"), "Antigravity: ask \"set up my money app\""),
}


def venv_python():
    return ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def make_env():
    """The Python every command will use. Returns its path, or None if the packages could not be installed."""
    py = venv_python()
    if not py.exists():
        print("Making a Python environment in this folder...")
        venv.EnvBuilder(with_pip=True).create(ROOT / ".venv")
    print("Installing packages (a minute or two the first time)...")
    r = subprocess.run([str(py), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", str(ROOT / "requirements.txt")])
    return py if r.returncode == 0 else None


def bake(text, py):
    root, py = ROOT.as_posix(), Path(py).as_posix()
    return text.replace("<skill>", root).replace("<python>", py).replace("~/.claude/skills/money", root)


def install(tool, home, py):
    _, parts, _ = TOOLS[tool]
    dest = Path(home).joinpath(*parts)
    if dest.resolve() == ROOT:
        print(f"  {tool}: skipped, the app itself sits in that folder. Move it to {Path(home) / 'my-money'} and run this again.")
        return False
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "SKILL.md").write_text(bake((ROOT / "SKILL.md").read_text(encoding="utf-8"), py), encoding="utf-8")
    if tool == "claude":
        agents = Path(home) / ".claude" / "agents"
        agents.mkdir(parents=True, exist_ok=True)
        (agents / "money-coach.md").write_text(bake((ROOT / "agents" / "money-coach.md").read_text(encoding="utf-8"), py),
                                               encoding="utf-8")
    print(f"  {tool}: skill added in {dest}")
    return True


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-pip", action="store_true")
    ap.add_argument("--home", default=str(Path.home()))
    ap.add_argument("--only", action="append", choices=list(TOOLS))
    a = ap.parse_args(argv)
    home = Path(a.home)

    if sys.version_info < (3, 10):
        print(f"Python 3.10 or newer is needed; this is {sys.version.split()[0]}. Install it from python.org, then run this again.")
        return 1
    print(f"Python {sys.version.split()[0]}: ok")

    tools = a.only or [t for t, (marker, _, _) in TOOLS.items() if (home / marker).is_dir()]
    if not tools:
        print("No AI tool found. Install Claude Code, Codex or Antigravity, open it once, then run this again.")
        return 1

    py = Path(sys.executable)
    if not a.no_pip:
        py = make_env()
        if not py:
            print("Installing packages failed. Check the internet connection, then run this again.")
            return 1
        print("Packages: ok")

    done = [t for t in tools if install(t, home, py)]
    if not done:
        return 1
    for d in (ROOT / "statements", ROOT / "app" / "inbox"):
        d.mkdir(parents=True, exist_ok=True)
    print(f"\nYour money folder: {ROOT}")
    print(f"Statements go in:  {ROOT / 'statements'}")
    print("\nDone. To start:")
    for t in done:
        print(f"  {TOOLS[t][2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
