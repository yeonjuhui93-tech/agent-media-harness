#!/usr/bin/env python3
"""Verify a rendered video using ffprobe + ffmpeg.

Checks (configurable via flags):
  - ffprobe parses input
  - container duration is finite and > 0 (and within optional bounds)
  - at least one video stream
  - audio stream present iff --audio-required (default true)
  - width/height match optional --width/--height
  - decode pass: `ffmpeg -v error -i input -f null -` reports no errors
  - contact sheet generated at --contact-sheet (optional)

Exit code: 0 if all required checks PASS, 1 if any required check FAIL.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def ffprobe_json(path: Path, ffprobe: str = "ffprobe") -> dict[str, Any]:
    proc = _run([
        ffprobe,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ])
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {proc.stderr.strip()}")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"ffprobe returned invalid JSON: {exc}") from exc


def decode_check(path: Path, ffmpeg: str = "ffmpeg") -> tuple[bool, str]:
    proc = _run([ffmpeg, "-v", "error", "-i", str(path), "-f", "null", "-"])
    if proc.returncode != 0 or proc.stderr.strip():
        return False, proc.stderr.strip() or f"return code {proc.returncode}"
    return True, ""


def make_contact_sheet(
    path: Path,
    out: Path,
    fps: float = 0.5,
    tile: str = "4x4",
    scale_w: int = 320,
    ffmpeg: str = "ffmpeg",
) -> tuple[bool, str]:
    out.parent.mkdir(parents=True, exist_ok=True)
    vf = f"fps={fps},scale={scale_w}:-1,tile={tile}"
    proc = _run([
        ffmpeg,
        "-y",
        "-v",
        "error",
        "-i",
        str(path),
        "-vf",
        vf,
        "-frames:v",
        "1",
        str(out),
    ])
    if proc.returncode != 0 or not out.exists():
        return False, proc.stderr.strip() or f"return code {proc.returncode}"
    return True, ""


def analyze(probe: dict[str, Any]) -> dict[str, Any]:
    streams = probe.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = probe.get("format") or {}
    duration = fmt.get("duration")
    try:
        duration_f = float(duration) if duration is not None else None
    except (TypeError, ValueError):
        duration_f = None
    return {
        "duration_s": duration_f,
        "has_video": video is not None,
        "has_audio": audio is not None,
        "width": int(video["width"]) if video and "width" in video else None,
        "height": int(video["height"]) if video and "height" in video else None,
        "video_codec": video.get("codec_name") if video else None,
        "audio_codec": audio.get("codec_name") if audio else None,
    }


def build_report(
    path: Path,
    info: dict[str, Any],
    *,
    audio_required: bool,
    min_duration: float | None,
    max_duration: float | None,
    width: int | None,
    height: int | None,
    decode_ok: bool,
    decode_err: str,
    contact_sheet: Path | None,
    contact_sheet_ok: bool,
    contact_sheet_err: str,
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str = "", required: bool = True) -> None:
        checks.append({"name": name, "ok": bool(ok), "required": required, "detail": detail})

    add("has_video", info["has_video"], info.get("video_codec") or "")
    add(
        "has_audio",
        info["has_audio"] if audio_required else True,
        info.get("audio_codec") or ("not required" if not audio_required else "missing"),
        required=audio_required,
    )
    add(
        "duration_present",
        info["duration_s"] is not None and info["duration_s"] > 0,
        f"{info['duration_s']}",
    )
    if min_duration is not None:
        add(
            "min_duration",
            (info["duration_s"] or 0) >= min_duration,
            f"{info['duration_s']} >= {min_duration}",
        )
    if max_duration is not None:
        add(
            "max_duration",
            (info["duration_s"] or 0) <= max_duration,
            f"{info['duration_s']} <= {max_duration}",
        )
    if width is not None:
        add("width_match", info["width"] == width, f"{info['width']} == {width}")
    if height is not None:
        add("height_match", info["height"] == height, f"{info['height']} == {height}")
    add("decode_no_errors", decode_ok, decode_err)
    if contact_sheet is not None:
        add(
            "contact_sheet",
            contact_sheet_ok,
            contact_sheet_err or str(contact_sheet),
            required=False,
        )

    all_required_pass = all(c["ok"] for c in checks if c["required"])
    return {
        "input": str(path),
        "info": info,
        "checks": checks,
        "pass": all_required_pass,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Verify a rendered video")
    p.add_argument("input", help="path to video file")
    p.add_argument("--report", help="path to write JSON report")
    p.add_argument("--width", type=int, help="expected width")
    p.add_argument("--height", type=int, help="expected height")
    p.add_argument("--min-duration", type=float, help="minimum duration seconds")
    p.add_argument("--max-duration", type=float, help="maximum duration seconds")
    p.add_argument(
        "--audio-required",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="require an audio stream (default true)",
    )
    p.add_argument("--contact-sheet", help="write a JPG contact sheet to this path")
    p.add_argument("--cs-fps", type=float, default=0.5)
    p.add_argument("--cs-tile", default="4x4")
    p.add_argument("--cs-scale", type=int, default=320)
    p.add_argument("--ffmpeg", default="ffmpeg")
    p.add_argument("--ffprobe", default="ffprobe")
    args = p.parse_args(argv)

    path = Path(args.input)
    if not path.exists():
        print(f"ERROR: not found: {path}", file=sys.stderr)
        return 1
    if shutil.which(args.ffprobe) is None:
        print(f"ERROR: ffprobe not found in PATH: {args.ffprobe}", file=sys.stderr)
        return 1

    try:
        probe = ffprobe_json(path, args.ffprobe)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    info = analyze(probe)

    decode_ok, decode_err = decode_check(path, args.ffmpeg)

    contact_sheet_ok = True
    contact_sheet_err = ""
    contact_sheet_path: Path | None = None
    if args.contact_sheet:
        contact_sheet_path = Path(args.contact_sheet)
        contact_sheet_ok, contact_sheet_err = make_contact_sheet(
            path,
            contact_sheet_path,
            fps=args.cs_fps,
            tile=args.cs_tile,
            scale_w=args.cs_scale,
            ffmpeg=args.ffmpeg,
        )

    report = build_report(
        path,
        info,
        audio_required=args.audio_required,
        min_duration=args.min_duration,
        max_duration=args.max_duration,
        width=args.width,
        height=args.height,
        decode_ok=decode_ok,
        decode_err=decode_err,
        contact_sheet=contact_sheet_path,
        contact_sheet_ok=contact_sheet_ok,
        contact_sheet_err=contact_sheet_err,
    )

    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps({k: report[k] for k in ("input", "pass")}, ensure_ascii=False))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
