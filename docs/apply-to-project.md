# Apply this harness to another project

## Option A: Use as a subfolder

```bash
cp -r agent-media-harness /path/to/project/.media-harness
python /path/to/project/.media-harness/scripts/new_job.py --root /path/to/project --title "My media job"
```

## Option B: Use as a template

Copy `templates/job/` into your project and keep `scripts/` available in CI or local tooling.

## Notes

- The draft verifier targets JSON-based CapCut/JianYing drafts and is intentionally tolerant of schema drift.
- If you use another editor, keep `verify_video.py` and replace the draft verifier with one that understands your editor's project format.
