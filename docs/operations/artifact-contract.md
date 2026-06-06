# Artifact Contract

Report Workbench separates public automation code from private working files.

## In Git

- Python source code
- tests and synthetic fixtures
- schema-like JSON/Markdown examples
- public documentation

## Outside Git

- real workbooks
- raw transcripts, logs, screenshots, or recordings
- HWPX templates and generated reports
- manual assistant responses
- credentials and local environment files

## Workspace Root

```bash
export REPORT_WORKBENCH_ROOT="/path/to/report-workbench-workspace"
```

The workspace root should contain:

```text
00_inbox/
01_reference/
02_weekly-runs/
03_registry/
04_automation/
05_logs/
99_archive/
```

Every command that moves files or prepares reports should produce a JSON or
Markdown manifest so another reviewer can understand what happened without
reprocessing all source artifacts.
