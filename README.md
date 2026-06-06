# Report Workbench

[![License: MIT](https://img.shields.io/github/license/micaelclaw/report-workbench-oss?style=flat-square)](LICENSE)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![Tests](https://img.shields.io/badge/tests-126%20passing-2ea44f?style=flat-square)
![CLI](https://img.shields.io/badge/CLI-report--workbench-111827?style=flat-square)
![Local First](https://img.shields.io/badge/local--first-private%20artifacts%20stay%20local-0f766e?style=flat-square)

**A local-first command center for evidence-backed weekly reports.**

Report Workbench turns a messy folder of workbooks, timestamped source text,
rule references, report templates, assistant drafts, and validation output into
a traceable report-production pipeline. It is built for operators who need
repeatable reports, but cannot put raw artifacts, credentials, customer data, or
generated documents in git.

The repository is intentionally public-safe: source code, tests, schemas, and
docs live here; private workbooks, transcripts, templates, and generated reports
stay in a separate local workspace.

## Why It Exists

Recurring report work often fails in the same unglamorous places:

- source files arrive with inconsistent names
- spreadsheet rows and timestamped evidence drift apart
- generated HWPX files can be structurally invalid
- assistant-written drafts need human approval before insertion
- final reports need proof that evidence, captures, and gates were checked

Report Workbench makes those seams explicit. Every major step writes JSON or
Markdown artifacts so another reviewer, or another agent, can understand the
run without reprocessing the whole workspace.

## What It Does

| Stage | Command | Output |
| --- | --- | --- |
| Intake | `classify`, `classify-transcripts` | Stable workspace paths and manifests |
| Run setup | `prepare-week` | A weekly run manifest from the registry workbook |
| Package safety | `validate-hwpx`, `build-shell` | HWPX structure diagnostics before publishing |
| Evidence review | `draft`, `export-prompts` | Compact review packets and paste-ready assistant prompts |
| Candidate control | `import-response`, `approve-candidate` | Reviewable insertion candidates, never direct edits |
| Quality gates | `quality-review`, `history-review`, `weekly-gate` | Density, style, rule-reference, and readiness checks |
| Finalization | `weekly-finalize`, `capture-pack`, `final-submit-check` | Dry-run capable report insertion and submission blocking |
| Operations | `weekly-status` | One dashboard for the current run state |

## Workflow

```text
upload folder
    |
    v
classify files  --->  classification manifest
    |
    v
prepare week    --->  weekly manifest
    |
    v
build shell     --->  HWPX shell + validation report
    |
    v
draft packets   --->  evidence packets + assistant prompts
    |
    v
import answers  --->  insertion candidates
    |
    v
quality gates   --->  quality/history/final checks
    |
    v
finalize        --->  generated report + capture checklist
```

## Quick Start

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"

export REPORT_WORKBENCH_ROOT="/path/to/report-workbench-workspace"
report-workbench --help
```

Run the core checks:

```bash
python -m pytest -q
```

The current public-safe suite covers classification, workbook parsing,
transcript matching, timestamp conversion, HWPX packaging, prompt export,
candidate validation, quality gates, capture packs, and final submission checks.

## Example Run

```bash
report-workbench classify \
  --source-dir "$REPORT_WORKBENCH_ROOT/99_archive/00_to-classify"

report-workbench prepare-week --date 2026-05-28 --json
report-workbench build-shell --run-id 20260528-20260603
report-workbench draft --run-id 20260528-20260603
report-workbench export-prompts --run-id 20260528-20260603

report-workbench quality-review --run-id 20260528-20260603
report-workbench history-review --run-id 20260528-20260603
report-workbench weekly-gate --run-id 20260528-20260603

report-workbench weekly-finalize --run-id 20260528-20260603 --dry-run
report-workbench capture-pack --run-id 20260528-20260603
report-workbench final-submit-check --run-id 20260528-20260603
report-workbench weekly-status --run-id 20260528-20260603
```

Classification is a dry run by default. Add `--apply` only after reviewing the
manifest.

## Workspace Contract

Report Workbench expects one local or synced artifact workspace:

```text
00_inbox/
01_reference/
02_weekly-runs/
03_registry/
04_automation/
05_logs/
99_archive/
```

Keep these outside git:

- registry workbooks
- timestamped transcripts or logs
- HWPX templates and generated reports
- sample reports
- screenshots, recordings, and capture evidence
- credentials and local environment files

Keep these in git:

- deterministic automation code
- tests with synthetic fixtures
- public documentation
- schemas, manifests, and workflow contracts

## Design Principles

- **Local first:** private artifacts stay in the operator workspace.
- **Review before mutation:** assistant responses become candidates, not final
  report edits.
- **Validate package structure:** HWPX output is blocked when mandatory
  diagnostics fail.
- **Prefer manifests over mystery:** each stage writes machine-readable state.
- **Human approval remains explicit:** final submission is gated by checks, not
  delegated to a model.

## Documentation

- [User Guide](docs/guides/user-guide.md)
- [Artifact Contract](docs/operations/artifact-contract.md)
- [Validation Gates](docs/operations/validation-gates.md)
- [Weekly Runbook](docs/operations/weekly-runbook.md)
- [Project Brief](docs/project-brief.md)

## Repository Layout

```text
.
├── docs/
│   ├── guides/
│   └── operations/
├── src/report_workbench/
├── tests/
├── LICENSE
├── pyproject.toml
└── README.md
```

## Status

Report Workbench is early, but usable as a public reference implementation for
local-first report automation. The current repository contains synthetic sample
data only; no private workbooks, reports, credentials, or customer artifacts are
required to run the test suite.
