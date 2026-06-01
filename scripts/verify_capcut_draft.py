#!/usr/bin/env python3
"""Verify a CapCut draft folder.

Targets the Windows CapCut JSON-based draft layout. Designed to be tolerant of
schema drift — unknown fields produce warnings, never crashes.

Checks:
  - draft_content.json parses
  - draft_meta_info.json parses (if present)
  - root_meta_info.json parses (if present)
  - tracks counts (video/audio/text/effect/sticker) reported
  - media path references exist when resolvable as absolute Windows paths
    (also tries WSL /mnt/<letter>/ rewriting)
  - editable text materials exist (warns if zero)
  - optional --expect-scale <float>: any segment scale fields must match
  - optional --forbid-baked-final: warn/fail if the main source path looks like
    a rendered preview/final (heuristic on filename)
  - draft_content.json.bak hash matches draft_content.json (if present, info only)

Exit code: 0 if all required checks PASS, 1 otherwise.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable


BAKED_FINAL_PATTERNS = (
    re.compile(r"_final[._-]", re.IGNORECASE),
    re.compile(r"_preview[._-]", re.IGNORECASE),
    re.compile(r"export(ed)?", re.IGNORECASE),
    re.compile(r"rendered", re.IGNORECASE),
)


def _load_json(path: Path) -> tuple[Any, str | None]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data, None
    except FileNotFoundError:
        return None, "not found"
    except json.JSONDecodeError as exc:
        return None, f"json error: {exc}"
    except OSError as exc:
        return None, f"io error: {exc}"


def _sha256(path: Path) -> str | None:
    try:
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 16), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def _resolve_media(raw: str) -> Path | None:
    if not isinstance(raw, str) or not raw:
        return None
    candidates: list[Path] = [Path(raw)]
    m = re.match(r"^([A-Za-z]):[\\/](.+)$", raw)
    if m:
        drive, rest = m.group(1).lower(), m.group(2).replace("\\", "/")
        candidates.append(Path(f"/mnt/{drive}/{rest}"))
    for cand in candidates:
        try:
            if cand.exists():
                return cand
        except OSError:
            continue
    return None


def _walk(obj: Any) -> Iterable[Any]:
    yield obj
    if isinstance(obj, dict):
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


def collect_tracks(content: dict[str, Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    tracks = content.get("tracks") or []
    if isinstance(tracks, list):
        for t in tracks:
            if not isinstance(t, dict):
                continue
            ttype = t.get("type") or t.get("track_type") or "unknown"
            counts[str(ttype)] = counts.get(str(ttype), 0) + 1
    return counts


def collect_materials(content: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    materials = content.get("materials")
    if isinstance(materials, dict):
        for key, value in materials.items():
            if isinstance(value, list):
                out[key] = [v for v in value if isinstance(v, dict)]
    return out


def find_segment_scales(content: dict[str, Any]) -> list[float]:
    scales: list[float] = []
    seen: set[int] = set()
    for node in _walk(content):
        if not isinstance(node, dict):
            continue
        ident = id(node)
        if ident in seen:
            continue
        seen.add(ident)
        for key in ("scale", "scale_x", "scale_y"):
            v = node.get(key)
            if isinstance(v, (int, float)):
                scales.append(float(v))
            elif isinstance(v, dict):
                for sub in ("x", "y"):
                    sv = v.get(sub)
                    if isinstance(sv, (int, float)):
                        scales.append(float(sv))
    return scales


def find_media_paths(materials: dict[str, list[dict[str, Any]]]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for kind in ("videos", "audios", "images", "video", "audio", "image"):
        for item in materials.get(kind, []):
            path = item.get("path") or item.get("file_path")
            if isinstance(path, str) and path:
                out.append((kind, path))
    return out


def looks_baked(paths: list[tuple[str, str]]) -> list[str]:
    flagged: list[str] = []
    for _kind, raw in paths:
        for pat in BAKED_FINAL_PATTERNS:
            if pat.search(raw):
                flagged.append(raw)
                break
    return flagged


def build_report(draft_dir: Path, *, expect_scale: float | None, forbid_baked_final: bool,
                 scale_tol: float = 1e-3) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    info: dict[str, Any] = {"draft_dir": str(draft_dir)}

    def add(name: str, ok: bool, detail: str = "", required: bool = True) -> None:
        checks.append({"name": name, "ok": bool(ok), "required": required, "detail": detail})

    content_path = draft_dir / "draft_content.json"
    meta_path = draft_dir / "draft_meta_info.json"
    root_meta_path = draft_dir / "root_meta_info.json"
    bak_path = draft_dir / "draft_content.json.bak"
    tmp_path = draft_dir / "template-2.tmp"

    content, content_err = _load_json(content_path)
    add("draft_content_parsed", content is not None, content_err or "ok")

    if meta_path.exists():
        meta, meta_err = _load_json(meta_path)
        add("draft_meta_parsed", meta is not None, meta_err or "ok", required=True)
    if root_meta_path.exists():
        rmeta, rmeta_err = _load_json(root_meta_path)
        add("root_meta_parsed", rmeta is not None, rmeta_err or "ok", required=False)

    if not isinstance(content, dict):
        return {"draft_dir": str(draft_dir), "info": info, "checks": checks, "pass": False}

    info["id"] = content.get("id")
    duration = content.get("duration")
    info["duration"] = duration
    add(
        "duration_present",
        isinstance(duration, (int, float)) and duration > 0,
        f"duration={duration}",
        required=False,
    )

    tracks = collect_tracks(content)
    info["tracks"] = tracks
    add(
        "tracks_present",
        any(tracks.values()) if tracks else False,
        json.dumps(tracks, ensure_ascii=False) if tracks else "no tracks",
    )

    materials = collect_materials(content)
    info["materials_counts"] = {k: len(v) for k, v in materials.items()}
    text_count = len(materials.get("texts", []) or materials.get("text", []))
    info["text_material_count"] = text_count
    add(
        "text_materials_present",
        text_count > 0,
        f"text_materials={text_count}",
        required=False,
    )

    media = find_media_paths(materials)
    missing: list[str] = []
    for _kind, raw in media:
        if _resolve_media(raw) is None:
            missing.append(raw)
    info["media_total"] = len(media)
    info["media_missing"] = missing
    add(
        "media_paths_resolvable",
        len(missing) == 0,
        f"missing={len(missing)} of {len(media)}",
        required=True,
    )

    if expect_scale is not None:
        scales = find_segment_scales(content)
        info["scales"] = scales[:32]
        if not scales:
            add(
                "expect_scale",
                False,
                f"no scale fields found; expected {expect_scale}",
                required=True,
            )
        else:
            mismatches = [s for s in scales if abs(s - expect_scale) > scale_tol]
            add(
                "expect_scale",
                len(mismatches) == 0,
                f"mismatch={len(mismatches)} of {len(scales)} (expected {expect_scale})",
                required=True,
            )

    if forbid_baked_final:
        flagged = looks_baked(media)
        info["baked_final_flags"] = flagged
        add(
            "no_baked_final_source",
            len(flagged) == 0,
            f"flagged={len(flagged)}",
            required=True,
        )

    if bak_path.exists():
        c_hash = _sha256(content_path)
        b_hash = _sha256(bak_path)
        info["bak_matches"] = bool(c_hash and b_hash and c_hash == b_hash)
        add("bak_present", True, f"matches={info['bak_matches']}", required=False)
    if tmp_path.exists():
        info["template_tmp_hash"] = _sha256(tmp_path)
        add("template_tmp_present", True, "found template-2.tmp", required=False)

    all_required_pass = all(c["ok"] for c in checks if c["required"])
    return {
        "draft_dir": str(draft_dir),
        "info": info,
        "checks": checks,
        "pass": all_required_pass,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Verify a CapCut draft folder")
    p.add_argument("draft_dir", help="path to the draft folder (contains draft_content.json)")
    p.add_argument("--report", help="write JSON report here")
    p.add_argument("--expect-scale", type=float, help="expected segment scale value")
    p.add_argument(
        "--forbid-baked-final",
        action="store_true",
        help="fail if main source path looks like a rendered preview/final",
    )
    args = p.parse_args(argv)

    draft_dir = Path(args.draft_dir)
    if not draft_dir.is_dir():
        print(f"ERROR: not a directory: {draft_dir}", file=sys.stderr)
        return 1

    report = build_report(
        draft_dir,
        expect_scale=args.expect_scale,
        forbid_baked_final=args.forbid_baked_final,
    )
    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps({"draft_dir": str(draft_dir), "pass": report["pass"]}, ensure_ascii=False))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
