"""Command line interface for report workflow automation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Iterable, Optional

from .capture_pack import (
    CAPTURE_STATUSES,
    CapturePackError,
    default_capture_pack_markdown_output,
    default_capture_pack_output,
    mark_capture_status,
    review_capture_statuses,
    run_capture_pack,
    write_capture_pack_markdown,
    write_capture_pack_report,
)
from .config import ConfigurationError, load_settings, validate_run_id
from .final_check import run_final_check, write_final_check_report
from .final_submit_check import (
    default_final_submit_check_markdown_output,
    default_final_submit_check_output,
    run_final_submit_check,
    write_final_submit_check_markdown,
    write_final_submit_check_report,
)
from .history_review import (
    default_history_review_markdown_output,
    default_history_review_output,
    run_history_review,
    write_history_review_markdown,
    write_history_review_report,
)
from .hwpx.builder import build_report_shell, write_validation_report
from .hwpx.inserter import HwpxInsertionError, apply_insert_ready_candidates
from .hwpx import validate_hwpx
from .manifests import write_classification_manifest
from .publisher import (
    default_candidate_output_dir,
    default_final_check_output,
    default_prompt_output_dir,
    default_quality_review_output,
    default_report_output,
    default_report_validation_output,
    default_review_markdown_output,
    default_review_packet_output,
    default_shell_output,
    default_validation_output,
)
from .prompt_packets import export_codex_prompts, load_review_packets
from .quality import run_quality_review, write_quality_review_report
from .responses import ResponseImportError, approve_response_candidate, import_codex_response_candidate
from .style_profiles import (
    build_style_profiles,
    default_style_profiles_markdown_output,
    default_style_profiles_output,
    load_style_profiles,
    write_style_profiles_markdown,
    write_style_profiles_report,
)
from .drafting import get_drafting_adapter
from .review import draft_weekly_review_packets, render_weekly_review_markdown
from .source_intake import classify_transcript_sources, write_transcript_source_manifest
from .weekly import week_range_for
from .weekly_gate import (
    default_weekly_gate_markdown_output,
    default_weekly_gate_output,
    run_weekly_gate,
    write_weekly_gate_markdown,
    write_weekly_gate_report,
)
from .weekly_finalize import (
    default_weekly_finalize_markdown_output,
    default_weekly_finalize_output,
    run_weekly_finalize,
    write_weekly_finalize_markdown,
    write_weekly_finalize_report,
)
from .weekly_status import (
    default_weekly_status_markdown_output,
    default_weekly_status_output,
    run_weekly_status,
    write_weekly_status_markdown,
    write_weekly_status_report,
)
from .workbook import load_weekly_run, write_weekly_manifest
from .workspace import classify_files


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="report-workbench")
    parser.add_argument("--workspace-root", help="Report workflow artifact workspace root")
    subcommands = parser.add_subparsers(dest="command", required=True)

    classify = subcommands.add_parser("classify", help="Classify files from an intake directory")
    classify.add_argument("--source-dir", required=True)
    classify.add_argument("--apply", action="store_true", help="Move files instead of dry-run")
    classify.add_argument("--manifest-base", help="Output base path for .json and .md manifests")

    classify_transcripts = subcommands.add_parser(
        "classify-transcripts",
        help="Classify transcript uploads into weekly source folders",
    )
    classify_transcripts.add_argument("--source-dir", required=True)
    classify_transcripts.add_argument("--workbook", help="Override source workbook path")
    classify_transcripts.add_argument("--apply", action="store_true", help="Move new files and delete exact duplicates")
    classify_transcripts.add_argument("--manifest-base", help="Output base path for .json and .md manifests")

    prepare = subcommands.add_parser("prepare-week", help="Prepare a weekly run from the workbook")
    prepare.add_argument("--date", required=True, help="Any date in the week, YYYY-MM-DD or YYYYMMDD")
    prepare.add_argument("--workbook", help="Override source workbook path")
    prepare.add_argument("--output", help="Write weekly manifest JSON to this path")
    prepare.add_argument("--json", action="store_true", help="Print JSON summary")

    validate = subcommands.add_parser("validate-hwpx", help="Validate an HWPX file")
    validate.add_argument("path")
    validate.add_argument("--json", action="store_true", help="Print JSON diagnostics")

    build_shell = subcommands.add_parser("build-shell", help="Build an HWPX report shell")
    build_shell.add_argument("--run-id", required=True, type=validate_run_id)
    build_shell.add_argument("--workbook", help="Override source workbook path")
    build_shell.add_argument("--template", help="Override HWPX template path")
    build_shell.add_argument("--output", help="Override generated shell output path")
    build_shell.add_argument("--validation-output", help="Override validation report output path")
    build_shell.add_argument("--json", action="store_true", help="Print JSON validation report")

    draft = subcommands.add_parser("draft", help="Draft review-ready report content")
    draft.add_argument("--run-id", required=True, type=validate_run_id)
    draft.add_argument("--workbook", help="Override source workbook path")
    draft.add_argument("--transcripts-dir", help="Override weekly source transcripts directory")
    draft.add_argument("--regulations-dir", help="Override regulation markdown directory")
    draft.add_argument("--output", help="Override review packet JSON output path")
    draft.add_argument("--markdown-output", help="Override review packet Markdown output path")
    draft.add_argument("--drafting-adapter", help="Drafting adapter to use, for example local or fake")
    draft.add_argument("--json", action="store_true", help="Print JSON review packet result")

    export_prompts = subcommands.add_parser("export-prompts", help="Export Codex paste-ready prompts from draft packets")
    export_prompts.add_argument("--run-id", required=True, type=validate_run_id)
    export_prompts.add_argument("--review-packets", help="Override draft packet JSON input path")
    export_prompts.add_argument("--output-dir", help="Override prompt output directory")
    export_prompts.add_argument("--style-profiles", help="Override program style profile JSON path")
    export_prompts.add_argument("--json", action="store_true", help="Print JSON prompt export manifest")

    style_profiles = subcommands.add_parser(
        "style-profiles",
        help="Build program writing style profiles from previous final HWPX reports",
    )
    style_profiles.add_argument("--reports-dir", help="Override directory containing HWPX reports")
    style_profiles.add_argument("--output", help="Override style profile JSON output path")
    style_profiles.add_argument("--markdown-output", help="Override style profile Markdown output path")
    style_profiles.add_argument("--json", action="store_true", help="Print JSON style profile report")

    import_response = subcommands.add_parser(
        "import-response",
        help="Import a manual Codex answer as an HWPX insertion candidate",
    )
    import_response.add_argument("--run-id", required=True, type=validate_run_id)
    import_response.add_argument("--prompt", required=True, help="Prompt file used for the Codex answer")
    import_response.add_argument("--response-file", required=True, help="Markdown file containing the Codex answer")
    import_response.add_argument("--review-packets", help="Override draft packet JSON input path")
    import_response.add_argument("--output-dir", help="Override candidate output directory")
    import_response.add_argument("--json", action="store_true", help="Print JSON candidate import manifest")

    approve_candidate = subcommands.add_parser(
        "approve-candidate",
        help="Approve a validated HWPX insertion candidate",
    )
    approve_candidate.add_argument("--candidate", required=True, help="Candidate JSON file to approve")
    approve_candidate.add_argument("--approved-by", default="user", help="Name recorded in the approval metadata")
    approve_candidate.add_argument("--note", default="", help="Optional approval note")
    approve_candidate.add_argument("--json", action="store_true", help="Print JSON approval manifest")

    apply_candidates = subcommands.add_parser(
        "apply-candidates",
        help="Apply approved insert-ready candidates to an HWPX shell/report",
    )
    apply_candidates.add_argument("--run-id", required=True, type=validate_run_id)
    apply_candidates.add_argument("--input", help="Input HWPX shell/report path")
    apply_candidates.add_argument("--output", help="Output HWPX report path")
    apply_candidates.add_argument("--candidates-dir", help="Directory containing candidate JSON files")
    apply_candidates.add_argument("--validation-output", help="Override validation report output path")
    apply_candidates.add_argument("--json", action="store_true", help="Print JSON apply result")

    final_check = subcommands.add_parser(
        "final-check",
        help="Check whether a generated HWPX report is ready for final review",
    )
    final_check.add_argument("--run-id", required=True, type=validate_run_id)
    final_check.add_argument("--report", help="Generated HWPX report path")
    final_check.add_argument("--candidates-dir", help="Directory containing candidate JSON files")
    final_check.add_argument("--validation-report", help="Report validation JSON path")
    final_check.add_argument("--output", help="Final-check JSON output path")
    final_check.add_argument("--json", action="store_true", help="Print JSON final-check report")

    quality_review = subcommands.add_parser(
        "quality-review",
        help="Review candidate report quality before final approval",
    )
    quality_review.add_argument("--run-id", required=True, type=validate_run_id)
    quality_review.add_argument("--candidates-dir", help="Directory containing candidate JSON files")
    quality_review.add_argument("--sample-reports-dir", help="Override sample HWPX report directory")
    quality_review.add_argument("--output", help="Quality-review JSON output path")
    quality_review.add_argument("--json", action="store_true", help="Print JSON quality-review report")

    history_review = subcommands.add_parser(
        "history-review",
        help="Compare candidates with historical report writing style",
    )
    history_review.add_argument("--run-id", required=True, type=validate_run_id)
    history_review.add_argument("--candidates-dir", help="Directory containing candidate JSON files")
    history_review.add_argument("--style-profiles", help="Override program style profile JSON path")
    history_review.add_argument("--output", help="History-review JSON output path")
    history_review.add_argument("--markdown-output", help="History-review Markdown summary output path")
    history_review.add_argument("--json", action="store_true", help="Print JSON history-review report")

    weekly_gate = subcommands.add_parser(
        "weekly-gate",
        help="Run quality-review, history-review, and final-check together",
    )
    weekly_gate.add_argument("--run-id", required=True, type=validate_run_id)
    weekly_gate.add_argument("--candidates-dir", help="Directory containing candidate JSON files")
    weekly_gate.add_argument("--sample-reports-dir", help="Override sample HWPX report directory")
    weekly_gate.add_argument("--style-profiles", help="Override program style profile JSON path")
    weekly_gate.add_argument("--report", help="Generated HWPX report path")
    weekly_gate.add_argument("--validation-report", help="Report validation JSON path")
    weekly_gate.add_argument("--output", help="Weekly-gate JSON output path")
    weekly_gate.add_argument("--markdown-output", help="Weekly-gate Markdown summary output path")
    weekly_gate.add_argument("--json", action="store_true", help="Print JSON weekly-gate report")

    weekly_finalize = subcommands.add_parser(
        "weekly-finalize",
        help="Apply approved candidates, then run the weekly gate",
    )
    weekly_finalize.add_argument("--run-id", required=True, type=validate_run_id)
    weekly_finalize.add_argument("--input", help="Input HWPX shell/report path")
    weekly_finalize.add_argument("--report", help="Generated HWPX report path")
    weekly_finalize.add_argument("--candidates-dir", help="Directory containing candidate JSON files")
    weekly_finalize.add_argument("--sample-reports-dir", help="Override sample HWPX report directory")
    weekly_finalize.add_argument("--style-profiles", help="Override program style profile JSON path")
    weekly_finalize.add_argument("--validation-output", help="Override report validation JSON path")
    weekly_finalize.add_argument("--weekly-gate-output", help="Override weekly-gate JSON output path")
    weekly_finalize.add_argument("--weekly-gate-markdown-output", help="Override weekly-gate Markdown output path")
    weekly_finalize.add_argument("--output", help="Weekly-finalize JSON output path")
    weekly_finalize.add_argument("--markdown-output", help="Weekly-finalize Markdown summary output path")
    weekly_finalize.add_argument("--dry-run", action="store_true", help="Preview insertion and gates without writing report outputs")
    weekly_finalize.add_argument("--json", action="store_true", help="Print JSON weekly-finalize report")

    capture_pack = subcommands.add_parser(
        "capture-pack",
        help="Build a capture checklist from approved insert-ready candidates",
    )
    capture_pack.add_argument("--run-id", required=True, type=validate_run_id)
    capture_pack.add_argument("--candidates-dir", help="Directory containing candidate JSON files")
    capture_pack.add_argument("--output", help="Capture-pack JSON output path")
    capture_pack.add_argument("--markdown-output", help="Capture-pack Markdown output path")
    capture_pack.add_argument("--json", action="store_true", help="Print JSON capture-pack report")

    mark_capture = subcommands.add_parser(
        "mark-capture",
        help="Update one capture-pack item status",
    )
    mark_capture.add_argument("--run-id", required=True, type=validate_run_id)
    mark_capture.add_argument("--capture-pack", help="Capture-pack JSON path")
    mark_capture.add_argument("--markdown-output", help="Capture-pack Markdown output path")
    mark_capture.add_argument("--item", required=True, type=int, help="1-based capture item number")
    mark_capture.add_argument("--status", required=True, choices=CAPTURE_STATUSES)
    mark_capture.add_argument("--note", default="", help="Optional capture note")
    mark_capture.add_argument("--updated-by", default="user", help="Operator name for status updates")
    mark_capture.add_argument("--json", action="store_true", help="Print JSON updated capture-pack report")

    capture_review = subcommands.add_parser(
        "capture-review",
        help="Batch update capture-pack item decisions",
    )
    capture_review.add_argument("--run-id", required=True, type=validate_run_id)
    capture_review.add_argument("--capture-pack", help="Capture-pack JSON path")
    capture_review.add_argument("--markdown-output", help="Capture-pack Markdown output path")
    capture_review.add_argument("--captured", default="", help="Comma-separated captured item numbers")
    capture_review.add_argument("--skipped", default="", help="Comma-separated skipped item numbers")
    capture_review.add_argument("--needs-review", default="", help="Comma-separated needs_review item numbers")
    capture_review.add_argument("--pending", default="", help="Comma-separated item numbers to reset to pending")
    capture_review.add_argument("--note", default="", help="Shared capture decision note")
    capture_review.add_argument("--updated-by", default="user", help="Operator name for status updates")
    capture_review.add_argument("--json", action="store_true", help="Print JSON updated capture-pack report")

    final_submit_check = subcommands.add_parser(
        "final-submit-check",
        help="Check final report, readiness gates, and capture status before submission",
    )
    final_submit_check.add_argument("--run-id", required=True, type=validate_run_id)
    final_submit_check.add_argument("--report", help="Generated HWPX report path")
    final_submit_check.add_argument("--report-validation", help="Report validation JSON path")
    final_submit_check.add_argument("--weekly-finalize", help="Weekly-finalize JSON path")
    final_submit_check.add_argument("--weekly-gate", help="Weekly-gate JSON path")
    final_submit_check.add_argument("--capture-pack", help="Capture-pack JSON path")
    final_submit_check.add_argument("--output", help="Final-submit-check JSON output path")
    final_submit_check.add_argument("--markdown-output", help="Final-submit-check Markdown output path")
    final_submit_check.add_argument("--json", action="store_true", help="Print JSON final-submit-check report")

    weekly_status = subcommands.add_parser(
        "weekly-status",
        help="Summarize the current weekly run automation state",
    )
    weekly_status.add_argument("--run-id", required=True, type=validate_run_id)
    weekly_status.add_argument("--output", help="Weekly-status JSON output path")
    weekly_status.add_argument("--markdown-output", help="Weekly-status Markdown output path")
    weekly_status.add_argument("--json", action="store_true", help="Print JSON weekly-status report")

    return parser


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        if getattr(args, "not_implemented", None):
            print(args.not_implemented, file=sys.stderr)
            return 2
        if args.command == "validate-hwpx":
            report = validate_hwpx(Path(args.path))
            if args.json:
                print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
            else:
                status = "PASS" if report.passed else "FAIL"
                print(f"{status}: {report.path}")
                for finding in report.findings:
                    print(f"- [{finding.severity}] {finding.id}: {finding.description}")
            return 0 if report.passed else 1
        if args.command == "approve-candidate":
            manifest = approve_response_candidate(
                Path(args.candidate),
                approved_by=args.approved_by,
                note=args.note,
            )
            if args.json:
                print(json.dumps(manifest, ensure_ascii=False, indent=2))
            else:
                candidate = manifest["approved_candidate"]
                print(f"{candidate['run_id']}: approved HWPX insertion candidate")
                print(f"candidate: {candidate['candidate_markdown_path']}")
                print(f"index: {manifest['index_markdown_path']}")
            return 0
        settings = load_settings(workspace_root=args.workspace_root)
        if args.command == "style-profiles":
            report_paths = _style_profile_report_paths(settings.workspace_root, args.reports_dir)
            output = (
                Path(args.output).expanduser().resolve()
                if args.output
                else default_style_profiles_output(settings.workspace_root)
            )
            markdown_output = (
                Path(args.markdown_output).expanduser().resolve()
                if args.markdown_output
                else default_style_profiles_markdown_output(settings.workspace_root)
            )
            report = build_style_profiles(report_paths)
            write_style_profiles_report(report, output)
            write_style_profiles_markdown(report, markdown_output)
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                print(f"style profiles: {output}")
                print(f"markdown: {markdown_output}")
                print(f"reports: {report['summary']['reports']}")
                print(f"profiles: {report['summary']['profiles']}")
            return 0
        if args.command == "apply-candidates":
            input_path = (
                Path(args.input).expanduser().resolve()
                if args.input
                else settings.workspace_root / "02_weekly-runs" / args.run_id / "03_generated" / f"shell_{args.run_id}.hwpx"
            )
            output = Path(args.output).expanduser().resolve() if args.output else default_report_output(settings.workspace_root, args.run_id)
            candidates_dir = (
                Path(args.candidates_dir).expanduser().resolve()
                if args.candidates_dir
                else default_candidate_output_dir(settings.workspace_root, args.run_id)
            )
            validation_output = (
                Path(args.validation_output).expanduser().resolve()
                if args.validation_output
                else default_report_validation_output(settings.workspace_root, args.run_id)
            )
            result = apply_insert_ready_candidates(input_path, output, candidates_dir)
            write_validation_report(result.validation, validation_output)
            payload = {
                "run_id": args.run_id,
                "summary": result.summary,
                "output_path": str(result.output_path),
                "validation_output": str(validation_output),
                "validation": result.validation.to_dict(),
            }
            if args.json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                status = "PASS" if result.validation.passed else "FAIL"
                print(f"{status}: {result.output_path}")
                print(f"inserted: {result.summary['inserted']}/{result.summary['candidates']}")
                print(f"validation: {validation_output}")
            return 0 if result.validation.passed else 1
        if args.command == "final-check":
            report_path = (
                Path(args.report).expanduser().resolve()
                if args.report
                else default_report_output(settings.workspace_root, args.run_id)
            )
            candidates_dir = (
                Path(args.candidates_dir).expanduser().resolve()
                if args.candidates_dir
                else default_candidate_output_dir(settings.workspace_root, args.run_id)
            )
            validation_report = (
                Path(args.validation_report).expanduser().resolve()
                if args.validation_report
                else default_report_validation_output(settings.workspace_root, args.run_id)
            )
            output = (
                Path(args.output).expanduser().resolve()
                if args.output
                else default_final_check_output(settings.workspace_root, args.run_id)
            )
            report = run_final_check(
                run_id=args.run_id,
                report_path=report_path,
                candidates_dir=candidates_dir,
                validation_report_path=validation_report,
            )
            write_final_check_report(report, output)
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                status = "PASS" if report["passed"] else "FAIL"
                print(f"{status}: {report_path}")
                print(f"insert_ready candidates: {report['summary']['insert_ready_candidates']}")
                print(f"errors: {report['summary']['errors']}")
                print(f"final-check: {output}")
            return 0 if report["passed"] else 1
        if args.command == "quality-review":
            candidates_dir = (
                Path(args.candidates_dir).expanduser().resolve()
                if args.candidates_dir
                else default_candidate_output_dir(settings.workspace_root, args.run_id)
            )
            output = (
                Path(args.output).expanduser().resolve()
                if args.output
                else default_quality_review_output(settings.workspace_root, args.run_id)
            )
            report = run_quality_review(
                candidates_dir=candidates_dir,
                sample_report_paths=_sample_report_paths(settings.workspace_root, args.sample_reports_dir),
            )
            write_quality_review_report(report, output)
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                status = "PASS" if report["passed"] else "FAIL"
                print(f"{status}: {candidates_dir}")
                print(f"candidates: {report['summary']['candidates']}")
                print(f"sample reports: {report['summary']['sample_reports']}")
                print(f"errors: {report['summary']['errors']}")
                print(f"quality-review: {output}")
            return 0 if report["passed"] else 1
        if args.command == "history-review":
            candidates_dir = (
                Path(args.candidates_dir).expanduser().resolve()
                if args.candidates_dir
                else default_candidate_output_dir(settings.workspace_root, args.run_id)
            )
            style_profiles_path = (
                Path(args.style_profiles).expanduser().resolve()
                if args.style_profiles
                else default_style_profiles_output(settings.workspace_root)
            )
            output = (
                Path(args.output).expanduser().resolve()
                if args.output
                else default_history_review_output(settings.workspace_root, args.run_id)
            )
            markdown_output = (
                Path(args.markdown_output).expanduser().resolve()
                if args.markdown_output
                else default_history_review_markdown_output(settings.workspace_root, args.run_id)
            )
            report = run_history_review(
                candidates_dir=candidates_dir,
                style_profiles=load_style_profiles(style_profiles_path),
            )
            report["paths"]["style_profiles"] = str(style_profiles_path)
            report["paths"]["json_output"] = str(output)
            report["paths"]["markdown_output"] = str(markdown_output)
            write_history_review_report(report, output)
            write_history_review_markdown(report, markdown_output)
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                status = "PASS" if report["passed"] else "FAIL"
                print(f"{status}: {candidates_dir}")
                print(f"candidates: {report['summary']['candidates']}")
                print(f"profiles matched: {report['summary']['profiles_matched']}")
                print(f"average score: {report['summary']['average_score']}")
                print(f"review items: {report['summary']['review_items']}")
                print(f"errors: {report['summary']['errors']}")
                print(f"history-review: {output}")
                print(f"markdown: {markdown_output}")
            return 0 if report["passed"] else 1
        if args.command == "weekly-gate":
            candidates_dir = (
                Path(args.candidates_dir).expanduser().resolve()
                if args.candidates_dir
                else default_candidate_output_dir(settings.workspace_root, args.run_id)
            )
            report_path = (
                Path(args.report).expanduser().resolve()
                if args.report
                else default_report_output(settings.workspace_root, args.run_id)
            )
            validation_report = (
                Path(args.validation_report).expanduser().resolve()
                if args.validation_report
                else default_report_validation_output(settings.workspace_root, args.run_id)
            )
            quality_output = default_quality_review_output(settings.workspace_root, args.run_id)
            history_output = default_history_review_output(settings.workspace_root, args.run_id)
            history_markdown_output = default_history_review_markdown_output(settings.workspace_root, args.run_id)
            output = (
                Path(args.output).expanduser().resolve()
                if args.output
                else default_weekly_gate_output(settings.workspace_root, args.run_id)
            )
            markdown_output = (
                Path(args.markdown_output).expanduser().resolve()
                if args.markdown_output
                else default_weekly_gate_markdown_output(settings.workspace_root, args.run_id)
            )
            style_profiles_path = (
                Path(args.style_profiles).expanduser().resolve()
                if args.style_profiles
                else default_style_profiles_output(settings.workspace_root)
            )
            report = run_weekly_gate(
                run_id=args.run_id,
                candidates_dir=candidates_dir,
                sample_report_paths=_sample_report_paths(settings.workspace_root, args.sample_reports_dir),
                style_profiles=load_style_profiles(style_profiles_path),
                report_path=report_path,
                validation_report_path=validation_report,
                quality_output=quality_output,
                history_output=history_output,
                history_markdown_output=history_markdown_output,
                final_output=default_final_check_output(settings.workspace_root, args.run_id),
            )
            report["paths"]["style_profiles"] = str(style_profiles_path)
            report["paths"]["json_output"] = str(output)
            report["paths"]["markdown_output"] = str(markdown_output)
            write_weekly_gate_report(report, output)
            write_weekly_gate_markdown(report, markdown_output)
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                status = "PASS" if report["passed"] else "FAIL"
                print(f"{status}: {args.run_id}")
                print(f"gates passed: {report['summary']['gates_passed']}/{report['summary']['gates']}")
                print(f"weekly-gate: {output}")
                print(f"markdown: {markdown_output}")
            return 0 if report["passed"] else 1
        if args.command == "weekly-finalize":
            shell_path = (
                Path(args.input).expanduser().resolve()
                if args.input
                else settings.workspace_root / "02_weekly-runs" / args.run_id / "03_generated" / f"shell_{args.run_id}.hwpx"
            )
            report_path = (
                Path(args.report).expanduser().resolve()
                if args.report
                else default_report_output(settings.workspace_root, args.run_id)
            )
            candidates_dir = (
                Path(args.candidates_dir).expanduser().resolve()
                if args.candidates_dir
                else default_candidate_output_dir(settings.workspace_root, args.run_id)
            )
            validation_output = (
                Path(args.validation_output).expanduser().resolve()
                if args.validation_output
                else default_report_validation_output(settings.workspace_root, args.run_id)
            )
            style_profiles_path = (
                Path(args.style_profiles).expanduser().resolve()
                if args.style_profiles
                else default_style_profiles_output(settings.workspace_root)
            )
            weekly_gate_output = (
                Path(args.weekly_gate_output).expanduser().resolve()
                if args.weekly_gate_output
                else default_weekly_gate_output(settings.workspace_root, args.run_id)
            )
            weekly_gate_markdown_output = (
                Path(args.weekly_gate_markdown_output).expanduser().resolve()
                if args.weekly_gate_markdown_output
                else default_weekly_gate_markdown_output(settings.workspace_root, args.run_id)
            )
            output = (
                Path(args.output).expanduser().resolve()
                if args.output
                else default_weekly_finalize_output(settings.workspace_root, args.run_id)
            )
            markdown_output = (
                Path(args.markdown_output).expanduser().resolve()
                if args.markdown_output
                else default_weekly_finalize_markdown_output(settings.workspace_root, args.run_id)
            )
            report = run_weekly_finalize(
                run_id=args.run_id,
                shell_path=shell_path,
                report_path=report_path,
                candidates_dir=candidates_dir,
                report_validation_output=validation_output,
                sample_report_paths=_sample_report_paths(settings.workspace_root, args.sample_reports_dir),
                style_profiles=load_style_profiles(style_profiles_path),
                quality_output=default_quality_review_output(settings.workspace_root, args.run_id),
                history_output=default_history_review_output(settings.workspace_root, args.run_id),
                history_markdown_output=default_history_review_markdown_output(settings.workspace_root, args.run_id),
                final_output=default_final_check_output(settings.workspace_root, args.run_id),
                weekly_gate_output=weekly_gate_output,
                weekly_gate_markdown_output=weekly_gate_markdown_output,
                dry_run=args.dry_run,
            )
            report["paths"]["style_profiles"] = str(style_profiles_path)
            report["paths"]["json_output"] = str(output)
            report["paths"]["markdown_output"] = str(markdown_output)
            write_weekly_finalize_report(report, output)
            write_weekly_finalize_markdown(report, markdown_output)
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                status = "DRY RUN PASS" if report["passed"] and args.dry_run else "PASS" if report["passed"] else "FAIL"
                print(f"{status}: {args.run_id}")
                print(f"inserted: {report['summary']['inserted']}/{report['summary']['candidates']}")
                print(f"weekly gate: {'PASS' if report['summary']['weekly_gate_passed'] else 'FAIL'}")
                print(f"weekly-finalize: {output}")
                print(f"markdown: {markdown_output}")
            return 0 if report["passed"] else 1
        if args.command == "capture-pack":
            candidates_dir = (
                Path(args.candidates_dir).expanduser().resolve()
                if args.candidates_dir
                else default_candidate_output_dir(settings.workspace_root, args.run_id)
            )
            output = (
                Path(args.output).expanduser().resolve()
                if args.output
                else default_capture_pack_output(settings.workspace_root, args.run_id)
            )
            markdown_output = (
                Path(args.markdown_output).expanduser().resolve()
                if args.markdown_output
                else default_capture_pack_markdown_output(settings.workspace_root, args.run_id)
            )
            report = run_capture_pack(run_id=args.run_id, candidates_dir=candidates_dir)
            report["paths"]["json_output"] = str(output)
            report["paths"]["markdown_output"] = str(markdown_output)
            write_capture_pack_report(report, output)
            write_capture_pack_markdown(report, markdown_output)
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                status = "PASS" if report["passed"] else "FAIL"
                print(f"{status}: {args.run_id}")
                print(f"capture items: {report['summary']['capture_items']}")
                print(f"missing required fields: {report['summary']['missing_required_fields']}")
                print(f"capture-pack: {output}")
                print(f"markdown: {markdown_output}")
            return 0 if report["passed"] else 1
        if args.command == "mark-capture":
            capture_pack_path = (
                Path(args.capture_pack).expanduser().resolve()
                if args.capture_pack
                else default_capture_pack_output(settings.workspace_root, args.run_id)
            )
            markdown_output = (
                Path(args.markdown_output).expanduser().resolve()
                if args.markdown_output
                else default_capture_pack_markdown_output(settings.workspace_root, args.run_id)
            )
            report = mark_capture_status(
                capture_pack_path,
                item_number=args.item,
                status=args.status,
                note=args.note,
                updated_by=args.updated_by,
            )
            report["paths"]["markdown_output"] = str(markdown_output)
            write_capture_pack_report(report, capture_pack_path)
            write_capture_pack_markdown(report, markdown_output)
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                item = report["capture_items"][args.item - 1]
                print(f"{args.run_id}: capture item {args.item} -> {item['capture_status']}")
                print(f"capture-pack: {capture_pack_path}")
                print(f"markdown: {markdown_output}")
            return 0 if report["passed"] else 1
        if args.command == "capture-review":
            capture_pack_path = (
                Path(args.capture_pack).expanduser().resolve()
                if args.capture_pack
                else default_capture_pack_output(settings.workspace_root, args.run_id)
            )
            markdown_output = (
                Path(args.markdown_output).expanduser().resolve()
                if args.markdown_output
                else default_capture_pack_markdown_output(settings.workspace_root, args.run_id)
            )
            decisions = {
                "captured": _parse_item_numbers(args.captured),
                "skipped": _parse_item_numbers(args.skipped),
                "needs_review": _parse_item_numbers(args.needs_review),
                "pending": _parse_item_numbers(args.pending),
            }
            report = review_capture_statuses(
                capture_pack_path,
                decisions=decisions,
                note=args.note,
                updated_by=args.updated_by,
            )
            report["paths"]["markdown_output"] = str(markdown_output)
            write_capture_pack_report(report, capture_pack_path)
            write_capture_pack_markdown(report, markdown_output)
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                updated = report.get("capture_review", {}).get("updated_items", [])
                status_counts = report["summary"]["capture_statuses"]
                print(f"{args.run_id}: capture-review updated {len(updated)} items")
                print(
                    "statuses: "
                    f"captured={status_counts.get('captured', 0)}, "
                    f"skipped={status_counts.get('skipped', 0)}, "
                    f"needs_review={status_counts.get('needs_review', 0)}, "
                    f"pending={status_counts.get('pending', 0)}"
                )
                print(f"capture-pack: {capture_pack_path}")
                print(f"markdown: {markdown_output}")
            return 0 if report["passed"] else 1
        if args.command == "final-submit-check":
            report_path = (
                Path(args.report).expanduser().resolve()
                if args.report
                else default_report_output(settings.workspace_root, args.run_id)
            )
            report_validation = (
                Path(args.report_validation).expanduser().resolve()
                if args.report_validation
                else default_report_validation_output(settings.workspace_root, args.run_id)
            )
            weekly_finalize = (
                Path(args.weekly_finalize).expanduser().resolve()
                if args.weekly_finalize
                else default_weekly_finalize_output(settings.workspace_root, args.run_id)
            )
            weekly_gate = (
                Path(args.weekly_gate).expanduser().resolve()
                if args.weekly_gate
                else default_weekly_gate_output(settings.workspace_root, args.run_id)
            )
            capture_pack_path = (
                Path(args.capture_pack).expanduser().resolve()
                if args.capture_pack
                else default_capture_pack_output(settings.workspace_root, args.run_id)
            )
            output = (
                Path(args.output).expanduser().resolve()
                if args.output
                else default_final_submit_check_output(settings.workspace_root, args.run_id)
            )
            markdown_output = (
                Path(args.markdown_output).expanduser().resolve()
                if args.markdown_output
                else default_final_submit_check_markdown_output(settings.workspace_root, args.run_id)
            )
            report = run_final_submit_check(
                run_id=args.run_id,
                report_path=report_path,
                report_validation_path=report_validation,
                weekly_finalize_path=weekly_finalize,
                weekly_gate_path=weekly_gate,
                capture_pack_path=capture_pack_path,
            )
            report["paths"]["json_output"] = str(output)
            report["paths"]["markdown_output"] = str(markdown_output)
            write_final_submit_check_report(report, output)
            write_final_submit_check_markdown(report, markdown_output)
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                status = "PASS" if report["passed"] else "FAIL"
                print(f"{status}: {args.run_id}")
                print(f"readiness gate: {report['summary']['readiness_gate']}")
                print(f"unresolved captures: {report['summary']['unresolved_capture_items']}")
                print(f"errors: {report['summary']['errors']}")
                print(f"final-submit-check: {output}")
                print(f"markdown: {markdown_output}")
            return 0 if report["passed"] else 1
        if args.command == "weekly-status":
            output = (
                Path(args.output).expanduser().resolve()
                if args.output
                else default_weekly_status_output(settings.workspace_root, args.run_id)
            )
            markdown_output = (
                Path(args.markdown_output).expanduser().resolve()
                if args.markdown_output
                else default_weekly_status_markdown_output(settings.workspace_root, args.run_id)
            )
            report = run_weekly_status(workspace_root=settings.workspace_root, run_id=args.run_id)
            report["paths"] = {
                "json_output": str(output),
                "markdown_output": str(markdown_output),
            }
            write_weekly_status_report(report, output)
            write_weekly_status_markdown(report, markdown_output)
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                print(f"{args.run_id}: {report['stage']}")
                print(f"submission ready: {report['submission_ready']}")
                print(f"unresolved captures: {report['summary']['unresolved_capture_items']}")
                print(f"weekly-status: {output}")
                print(f"markdown: {markdown_output}")
            return 0
        if args.command == "classify":
            manifest = classify_files(
                Path(args.source_dir),
                settings.workspace_root,
                apply=args.apply,
            )
            if args.manifest_base:
                write_classification_manifest(manifest, Path(args.manifest_base))
            print(json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2))
            return 0
        if args.command == "classify-transcripts":
            workbook = Path(args.workbook).expanduser().resolve() if args.workbook else settings.source_workbook
            manifest = classify_transcript_sources(
                Path(args.source_dir),
                settings.workspace_root,
                workbook,
                apply=args.apply,
            )
            if args.manifest_base:
                write_transcript_source_manifest(manifest, Path(args.manifest_base))
            print(json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2))
            return 0
        if args.command == "prepare-week":
            workbook = Path(args.workbook).expanduser().resolve() if args.workbook else settings.source_workbook
            run = load_weekly_run(workbook, args.date)
            if args.output:
                write_weekly_manifest(run, Path(args.output))
            payload = run.to_manifest()
            if args.json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(
                    f"{run.run_id}: {len(run.programs)} programs "
                    f"from {run.start_date.isoformat()} to {run.end_date.isoformat()}"
                )
            return 0
        if args.command == "build-shell":
            week = args.run_id.split("-", 1)[0]
            workbook = Path(args.workbook).expanduser().resolve() if args.workbook else settings.source_workbook
            template = Path(args.template).expanduser().resolve() if args.template else settings.template_path
            run = load_weekly_run(workbook, week)
            output = Path(args.output).expanduser().resolve() if args.output else default_shell_output(settings.workspace_root, run)
            validation_output = (
                Path(args.validation_output).expanduser().resolve()
                if args.validation_output
                else default_validation_output(settings.workspace_root, run)
            )
            result = build_report_shell(template, output, run)
            write_validation_report(result.validation, validation_output)
            if args.json:
                print(json.dumps(result.validation.to_dict(), ensure_ascii=False, indent=2))
            else:
                status = "PASS" if result.validation.passed else "FAIL"
                print(f"{status}: {result.output_path}")
                print(f"validation: {validation_output}")
            return 0 if result.validation.passed else 1
        if args.command == "draft":
            week = args.run_id.split("-", 1)[0]
            workbook = Path(args.workbook).expanduser().resolve() if args.workbook else settings.source_workbook
            run = load_weekly_run(workbook, week)
            transcripts_dir = (
                Path(args.transcripts_dir).expanduser().resolve()
                if args.transcripts_dir
                else settings.workspace_root / "02_weekly-runs" / run.run_id / "01_source" / "transcripts"
            )
            regulations_dir = (
                Path(args.regulations_dir).expanduser().resolve()
                if args.regulations_dir
                else settings.workspace_root / "01_reference" / "regulations"
            )
            output = Path(args.output).expanduser().resolve() if args.output else default_review_packet_output(settings.workspace_root, run)
            markdown_output = (
                Path(args.markdown_output).expanduser().resolve()
                if args.markdown_output
                else default_review_markdown_output(settings.workspace_root, run)
            )
            result = draft_weekly_review_packets(
                run,
                transcripts_dir,
                regulations_dir,
                context_minutes=settings.timestamp_context_minutes,
                adapter=get_drafting_adapter(args.drafting_adapter or settings.drafting_adapter),
            )
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            markdown_output.parent.mkdir(parents=True, exist_ok=True)
            markdown_output.write_text(render_weekly_review_markdown(result), encoding="utf-8")
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print(
                    f"{run.run_id}: {result['summary']['packets']} draft packets, "
                    f"{result['summary']['qa_failed']} QA failures"
                )
                print(f"review: {output}")
                print(f"markdown: {markdown_output}")
            return 0 if result["summary"]["qa_failed"] == 0 else 1
        if args.command == "export-prompts":
            review_packets = (
                Path(args.review_packets).expanduser().resolve()
                if args.review_packets
                else settings.workspace_root
                / "02_weekly-runs"
                / args.run_id
                / "06_review"
                / f"draft-packets_{args.run_id}.json"
            )
            output_dir = (
                Path(args.output_dir).expanduser().resolve()
                if args.output_dir
                else default_prompt_output_dir(settings.workspace_root, args.run_id)
            )
            style_profiles_path = (
                Path(args.style_profiles).expanduser().resolve()
                if args.style_profiles
                else default_style_profiles_output(settings.workspace_root)
            )
            manifest = export_codex_prompts(
                load_review_packets(review_packets),
                output_dir,
                style_profiles=load_style_profiles(style_profiles_path),
            )
            if args.json:
                print(json.dumps(manifest, ensure_ascii=False, indent=2))
            else:
                print(f"{args.run_id}: {manifest['summary']['prompts']} Codex prompts")
                print(f"index: {manifest['index_path']}")
            return 0
        if args.command == "import-response":
            review_packets = (
                Path(args.review_packets).expanduser().resolve()
                if args.review_packets
                else settings.workspace_root
                / "02_weekly-runs"
                / args.run_id
                / "06_review"
                / f"draft-packets_{args.run_id}.json"
            )
            output_dir = (
                Path(args.output_dir).expanduser().resolve()
                if args.output_dir
                else default_candidate_output_dir(settings.workspace_root, args.run_id)
            )
            manifest = import_codex_response_candidate(
                load_review_packets(review_packets),
                prompt_path=Path(args.prompt),
                response_path=Path(args.response_file),
                output_dir=output_dir,
            )
            if args.json:
                print(json.dumps(manifest, ensure_ascii=False, indent=2))
            else:
                candidate = manifest["imported_candidate"]
                print(f"{args.run_id}: imported Codex response as {candidate['status']}")
                print(f"candidate: {candidate['candidate_markdown_path']}")
                print(f"index: {manifest['index_markdown_path']}")
            return 0
        week = week_range_for(args.date)
        print(week.run_id)
        return 0
    except (ConfigurationError, ResponseImportError, HwpxInsertionError, CapturePackError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _sample_report_paths(workspace_root: Path, sample_reports_dir: Optional[str]) -> list[Path]:
    if sample_reports_dir:
        return sorted(Path(sample_reports_dir).expanduser().resolve().glob("*.hwpx"))
    root = Path(workspace_root)
    paths = list((root / "01_reference" / "sample-reports").glob("*.hwpx"))
    paths.extend((root / "02_weekly-runs").glob("*/07_final/*.hwpx"))
    return sorted(paths)


def _style_profile_report_paths(workspace_root: Path, reports_dir: Optional[str]) -> list[Path]:
    if reports_dir:
        return sorted(Path(reports_dir).expanduser().resolve().glob("*.hwpx"))
    return sorted((Path(workspace_root) / "02_weekly-runs").glob("*/07_final/*.hwpx"))


def _parse_item_numbers(value: str) -> list[int]:
    if not str(value or "").strip():
        return []
    item_numbers = []
    for raw_part in str(value).split(","):
        part = raw_part.strip()
        if not part:
            continue
        try:
            item_number = int(part)
        except ValueError as exc:
            raise CapturePackError(f"invalid capture item number: {part}") from exc
        if item_number < 1:
            raise CapturePackError(f"capture item number must be positive: {item_number}")
        item_numbers.append(item_number)
    return item_numbers


if __name__ == "__main__":
    raise SystemExit(main())
