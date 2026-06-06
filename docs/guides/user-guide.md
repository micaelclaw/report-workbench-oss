# User Guide

This guide describes the public sample workflow. Replace the synthetic sources
with your own private workspace artifacts locally; do not commit them.

## 1. Configure A Workspace

```bash
export REPORT_WORKBENCH_ROOT="/path/to/report-workbench-workspace"
mkdir -p "$REPORT_WORKBENCH_ROOT/99_archive/00_to-classify"
```

The workspace holds workbooks, transcripts or logs, HWPX templates, generated
reports, validation outputs, and review manifests.

## 2. Classify Uploaded Files

Start with a dry run:

```bash
report-workbench classify \
  --source-dir "$REPORT_WORKBENCH_ROOT/99_archive/00_to-classify"
```

Use `--apply` after checking the manifest. Timestamped text uploads that should
match workbook rows can use the workbook-aware classifier:

```bash
report-workbench classify-transcripts \
  --source-dir "$REPORT_WORKBENCH_ROOT/99_archive/00_to-classify"
```

## 3. Prepare A Weekly Run

```bash
report-workbench prepare-week --date 2026-05-28 --json
report-workbench build-shell --run-id 20260528-20260603
```

If HWPX validation fails, stop and fix the template or generated shell before
continuing.

## 4. Draft Review Packets

```bash
report-workbench draft --run-id 20260528-20260603
report-workbench export-prompts --run-id 20260528-20260603
```

The generated prompts are designed for manual review. Paste them into your
assistant of choice, save the response as Markdown, and import it:

```bash
report-workbench import-response \
  --run-id 20260528-20260603 \
  --prompt "$REPORT_WORKBENCH_ROOT/02_weekly-runs/20260528-20260603/06_review/prompts/codex-draft-prompt_example.md" \
  --response-file "$REPORT_WORKBENCH_ROOT/02_weekly-runs/20260528-20260603/06_review/responses/codex-answer_example.md"
```

## 5. Gate Candidates

```bash
report-workbench quality-review --run-id 20260528-20260603
report-workbench history-review --run-id 20260528-20260603
report-workbench weekly-gate --run-id 20260528-20260603
```

Approve only candidates that pass validation and have been checked against the
source evidence:

```bash
report-workbench approve-candidate \
  --candidate "$REPORT_WORKBENCH_ROOT/02_weekly-runs/20260528-20260603/06_review/candidates/hwpx-insert-candidate_example.json" \
  --approved-by "operator"
```

## 6. Finalize And Submit

```bash
report-workbench weekly-finalize --run-id 20260528-20260603 --dry-run
report-workbench weekly-finalize --run-id 20260528-20260603
report-workbench capture-pack --run-id 20260528-20260603
report-workbench final-submit-check --run-id 20260528-20260603
report-workbench weekly-status --run-id 20260528-20260603
```

The final status should show the run as ready before a human operator treats the
generated report as complete.
