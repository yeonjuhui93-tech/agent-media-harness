#!/usr/bin/env python3
"""Verify a job folder end-to-end.

Reads <job_dir>/edit_plan.json and <job_dir>/manifest.json, then dispatches:
  - verify_video for each render_target with a non-null path
  - verify_capcut_draft for capcut_draft.path if present

Writes <job_dir>/verify_report.json with a structured summary and appends a
compact human-readable section to <job_dir>/evidence.md.

Exit code: 0 if every required sub-check PASS, 1 otherwise.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import verify_video as vv  # noqa: E402
import verify_capcut_draft as vc  # noqa: E402


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _resolve(path: str, job_dir: Path) -> Path:
    p = Path(path)
    if not p.is_absolute():
        p = (job_dir / p).resolve()
    return p


def verify_job(job_dir: Path) -> dict[str, Any]:
    edit_plan_path = job_dir / "edit_plan.json"
    manifest_path = job_dir / "manifest.json"
    if not edit_plan_path.exists():
        raise FileNotFoundError(f"missing edit_plan.json in {job_dir}")
    if not manifest_path.exists():
        raise FileNotFoundError(f"missing manifest.json in {job_dir}")

    edit_plan = _load_json(edit_plan_path)
    manifest = _load_json(manifest_path)

    summary: dict[str, Any] = {
        "job_dir": str(job_dir),
        "slug": edit_plan.get("slug"),
        "checked_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "videos": [],
        "drafts": [],
        "pass": True,
    }

    for target in edit_plan.get("render_targets") or []:
        if not isinstance(target, dict):
            continue
        raw_path = target.get("path")
        if not raw_path:
            continue
        vpath = _resolve(raw_path, job_dir)
        entry: dict[str, Any] = {
            "name": target.get("name"),
            "path": str(vpath),
        }
        if not vpath.exists():
            entry["pass"] = False
            entry["error"] = "missing file"
            summary["pass"] = False
        else:
            try:
                probe = vv.ffprobe_json(vpath)
            except RuntimeError as exc:
                entry["pass"] = False
                entry["error"] = f"ffprobe: {exc}"
                summary["pass"] = False
            else:
                info = vv.analyze(probe)
                decode_ok, decode_err = vv.decode_check(vpath)
                report = vv.build_report(
                    vpath,
                    info,
                    audio_required=bool(target.get("audio_required", True)),
                    min_duration=target.get("min_duration_s"),
                    max_duration=target.get("max_duration_s"),
                    width=target.get("width"),
                    height=target.get("height"),
                    decode_ok=decode_ok,
                    decode_err=decode_err,
                    contact_sheet=None,
                    contact_sheet_ok=True,
                    contact_sheet_err="",
                )
                entry.update({"pass": report["pass"], "report": report})
                if not report["pass"]:
                    summary["pass"] = False
        summary["videos"].append(entry)

    draft_cfg = edit_plan.get("capcut_draft") or {}
    if isinstance(draft_cfg, dict) and draft_cfg.get("path"):
        dpath = _resolve(draft_cfg["path"], job_dir)
        entry: dict[str, Any] = {"path": str(dpath)}
        if not dpath.is_dir():
            entry["pass"] = False
            entry["error"] = "draft dir missing"
            summary["pass"] = False
        else:
            report = vc.build_report(
                dpath,
                expect_scale=draft_cfg.get("expect_scale"),
                forbid_baked_final=bool(draft_cfg.get("forbid_baked_final")),
            )
            entry.update({"pass": report["pass"], "report": report})
            if not report["pass"]:
                summary["pass"] = False
        summary["drafts"].append(entry)

    summary["manifest_status"] = manifest.get("status")
    return summary


def write_outputs(job_dir: Path, summary: dict[str, Any]) -> None:
    rp = job_dir / "verify_report.json"
    rp.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    ev_path = job_dir / "evidence.md"
    lines = [
        "",
        f"## verify_job @ {summary['checked_at']}",
        f"- overall: {'PASS' if summary['pass'] else 'NOT PASS'}",
    ]
    for v in summary["videos"]:
        status = "PASS" if v.get("pass") else "NOT PASS"
        lines.append(f"- video {v.get('name')}: {status} ({v['path']})")
        if v.get("error"):
            lines.append(f"  - error: {v['error']}")
        elif v.get("report"):
            info = v["report"]["info"]
            lines.append(
                f"  - duration={info.get('duration_s')}, {info.get('width')}x{info.get('height')},"
                f" video={info.get('video_codec')}, audio={info.get('audio_codec')}"
            )
    for d in summary["drafts"]:
        status = "PASS" if d.get("pass") else "NOT PASS"
        lines.append(f"- draft: {status} ({d['path']})")
        if d.get("error"):
            lines.append(f"  - error: {d['error']}")
        elif d.get("report"):
            info = d["report"]["info"]
            lines.append(
                f"  - tracks={info.get('tracks')} media_total={info.get('media_total')}"
                f" missing={len(info.get('media_missing') or [])}"
            )
    if ev_path.exists():
        ev_path.write_text(
            ev_path.read_text(encoding="utf-8") + "\n".join(lines) + "\n",
            encoding="utf-8",
        )
    else:
        ev_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Verify a job folder end-to-end")
    p.add_argument("job_dir", help="path to job folder")
    args = p.parse_args(argv)
    job_dir = Path(args.job_dir).resolve()
    if not job_dir.is_dir():
        print(f"ERROR: not a directory: {job_dir}", file=sys.stderr)
        return 1
    try:
        summary = verify_job(job_dir)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    write_outputs(job_dir, summary)
    print(json.dumps({"job_dir": str(job_dir), "pass": summary["pass"]}, ensure_ascii=False))
    return 0 if summary["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
