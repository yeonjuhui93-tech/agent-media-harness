import json
import shutil
import subprocess
from pathlib import Path

import pytest

import verify_video as vv


def _info(*, has_video=True, has_audio=True, duration=10.0, w=1080, h=1920):
    return {
        "duration_s": duration,
        "has_video": has_video,
        "has_audio": has_audio,
        "width": w,
        "height": h,
        "video_codec": "h264" if has_video else None,
        "audio_codec": "aac" if has_audio else None,
    }


def test_build_report_pass():
    rep = vv.build_report(
        Path("fake.mp4"),
        _info(),
        audio_required=True,
        min_duration=1.0,
        max_duration=60.0,
        width=1080,
        height=1920,
        decode_ok=True,
        decode_err="",
        contact_sheet=None,
        contact_sheet_ok=True,
        contact_sheet_err="",
    )
    assert rep["pass"] is True
    names = {c["name"] for c in rep["checks"]}
    assert {"has_video", "has_audio", "duration_present", "decode_no_errors"} <= names


def test_build_report_fails_when_audio_missing_and_required():
    rep = vv.build_report(
        Path("fake.mp4"),
        _info(has_audio=False),
        audio_required=True,
        min_duration=None,
        max_duration=None,
        width=None,
        height=None,
        decode_ok=True,
        decode_err="",
        contact_sheet=None,
        contact_sheet_ok=True,
        contact_sheet_err="",
    )
    assert rep["pass"] is False
    audio_check = next(c for c in rep["checks"] if c["name"] == "has_audio")
    assert audio_check["ok"] is False
    assert audio_check["required"] is True


def test_build_report_audio_not_required_passes():
    rep = vv.build_report(
        Path("fake.mp4"),
        _info(has_audio=False),
        audio_required=False,
        min_duration=None,
        max_duration=None,
        width=None,
        height=None,
        decode_ok=True,
        decode_err="",
        contact_sheet=None,
        contact_sheet_ok=True,
        contact_sheet_err="",
    )
    assert rep["pass"] is True


def test_build_report_fails_on_size_mismatch():
    rep = vv.build_report(
        Path("fake.mp4"),
        _info(w=720, h=1280),
        audio_required=True,
        min_duration=None,
        max_duration=None,
        width=1080,
        height=1920,
        decode_ok=True,
        decode_err="",
        contact_sheet=None,
        contact_sheet_ok=True,
        contact_sheet_err="",
    )
    assert rep["pass"] is False
    width_check = next(c for c in rep["checks"] if c["name"] == "width_match")
    assert width_check["ok"] is False


def test_analyze_handles_empty_streams():
    info = vv.analyze({"streams": [], "format": {}})
    assert info["has_video"] is False
    assert info["has_audio"] is False
    assert info["duration_s"] is None


@pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg/ffprobe not available",
)
def test_ffmpeg_smoke(tmp_path: Path):
    out = tmp_path / "tiny.mp4"
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc=duration=1:size=320x240:rate=10",
        "-f",
        "lavfi",
        "-i",
        "anullsrc=channel_layout=stereo:sample_rate=22050",
        "-shortest",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert out.exists()

    probe = vv.ffprobe_json(out)
    info = vv.analyze(probe)
    assert info["has_video"] is True
    assert info["has_audio"] is True
    assert info["duration_s"] and info["duration_s"] > 0
    decode_ok, _ = vv.decode_check(out)
    assert decode_ok

    cs = tmp_path / "cs.jpg"
    ok, _ = vv.make_contact_sheet(out, cs, fps=2, tile="2x2", scale_w=120)
    assert ok
    assert cs.exists()
