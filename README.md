# agent-media-harness

A small, dependency-light harness for AI-assisted media jobs.

It gives coding agents and human editors a repeatable job folder format, editable intent files, and verification scripts for rendered videos and CapCut/JianYing-style JSON drafts.

## Why

AI agents are good at producing media automation steps, but they often report "done" before checking the actual media. This harness makes every job keep:

- `task.md` — goal and deliverables
- `todo.md` — visible work plan
- `edit_plan.json` — intended edit scope and render targets
- `manifest.json` — inputs, outputs, and status
- `evidence.md` — proof for PASS claims
- `failures.md` — failed attempts and blockers
- `verify_report.json` — machine-readable verification result

## Features

- Create timestamped job folders from templates
- Verify rendered videos with `ffprobe` + `ffmpeg`
- Generate optional contact sheets
- Verify CapCut/JianYing JSON draft folders
- Resolve Windows media paths from WSL-style environments
- Run end-to-end job verification
- Python stdlib only for the harness scripts

## Quick start

```bash
python scripts/new_job.py --title "Demo vertical short" --slug demo-short

python scripts/verify_video.py path/to/render.mp4 --report tmp/video_report.json
python scripts/verify_capcut_draft.py path/to/draft_dir --report tmp/draft_report.json
python scripts/verify_job.py jobs/<job-id>
```

## Privacy guard before publishing

Run this before commits or pushes:

```bash
python scripts/privacy_scan.py
```

For local pre-commit protection:

```bash
git config core.hooksPath .githooks
```

The scan blocks common private paths, secret-like assignments, sensitive filenames, and optional local denylist entries. Put machine- or user-specific strings in `.privacy-denylist.local`; that file is ignored by Git.

## Requirements

- Python 3.9+
- `ffmpeg` and `ffprobe` on PATH for video verification
- `pytest` only for running tests

## Repository layout

```text
agent-media-harness/
├── README.md
├── AGENTS.md
├── docs/
├── templates/job/
├── scripts/
├── tests/
└── jobs/
```

## Definition of Done

Do not call a media job complete unless the relevant verification scripts pass and `evidence.md` explains what was checked. If something was not checked, report it as `NOT PASS`, `unverified`, or `remaining work`.

## License

MIT
