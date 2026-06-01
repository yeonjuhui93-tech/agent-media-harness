import datetime as _dt
import json
from pathlib import Path

import pytest

import new_job
import verify_job as vj


def _setup_job(tmp_path: Path) -> Path:
    now = _dt.datetime(2026, 5, 13, 5, 0, 0)
    return new_job.create_job(tmp_path, "vj smoke", "vj-smoke", now=now)


def test_verify_job_handles_missing_render_target(tmp_path: Path):
    job_dir = _setup_job(tmp_path)
    summary = vj.verify_job(job_dir)
    assert summary["videos"] == []
    assert summary["drafts"] == []
    assert summary["pass"] is True


def test_verify_job_flags_missing_render_file(tmp_path: Path):
    job_dir = _setup_job(tmp_path)
    plan_path = job_dir / "edit_plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan["render_targets"][0]["path"] = "renders/does-not-exist.mp4"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    summary = vj.verify_job(job_dir)
    assert summary["pass"] is False
    assert summary["videos"][0]["error"] == "missing file"


def test_verify_job_writes_outputs(tmp_path: Path):
    job_dir = _setup_job(tmp_path)
    summary = vj.verify_job(job_dir)
    vj.write_outputs(job_dir, summary)
    report_path = job_dir / "verify_report.json"
    assert report_path.exists()
    reloaded = json.loads(report_path.read_text(encoding="utf-8"))
    assert reloaded["slug"] == "vj-smoke"
    evidence = (job_dir / "evidence.md").read_text(encoding="utf-8")
    assert "verify_job @" in evidence


def test_verify_job_with_synthetic_draft(tmp_path: Path):
    job_dir = _setup_job(tmp_path)
    draft_dir = job_dir / "capcut" / "draft"
    draft_dir.mkdir()
    asset = job_dir / "assets" / "video.mp4"
    asset.write_bytes(b"\x00")
    (draft_dir / "draft_content.json").write_text(
        json.dumps(
            {
                "id": "d1",
                "duration": 1000,
                "tracks": [{"type": "video"}],
                "materials": {"videos": [{"path": str(asset)}]},
            }
        ),
        encoding="utf-8",
    )
    (draft_dir / "draft_meta_info.json").write_text("{}", encoding="utf-8")

    plan_path = job_dir / "edit_plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan["capcut_draft"] = {
        "path": "capcut/draft",
        "expect_scale": None,
        "forbid_baked_final": False,
    }
    plan["render_targets"] = []
    plan_path.write_text(json.dumps(plan), encoding="utf-8")

    summary = vj.verify_job(job_dir)
    assert len(summary["drafts"]) == 1
    assert summary["drafts"][0]["pass"] is True
    assert summary["pass"] is True
