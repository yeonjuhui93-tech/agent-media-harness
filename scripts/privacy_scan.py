#!/usr/bin/env python3
"""Scan repository files for private paths, credentials, and unsafe artifacts.

This is a lightweight guard for public OSS publishing. It intentionally errs on
caution and can scan either the working tree or the exact staged Git index.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCAL_DENYLIST = ROOT / ".privacy-denylist.local"

SKIP_DIRS = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".venv",
    "venv",
    "dist",
    "build",
}

SKIP_EXTS = {
    ".mp4",
    ".mov",
    ".mkv",
    ".wav",
    ".mp3",
    ".aac",
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".gif",
    ".zip",
    ".tar",
    ".gz",
    ".7z",
}

SENSITIVE_FILENAMES = re.compile(
    r"(?i)(^|[/\\])(?:\.env(?:\..*)?|.*cookie.*|.*session.*|.*credential.*|"
    r".*secret.*|.*token.*|id_rsa|.*\.pem|.*\.key)$"
)


@dataclass(frozen=True)
class Rule:
    name: str
    pattern: re.Pattern[str]


TEXT_RULES = [
    Rule("unix-home-path", re.compile(r"/home/[A-Za-z0-9._-]+\b")),
    Rule("windows-user-path", re.compile(r"[A-Za-z]:\\\\Users\\\\[^\\\s]+", re.IGNORECASE)),
    Rule("wsl-windows-user-path", re.compile(r"/mnt/[a-z]/Users/[^/\s]+", re.IGNORECASE)),
    Rule("telegram-deep-link", re.compile(r"tg://user\?id=", re.IGNORECASE)),
    Rule(
        "secret-assignment",
        re.compile(
            r"(?i)(['\"]?(?:api[_-]?key|secret|password|passwd|token|access[_-]?token)"
            r"['\"]?\s*[:=]\s*['\"][^'\"]{8,}['\"]|"
            r"(?:api[_-]?key|secret|password|passwd|token|access[_-]?token)\s*[:=]\s*\S{8,})"
        ),
    ),
    Rule("bearer-token", re.compile(r"(?i)Authorization\s*[:=]\s*['\"]?Bearer\s+[A-Za-z0-9._~+/=-]{12,}")),
    Rule("github-token", re.compile(r"gh[opsu]_[A-Za-z0-9_]{20,}")),
    Rule("aws-access-key", re.compile(r"AKIA[0-9A-Z]{16}")),
]


def run_git(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def relative_name(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def should_skip_name(name: str) -> bool:
    path = Path(name)
    if any(part in SKIP_DIRS for part in path.parts):
        return True
    return path.suffix.lower() in SKIP_EXTS


def working_tree_files() -> list[str]:
    proc = run_git(["ls-files", "--cached", "--others", "--exclude-standard"])
    if proc.returncode != 0:
        print(proc.stderr.strip(), file=sys.stderr)
        raise SystemExit(proc.returncode)
    return [line for line in proc.stdout.splitlines() if line.strip()]


def staged_files() -> list[str]:
    proc = run_git(["diff", "--cached", "--name-only", "--diff-filter=ACMRT"])
    if proc.returncode != 0:
        print(proc.stderr.strip(), file=sys.stderr)
        raise SystemExit(proc.returncode)
    return [line for line in proc.stdout.splitlines() if line.strip()]


def read_working_tree(name: str) -> str | None:
    path = ROOT / name
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None
    except OSError:
        return None


def read_staged_blob(name: str) -> str | None:
    proc = run_git(["show", f":{name}"])
    if proc.returncode != 0:
        return None
    try:
        proc.stdout.encode("utf-8").decode("utf-8")
    except UnicodeDecodeError:
        return None
    return proc.stdout


def load_local_rules() -> list[Rule]:
    if not LOCAL_DENYLIST.exists():
        return []
    rules: list[Rule] = []
    for idx, raw in enumerate(LOCAL_DENYLIST.read_text(encoding="utf-8").splitlines(), 1):
        item = raw.strip()
        if not item or item.startswith("#"):
            continue
        rules.append(Rule(f"local-denylist-{idx}", re.compile(re.escape(item), re.IGNORECASE)))
    return rules


def scan_text(name: str, text: str | None, rules: list[Rule]) -> list[str]:
    findings: list[str] = []
    if SENSITIVE_FILENAMES.search(name):
        findings.append("sensitive-filename")
    if should_skip_name(name) or text is None:
        return findings
    for rule in rules:
        if rule.pattern.search(text):
            findings.append(rule.name)
    return findings


def scan_files(names: list[str], *, staged_only: bool) -> list[tuple[str, list[str]]]:
    rules = [*TEXT_RULES, *load_local_rules()]
    problems: list[tuple[str, list[str]]] = []
    for name in names:
        if should_skip_name(name):
            findings = scan_text(name, None, rules)
        else:
            text = read_staged_blob(name) if staged_only else read_working_tree(name)
            findings = scan_text(name, text, rules)
        if findings:
            problems.append((name, findings))
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan public repo for private data")
    parser.add_argument("--staged-only", action="store_true", help="scan exact staged Git index blobs")
    args = parser.parse_args(argv)

    names = staged_files() if args.staged_only else working_tree_files()
    problems = scan_files(names, staged_only=args.staged_only)

    if problems:
        print("PRIVACY SCAN FAILED")
        for rel, findings in problems:
            print(f"- {rel}: {', '.join(findings)}")
        return 1

    print("PRIVACY SCAN PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
