# Definition of Done

A job is complete only when every relevant item below is true.

## Required

1. `task.md` goals are done, or unfinished parts are listed as remaining work.
2. `edit_plan.json` is filled and matches the actual work.
3. Final artifacts exist at the paths listed in `manifest.json` or `edit_plan.json`.
4. Rendered videos pass `scripts/verify_video.py`.
5. CapCut/JianYing drafts pass `scripts/verify_capcut_draft.py` when used.
6. `scripts/verify_job.py` writes a passing `verify_report.json`.
7. `evidence.md` records compact proof for each PASS claim.

## Never do

- Do not call an unchecked artifact PASS.
- Do not hide failed verification.
- Do not commit secrets, raw credentials, private browser profiles, or large media dumps.
