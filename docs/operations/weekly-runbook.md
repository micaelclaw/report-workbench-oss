# Weekly Runbook

This runbook uses synthetic paths and sample names. Keep real artifacts in your
private workspace.

## Intake

```bash
report-workbench classify \
  --source-dir "$REPORT_WORKBENCH_ROOT/99_archive/00_to-classify"
```

Review the manifest, then rerun with `--apply` if the moves look right.

## Prepare

```bash
report-workbench prepare-week --date 2026-05-28 --json
report-workbench build-shell --run-id 20260528-20260603
```

Stop if shell validation fails.

## Draft

```bash
report-workbench classify-transcripts \
  --source-dir "$REPORT_WORKBENCH_ROOT/99_archive/00_to-classify"
report-workbench draft --run-id 20260528-20260603
report-workbench export-prompts --run-id 20260528-20260603
```

Save reviewed assistant responses under the weekly response folder and import
them as candidates.

## Review

```bash
report-workbench quality-review --run-id 20260528-20260603
report-workbench history-review --run-id 20260528-20260603
report-workbench weekly-gate --run-id 20260528-20260603
```

Approve candidates only after checking source evidence and rule references.

## Finalize

```bash
report-workbench weekly-finalize --run-id 20260528-20260603 --dry-run
report-workbench weekly-finalize --run-id 20260528-20260603
report-workbench capture-pack --run-id 20260528-20260603
report-workbench final-submit-check --run-id 20260528-20260603
report-workbench weekly-status --run-id 20260528-20260603
```

Treat `weekly-status` as the operator dashboard for the current run.
