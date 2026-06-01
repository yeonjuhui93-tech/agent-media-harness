#!/usr/bin/env python3
"""Create a new job folder from templates.

Usage:
    python scripts/new_job.py --title "Demo vertical short" [--slug demo-short] [--root .]

The job folder is created under <root>/jobs/<YYYYMMDD-HHMMSS-slug>/ and seeded
with the template files plus assets/ renders/ contact_sheets/ capcut/ logs/.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
HARNESS_ROOT = SCRIPT_DIR.parent
TEMPLATE_DIR = HARNESS_ROOT / "templates" / "job"
SUBDIRS = ("assets", "renders", "contact_sheets", "capcut", "logs")


def slugify(text: str) -> str:
    text = text.strip().lower()
    text = re.sub(r"[\s/\\]+", "-", text)
    text = re.sub(r"[^a-z0-9\-_]", "", text)
    text = re.sub(r"-+", "-", text).strip("-")
    return text or "job"


def render_template(text: str, mapping: dict[str, str]) -> str:
    out = text
    for key, value in mapping.items():
        out = out.replace("{{" + key + "}}", value)
    return out


def render_json_template(text: str, mapping: dict[str, str]) -> str:
    """JSON-safe template rendering — write template placeholders as plain
    strings so json.loads succeeds after substitution."""
    rendered = render_template(text, mapping)
    json.loads(rendered)
    return rendered


def create_job(root: Path, title: str, slug: str | None, now: _dt.datetime | None = None) -> Path:
    now = now or _dt.datetime.now()
    stamp = now.strftime("%Y%m%d-%H%M%S")
    final_slug = slugify(slug or title)
    job_name = f"{stamp}-{final_slug}"
    jobs_dir = root / "jobs"
    jobs_dir.mkdir(parents=True, exist_ok=True)
    job_dir = jobs_dir / job_name
    if job_dir.exists():
        raise FileExistsError(f"job dir already exists: {job_dir}")
    job_dir.mkdir(parents=True)

    mapping = {
        "slug": final_slug,
        "created_at": now.isoformat(timespec="seconds"),
        "title": title,
    }

    for tmpl in sorted(TEMPLATE_DIR.iterdir()):
        if not tmpl.is_file():
            continue
        target = job_dir / tmpl.name
        text = tmpl.read_text(encoding="utf-8")
        if tmpl.suffix == ".json":
            text = render_json_template(text, mapping)
        else:
            text = render_template(text, mapping)
        target.write_text(text, encoding="utf-8")

    for sub in SUBDIRS:
        (job_dir / sub).mkdir()

    return job_dir


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Create a new video job folder")
    p.add_argument("--title", required=True, help="Human title for task.md")
    p.add_argument("--slug", help="Optional slug; derived from title if omitted")
    p.add_argument(
        "--root",
        default=str(HARNESS_ROOT),
        help="Project root that should contain a jobs/ folder (default: harness root)",
    )
    args = p.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        job_dir = create_job(root, args.title, args.slug)
    except FileExistsError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(str(job_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
