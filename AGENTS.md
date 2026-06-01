# Agent rules for agent-media-harness

These rules apply to AI agents or humans working inside this repository.

## Entry order

1. If a job folder is specified, read `task.md`, `todo.md`, then `edit_plan.json` first.
2. If no job exists, create one with `scripts/new_job.py`.
3. Do not edit media, renders, or drafts until the intended scope is written in `edit_plan.json`.

## Changes

- Keep generated media under `assets/`, `renders/`, `contact_sheets/`, `capcut/`, or `logs/`.
- Register extra directories in `manifest.json`.
- Do not commit raw media unless the project explicitly uses Git LFS.
- Never commit secrets, API keys, cookies, browser profiles, or private source files.

## Verification

- New or modified videos require `scripts/verify_video.py`.
- CapCut/JianYing draft changes require `scripts/verify_capcut_draft.py`.
- Final job checks use `scripts/verify_job.py`.
- If verification is missing or fails, report `NOT PASS` or `unverified`.

## Reporting

Use short reports that separate: scope, completed work, verified evidence, NOT PASS/unverified items, and remaining work.
