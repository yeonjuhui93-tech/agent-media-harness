# Workflow

## 1. Create a job

```bash
python scripts/new_job.py --title "Demo vertical short" --slug demo-short
```

This creates `jobs/<timestamp>-demo-short/` with templates and subfolders.

## 2. Fill intent before editing

Edit `task.md`, `todo.md`, and `edit_plan.json` before touching media or drafts.

## 3. Put artifacts in known folders

- `assets/` — source media copied or downloaded for the job
- `renders/` — preview/final video outputs
- `contact_sheets/` — visual QA images
- `capcut/` — editable draft folders
- `logs/` — verification reports and command logs

## 4. Verify artifacts

```bash
python scripts/verify_video.py renders/preview.mp4 --report logs/preview.json
python scripts/verify_capcut_draft.py capcut/draft --report logs/draft.json
python scripts/verify_job.py .
```

## 5. Report honestly

Only report PASS for checks backed by `verify_report.json`, `evidence.md`, or a specific verification command. Mark missing checks as unverified.
