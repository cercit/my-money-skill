"""Leak guard: fail if any personal term appears in the repo.

    python scripts/leak_scan.py --terms PATH [--root PATH]

The term list lives OUTSIDE the repo, so the list itself never leaks. Terms match as whole words, any case.
Skips .git/ and binary files. Exit 0 = clean, 1 = hits (printed as file:line  term).
"""
import argparse
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules"}


def load_terms(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [t.strip() for t in lines if t.strip() and not t.strip().startswith("#")]


def _pattern(term):
    t = re.escape(term)
    left = r"\b" if term[0].isalnum() or term[0] == "_" else ""
    right = r"\b" if term[-1].isalnum() or term[-1] == "_" else ""
    return re.compile(left + t + right, re.IGNORECASE)


def _files(root):
    """In a git repo: what git would push (tracked + new, not ignored). Elsewhere: every file."""
    if (root / ".git").exists():
        import subprocess
        r = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=root, capture_output=True)
        if r.returncode == 0:                          # not a real repo: fall back to every file
            return sorted(root / f for f in r.stdout.decode("utf-8").split("\0") if f)
    return sorted(root.rglob("*"))


def scan(root, terms):
    root = Path(root)
    pats = [(t, _pattern(t)) for t in terms]
    hits = []
    for p in _files(root):
        if not p.is_file() or any(part in SKIP_DIRS for part in p.relative_to(root).parts):
            continue
        data = p.read_bytes()
        if b"\x00" in data[:8192]:                     # binary file
            continue
        text = data.decode("utf-8", errors="replace")
        rel = p.relative_to(root).as_posix()
        for n, line in enumerate(text.splitlines(), 1):
            for t, pat in pats:
                if pat.search(line):
                    hits.append((rel, n, t))
    return hits


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--terms", required=True)
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    a = ap.parse_args(argv)
    hits = scan(a.root, load_terms(a.terms))
    for f, n, t in hits:
        print(f"{f}:{n}  {t}")
    print(f"leak scan: {len(hits)} hit(s)")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
