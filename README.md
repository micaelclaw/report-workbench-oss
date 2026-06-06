# Report Workbench

Report Workbench is a local-first toolkit for repeatable evidence review and
weekly report preparation. It helps teams keep bulky working artifacts outside
git while versioning the automation code, schemas, checks, and operating docs.

The first release focuses on a file-based workflow:

1. Classify uploaded workbooks, transcripts, rule references, templates, and
   sample reports into stable workspace folders.
2. Prepare a weekly run from a registry workbook.
3. Build and validate HWPX report shells.
4. Generate compact review packets from timestamped source text and rule
   references.
5. Gate final reports with quality, history, evidence-capture, and submission
   readiness checks.

## Quick Start

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"

export REPORT_WORKBENCH_ROOT="/path/to/report-workbench-workspace"
report-workbench --help
```

Useful first commands:

```bash
report-workbench classify --source-dir "$REPORT_WORKBENCH_ROOT/99_archive/00_to-classify"
report-workbench prepare-week --date 2026-05-28 --json
report-workbench build-shell --run-id 20260528-20260603
report-workbench draft --run-id 20260528-20260603
report-workbench export-prompts --run-id 20260528-20260603
report-workbench quality-review --run-id 20260528-20260603
report-workbench history-review --run-id 20260528-20260603
report-workbench capture-pack --run-id 20260528-20260603
report-workbench weekly-finalize --run-id 20260528-20260603 --dry-run
report-workbench final-submit-check --run-id 20260528-20260603
report-workbench weekly-status --run-id 20260528-20260603
```

Classification is a dry run by default. Add `--apply` only after reviewing the
generated manifest.

## Workspace Model

Git stores source code, tests, schemas, and documentation. A separate local or
synced workspace stores large and potentially private artifacts such as:

- registry workbooks
- HWPX templates and generated reports
- timestamped transcripts or logs
- sample reports
- validation outputs and review manifests

Default workspace areas:

```text
00_inbox/
01_reference/
02_weekly-runs/
03_registry/
04_automation/
05_logs/
99_archive/
```

## Repository Layout

```text
.
├── docs/
│   ├── guides/
│   └── operations/
├── src/report_workbench/
├── tests/
├── pyproject.toml
└── README.md
```

## Development

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
```

The test suite uses synthetic sample sources and generated fixtures. No private
workbooks, reports, credentials, or customer data are required.
