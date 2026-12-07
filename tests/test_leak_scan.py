import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from leak_scan import scan, load_terms, main


def test_scan_finds_term(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\nPAYEE = 'zorblex'\n", encoding="utf-8")
    assert scan(tmp_path, ["ZORBLEX"]) == [("a.py", 2, "ZORBLEX")]


def test_scan_ignores_git_dir(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("ZORBLEX", encoding="utf-8")
    assert scan(tmp_path, ["ZORBLEX"]) == []


def test_whole_words_only(tmp_path):
    (tmp_path / "a.md").write_text("isflat and QXZ report\n", encoding="utf-8")
    assert [h[2] for h in scan(tmp_path, ["QXZ", "flat"])] == ["QXZ"]


def test_skips_binary_files(tmp_path):
    (tmp_path / "pic.png").write_bytes(b"\x89PNG\x00\x00ZORBLEX")
    assert scan(tmp_path, ["ZORBLEX"]) == []


def test_terms_file_skips_comments_and_blanks(tmp_path):
    f = tmp_path / "terms.txt"
    f.write_text("# note\n\nZORBLEX\n  QUIMBY  \n", encoding="utf-8")
    assert load_terms(f) == ["ZORBLEX", "QUIMBY"]


def test_cli_exit_code(tmp_path, capsys):
    terms = tmp_path / "terms.txt"
    terms.write_text("ZORBLEX\n", encoding="utf-8")
    repo = tmp_path / "repo"; repo.mkdir()
    (repo / "ok.py").write_text("clean\n", encoding="utf-8")
    assert main(["--terms", str(terms), "--root", str(repo)]) == 0
    (repo / "bad.py").write_text("ZORBLEX\n", encoding="utf-8")
    assert main(["--terms", str(terms), "--root", str(repo)]) == 1
    out = capsys.readouterr().out
    assert "bad.py:1" in out and "ZORBLEX" in out


def test_git_ignored_files_skipped(tmp_path):
    import subprocess
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text("secret.txt\n", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("ZORBLEX\n", encoding="utf-8")
    (tmp_path / "new.py").write_text("ZORBLEX\n", encoding="utf-8")          # untracked but not ignored: still scanned
    assert [h[0] for h in scan(tmp_path, ["ZORBLEX"])] == ["new.py"]
