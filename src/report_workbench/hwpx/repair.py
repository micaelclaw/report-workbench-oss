"""HWPX repair placeholders.

Repair behavior is intentionally separate from diagnostics. U6 only makes
findings observable; later units can implement targeted repairs that write
separate artifacts.
"""

from __future__ import annotations

from pathlib import Path

from .diagnostics import DiagnosticReport


def repair_not_implemented(path: Path) -> DiagnosticReport:
    """Return the current diagnostics without modifying the file."""

    from .diagnostics import validate_hwpx

    return validate_hwpx(path)

