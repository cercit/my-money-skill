"""After the skill folder is in ~/.claude/skills/money: check Python, install packages, copy the agent in.

    python scripts/setup.py              # normal
    python scripts/setup.py --no-pip     # skip installing packages
    python scripts/setup.py --home DIR   # a different home folder (for tests)
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-pip", action="store_true")
    ap.add_argument("--home", default=str(Path.home()))
    a = ap.parse_args(argv)

    if sys.version_info < (3, 10):
        print(f"Python 3.10 or newer is needed; this is {sys.version.split()[0]}. Install it from python.org, then run this again.")
        return 1
    print(f"Python {sys.version.split()[0]}: ok")

    if not a.no_pip:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--user", "-q", "-r", str(ROOT / "requirements.txt")])
        if r.returncode:
            print("Installing packages failed. Check the internet connection, then run this again.")
            return 1
        print("Packages: ok")

    agents = Path(a.home) / ".claude" / "agents"
    agents.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "agents" / "money-coach.md", agents / "money-coach.md")
    print(f"Agent: copied to {agents}")

    for d in (ROOT / "statements", ROOT / "app" / "inbox"):
        d.mkdir(parents=True, exist_ok=True)
    print(f"Statements go in: {ROOT / 'statements'}")
    print("\nDone. Open Claude and type /money setup")
    return 0


if __name__ == "__main__":
    sys.exit(main())
