import json
from pathlib import Path

import verify_capcut_draft as vc


def _draft(tmp_path: Path, content: dict) -> Path:
    d = tmp_path / "draft"
    d.mkdir()
    (d / "draft_content.json").write_text(json.dumps(content), encoding="utf-8")
    (d / "draft_meta_info.json").write_text(json.dumps({"draft_id": "abc"}), encoding="utf-8")
    return d


def test_handles_minimal_draft(tmp_path: Path):
    d = _draft(tmp_path, {"id": "x", "duration": 0, "tracks": [], "materials": {}})
    report = vc.build_report(d, expect_scale=None, forbid_baked_final=False)
    names = {c["name"]: c for c in report["checks"]}
    assert names["draft_content_parsed"]["ok"] is True
    assert names["draft_meta_parsed"]["ok"] is True
    assert names["tracks_present"]["ok"] is False
    assert report["pass"] is False


def test_passes_with_basic_tracks_and_resolvable_media(tmp_path: Path):
    asset = tmp_path / "a.mp4"
    asset.write_bytes(b"\x00")
    content = {
        "id": "ok",
        "duration": 3000,
        "tracks": [
            {"type": "video", "segments": []},
            {"type": "audio", "segments": []},
            {"type": "text", "segments": []},
        ],
        "materials": {
            "videos": [{"path": str(asset)}],
            "audios": [],
            "texts": [{"id": "t1"}],
        },
    }
    d = _draft(tmp_path, content)
    report = vc.build_report(d, expect_scale=None, forbid_baked_final=False)
    names = {c["name"]: c for c in report["checks"]}
    assert names["tracks_present"]["ok"] is True
    assert names["media_paths_resolvable"]["ok"] is True
    assert report["pass"] is True


def test_flags_missing_media(tmp_path: Path):
    content = {
        "id": "miss",
        "duration": 1000,
        "tracks": [{"type": "video"}],
        "materials": {"videos": [{"path": "Z:/does/not/exist.mp4"}]},
    }
    d = _draft(tmp_path, content)
    report = vc.build_report(d, expect_scale=None, forbid_baked_final=False)
    media_check = next(c for c in report["checks"] if c["name"] == "media_paths_resolvable")
    assert media_check["ok"] is False
    assert report["pass"] is False


def test_expect_scale_match_and_mismatch(tmp_path: Path):
    asset = tmp_path / "a.mp4"
    asset.write_bytes(b"\x00")
    base = {
        "id": "s",
        "duration": 1000,
        "tracks": [{"type": "video"}],
        "materials": {"videos": [{"path": str(asset)}]},
    }
    base_match = dict(base)
    base_match["clips"] = [{"scale": 1.8}, {"scale": {"x": 1.8, "y": 1.8}}]
    d = _draft(tmp_path, base_match)
    rep = vc.build_report(d, expect_scale=1.8, forbid_baked_final=False)
    scale_check = next(c for c in rep["checks"] if c["name"] == "expect_scale")
    assert scale_check["ok"] is True

    base_bad = dict(base)
    base_bad["clips"] = [{"scale": 1.2}]
    d2_root = tmp_path / "draft2"
    d2_root.mkdir()
    (d2_root / "draft_content.json").write_text(json.dumps(base_bad), encoding="utf-8")
    (d2_root / "draft_meta_info.json").write_text("{}", encoding="utf-8")
    rep2 = vc.build_report(d2_root, expect_scale=1.8, forbid_baked_final=False)
    bad = next(c for c in rep2["checks"] if c["name"] == "expect_scale")
    assert bad["ok"] is False


def test_forbid_baked_final_flags_rendered_paths(tmp_path: Path):
    bad_path = tmp_path / "scene_final.mp4"
    bad_path.write_bytes(b"\x00")
    content = {
        "id": "b",
        "duration": 1000,
        "tracks": [{"type": "video"}],
        "materials": {"videos": [{"path": str(bad_path)}]},
    }
    d = _draft(tmp_path, content)
    rep = vc.build_report(d, expect_scale=None, forbid_baked_final=True)
    flag = next(c for c in rep["checks"] if c["name"] == "no_baked_final_source")
    assert flag["ok"] is False


def test_bad_json_does_not_crash(tmp_path: Path):
    d = tmp_path / "draft"
    d.mkdir()
    (d / "draft_content.json").write_text("{not json", encoding="utf-8")
    rep = vc.build_report(d, expect_scale=None, forbid_baked_final=False)
    parsed = next(c for c in rep["checks"] if c["name"] == "draft_content_parsed")
    assert parsed["ok"] is False
    assert rep["pass"] is False
