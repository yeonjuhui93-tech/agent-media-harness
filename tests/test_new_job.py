import datetime as _dt
import json
from pathlib import Path

import new_job


def test_slugify_basic():
    assert new_job.slugify("Demo vertical short") == "demo-vertical-short"
    assert new_job.slugify("Hello / World") == "hello-world"
    assert new_job.slugify("") == "job"
    assert new_job.slugify("a_b_C") == "a_b_c"


def test_create_job_creates_expected_layout(tmp_path: Path):
    now = _dt.datetime(2026, 5, 13, 4, 57, 8)
    job_dir = new_job.create_job(tmp_path, "smoke test", "smoke", now=now)
    assert job_dir.name == "20260513-045708-smoke"
    assert job_dir.parent.name == "jobs"

    for name in (
        "task.md",
        "todo.md",
        "edit_plan.json",
        "manifest.json",
        "evidence.md",
        "failures.md",
    ):
        assert (job_dir / name).exists(), f"missing {name}"

    for sub in new_job.SUBDIRS:
        assert (job_dir / sub).is_dir(), f"missing dir {sub}"

    edit_plan = json.loads((job_dir / "edit_plan.json").read_text(encoding="utf-8"))
    assert edit_plan["slug"] == "smoke"
    assert edit_plan["created_at"].startswith("2026-05-13")

    manifest = json.loads((job_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["slug"] == "smoke"
    assert manifest["status"] == "open"

    task_md = (job_dir / "task.md").read_text(encoding="utf-8")
    assert "smoke" in task_md
    assert "{{slug}}" not in task_md
    assert "{{title}}" not in task_md


def test_create_job_refuses_duplicate(tmp_path: Path):
    now = _dt.datetime(2026, 5, 13, 4, 57, 8)
    new_job.create_job(tmp_path, "dup", "dup", now=now)
    try:
        new_job.create_job(tmp_path, "dup", "dup", now=now)
    except FileExistsError:
        return
    raise AssertionError("expected FileExistsError")
