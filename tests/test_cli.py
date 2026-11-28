"""Tests for the command-line interface."""

import json
from pathlib import Path

from nullguard.cli import collect_python_files, main

_BAD = """def f(record):
    creds = record.get("credentials", {})
    return creds.get("token")
"""

_CLEAN = """def f(record):
    attrs = record.get("attributes", {}) or {}
    return attrs.get("token")
"""


def test_clean_file_exits_zero(capsys) -> None:
    assert main(["tests"]) == 0
    assert capsys.readouterr().out == ""


def test_bad_file_exits_one_and_prints_finding(tmp_path: Path, capsys) -> None:
    file = tmp_path / "bad.py"
    file.write_text(_BAD, encoding="utf-8")
    assert main([str(file)]) == 1
    output = capsys.readouterr()
    assert "bad.py:3:" in output.out
    assert "NG001" in output.out


def test_json_output(tmp_path: Path, capsys) -> None:
    file = tmp_path / "bad.py"
    file.write_text(_BAD, encoding="utf-8")
    assert main([str(file), "--json"]) == 1
    findings = json.loads(capsys.readouterr().out)
    assert len(findings) == 1
    assert findings[0]["code"] == "NG001"
    assert findings[0]["line"] == 3


def test_syntax_error_is_reported_but_does_not_crash(tmp_path: Path, capsys) -> None:
    file = tmp_path / "broken.py"
    file.write_text("def broken(:\n", encoding="utf-8")
    assert main([str(file)]) == 0
    assert "cannot parse" in capsys.readouterr().err


def test_collect_python_files_skips_cache_dirs(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "pkg").mkdir()
    good = tmp_path / "pkg" / "a.py"
    good.write_text(_CLEAN, encoding="utf-8")
    (tmp_path / ".git" / "ignored.py").write_text(_BAD, encoding="utf-8")
    (tmp_path / "__pycache__" / "ignored.py").write_text(_BAD, encoding="utf-8")
    assert collect_python_files([str(tmp_path)]) == [good]
