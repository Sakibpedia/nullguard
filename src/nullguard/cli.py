"""Command-line interface for nullguard."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .checker import Finding, check_source

_SKIP_DIRS = frozenset(
    {".git", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache", "node_modules"}
)


def collect_python_files(paths: list[str]) -> list[Path]:
    """Expand files and directories into a sorted list of Python files."""
    files: list[Path] = []
    for raw in paths:
        path = Path(raw)
        if path.is_file():
            if path.suffix == ".py":
                files.append(path)
        elif path.is_dir():
            for child in path.rglob("*.py"):
                if any(part in _SKIP_DIRS for part in child.parts):
                    continue
                files.append(child)
        else:
            print(f"nullguard: path not found: {raw}", file=sys.stderr)
    return sorted(set(files))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="nullguard",
        description="Flag .get(key, default) results that can still be None.",
    )
    parser.add_argument("paths", nargs="*", default=["."], help="Python files or directories")
    parser.add_argument("--json", action="store_true", help="emit findings as JSON")
    args = parser.parse_args(argv)

    findings: list[Finding] = []
    for file in collect_python_files(args.paths):
        try:
            source = file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            print(f"nullguard: cannot read {file}: {exc}", file=sys.stderr)
            continue
        try:
            findings.extend(check_source(source, str(file)))
        except SyntaxError as exc:
            print(f"nullguard: cannot parse {file}: {exc}", file=sys.stderr)

    if args.json:
        print(
            json.dumps(
                [
                    {
                        "path": f.path,
                        "line": f.line,
                        "column": f.column,
                        "code": f.code,
                        "message": f.message,
                    }
                    for f in findings
                ],
                indent=2,
            )
        )
    else:
        for finding in findings:
            print(finding)
        if findings:
            print(f"nullguard: {len(findings)} finding(s)", file=sys.stderr)

    return 1 if findings else 0
