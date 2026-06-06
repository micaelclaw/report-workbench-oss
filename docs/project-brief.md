# Project Brief

Report Workbench is a public, domain-neutral version of a local-first report
automation workflow. Its target user is an operator or small team that repeatedly
turns source files, rule references, and structured workbook rows into reviewable
weekly reports.

## Product Goals

- Keep sensitive and bulky artifacts out of git.
- Make every file move and report-preparation step inspectable through JSON and
  Markdown manifests.
- Treat HWPX generation as a gated workflow: validate before publishing, and
  keep shell generation separate from final insertion.
- Support manual AI-assisted drafting without requiring API keys in the core
  workflow.
- Preserve enough evidence metadata for a reviewer to verify the final report.

## Non-Goals

- This repository is not tied to a specific industry, client, or data source.
- It does not include private workbooks, transcripts, HWPX templates, generated
  reports, credentials, or raw production artifacts.
- It is not a hosted dashboard; v1 is a CLI-first workflow.

## Maintenance Notes

- Public examples should remain synthetic.
- New sample names should use `SampleSourceA`, `SampleSourceB`, `ReviewDesk`,
  or similarly generic labels.
- Do not commit real workspace artifacts; keep them in the local workspace named
  by `REPORT_WORKBENCH_ROOT`.
