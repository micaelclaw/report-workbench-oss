"""Configuration loading and validation."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional


class ConfigurationError(ValueError):
    """Raised when runtime configuration is missing or invalid."""


RUN_ID_RE = re.compile(r"^\d{8}-\d{8}$")


@dataclass(frozen=True)
class Settings:
    """Runtime settings for local-first automation."""

    workspace_root: Path
    source_workbook: Path
    template_path: Path
    timestamp_context_minutes: int = 2
    drafting_mode: str = "review"
    drafting_adapter: str = "local"


def validate_run_id(run_id: str) -> str:
    """Validate the stable weekly run id format."""

    if not RUN_ID_RE.match(run_id):
        raise ConfigurationError(
            "run id must use YYYYMMDD-YYYYMMDD format, for example 20260528-20260603"
        )
    return run_id


def load_settings(
    env: Optional[Mapping[str, str]] = None,
    *,
    workspace_root: Optional[str] = None,
    require_workspace: bool = True,
) -> Settings:
    """Load settings from arguments and environment variables."""

    values = env if env is not None else os.environ
    root_value = workspace_root or values.get("REPORT_WORKBENCH_ROOT")
    if not root_value:
        raise ConfigurationError("REPORT_WORKBENCH_ROOT is required")

    root = Path(root_value).expanduser().resolve()
    if require_workspace and not root.exists():
        raise ConfigurationError(f"workspace root does not exist: {root}")
    if require_workspace and not root.is_dir():
        raise ConfigurationError(f"workspace root is not a directory: {root}")

    workbook_value = values.get(
        "REPORT_WORKBENCH_SOURCE_WORKBOOK",
        "03_registry/sheets/review-workbook.xlsx",
    )
    template_value = values.get(
        "REPORT_WORKBENCH_TEMPLATE",
        "01_reference/templates/review-template_blank-final2_2025.hwpx",
    )
    context_value = values.get("REPORT_WORKBENCH_TIMESTAMP_CONTEXT_MINUTES", "2")
    drafting_mode = values.get("REPORT_WORKBENCH_DRAFTING_MODE", "review")
    drafting_adapter = values.get("REPORT_WORKBENCH_DRAFTING_ADAPTER", "local")

    try:
        context_minutes = int(context_value)
    except ValueError as exc:
        raise ConfigurationError("REPORT_WORKBENCH_TIMESTAMP_CONTEXT_MINUTES must be an integer") from exc
    if context_minutes < 1:
        raise ConfigurationError("REPORT_WORKBENCH_TIMESTAMP_CONTEXT_MINUTES must be at least 1")

    return Settings(
        workspace_root=root,
        source_workbook=_resolve_under_root(root, workbook_value),
        template_path=_resolve_under_root(root, template_value),
        timestamp_context_minutes=context_minutes,
        drafting_mode=drafting_mode,
        drafting_adapter=drafting_adapter,
    )


def _resolve_under_root(root: Path, value: str) -> Path:
    path = Path(value).expanduser()
    if path.is_absolute():
        return path.resolve()
    return (root / path).resolve()
