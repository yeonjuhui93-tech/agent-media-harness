import subprocess
from pathlib import Path

import privacy_scan


def test_scan_text_flags_private_path():
    private_path = "/home/" + "alice" + "/project"
    text = f"private source lives under {private_path}"
    findings = privacy_scan.scan_text("note.txt", text, privacy_scan.TEXT_RULES)
    assert "unix-home-path" in findings


def test_scan_text_flags_secret_like_assignment():
    key_name = "api" + "_key"
    text = f'{key_name}: "abcdef123456"\n'
    findings = privacy_scan.scan_text("config.json", text, privacy_scan.TEXT_RULES)
    assert "secret-assignment" in findings


def test_scan_text_flags_bearer_header():
    header = "Author" + "ization"
    value = "Bea" + "rer abcdef123456"
    text = f"{header}: {value}"
    findings = privacy_scan.scan_text("headers.txt", text, privacy_scan.TEXT_RULES)
    assert "bearer-token" in findings


def test_scan_text_flags_sensitive_filename():
    findings = privacy_scan.scan_text(".env", "", privacy_scan.TEXT_RULES)
    assert "sensitive-filename" in findings


def test_staged_blob_scan_uses_index(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True, text=True)
    target = repo / "config.txt"
    key_name = "to" + "ken"
    target.write_text(f'{key_name} = "abcdef123456"\n', encoding="utf-8")
    subprocess.run(["git", "add", "config.txt"], cwd=repo, check=True, capture_output=True, text=True)
    target.write_text("clean now\n", encoding="utf-8")

    old_root = privacy_scan.ROOT
    try:
        privacy_scan.ROOT = repo
        problems = privacy_scan.scan_files(["config.txt"], staged_only=True)
    finally:
        privacy_scan.ROOT = old_root

    assert problems == [("config.txt", ["secret-assignment"])]


def test_staged_scan_skips_binary_media_before_decoding(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True, text=True)
    asset = repo / "asset.png"
    asset.write_bytes(b"\xff\xfe\x00\x00")
    subprocess.run(["git", "add", "asset.png"], cwd=repo, check=True, capture_output=True, text=True)

    old_root = privacy_scan.ROOT
    try:
        privacy_scan.ROOT = repo
        problems = privacy_scan.scan_files(["asset.png"], staged_only=True)
    finally:
        privacy_scan.ROOT = old_root

    assert problems == []
