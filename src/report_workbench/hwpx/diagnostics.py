"""HWPX structure diagnostics."""

from __future__ import annotations

import re
import struct
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional


REQUIRED_ENTRIES = ("Contents/section0.xml",)


@dataclass(frozen=True)
class DiagnosticFinding:
    """One HWPX validation finding."""

    id: str
    severity: str
    description: str
    detail: Any = None
    repairable: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "severity": self.severity,
            "description": self.description,
            "detail": self.detail,
            "repairable": self.repairable,
        }


@dataclass(frozen=True)
class DiagnosticReport:
    """A complete HWPX diagnostic report."""

    path: Path
    findings: List[DiagnosticFinding]

    @property
    def passed(self) -> bool:
        return not any(finding.severity in {"CRITICAL", "HIGH"} for finding in self.findings)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": str(self.path),
            "passed": self.passed,
            "findings": [finding.to_dict() for finding in self.findings],
        }


def validate_hwpx(path: Path) -> DiagnosticReport:
    """Run mandatory HWPX structure diagnostics."""

    path = Path(path).expanduser().resolve()
    findings: List[DiagnosticFinding] = []

    try:
        with zipfile.ZipFile(path, "r") as zf:
            infos = zf.infolist()
            names = zf.namelist()
            files = {info.filename: zf.read(info.filename) for info in infos}
    except Exception as exc:
        return DiagnosticReport(
            path=path,
            findings=[
                DiagnosticFinding(
                    "ZIP_OPEN",
                    "CRITICAL",
                    "ZIP package could not be opened",
                    str(exc),
                )
            ],
        )

    for required in REQUIRED_ENTRIES:
        if required not in names:
            findings.append(
                DiagnosticFinding(
                    "NO_REQUIRED_ENTRY",
                    "CRITICAL",
                    f"Missing required entry: {required}",
                    required,
                )
            )
    if any(finding.id == "NO_REQUIRED_ENTRY" for finding in findings):
        return DiagnosticReport(path=path, findings=findings)

    findings.extend(_zip_flag_findings(path, infos))
    section = files["Contents/section0.xml"].decode("utf-8", errors="replace")

    xml_error = _xml_parse_error(section)
    if xml_error:
        findings.append(
            DiagnosticFinding(
                "XML_PARSE",
                "CRITICAL",
                "Contents/section0.xml is not parseable XML",
                xml_error,
            )
        )
        return DiagnosticReport(path=path, findings=findings)

    findings.extend(_duplicate_table_id_findings(section))
    findings.extend(_row_count_findings(section))
    header = files.get("Contents/header.xml")
    if header:
        findings.extend(_style_reference_findings(section, header.decode("utf-8", errors="replace")))

    return DiagnosticReport(path=path, findings=findings)


def _zip_flag_findings(path: Path, infos: List[zipfile.ZipInfo]) -> List[DiagnosticFinding]:
    raw = path.read_bytes()
    central_records = _central_directory_records(raw)
    bad = []

    for info in infos:
        if info.compress_type != zipfile.ZIP_DEFLATED:
            continue
        local_flag = struct.unpack_from("<H", raw, info.header_offset + 6)[0]
        central = central_records.get(info.filename)
        central_flag = central["flag"] if central else None
        if not (local_flag & 0x0004) or central_flag is None or not (central_flag & 0x0004):
            bad.append(
                {
                    "filename": info.filename,
                    "local_flag": f"0x{local_flag:04X}",
                    "central_flag": f"0x{central_flag:04X}" if central_flag is not None else None,
                }
            )

    if not bad:
        return []
    return [
        DiagnosticFinding(
            "ZIP_FLAG",
            "HIGH",
            "DEFLATED entries are missing required general-purpose flag 0x0004",
            bad,
            repairable=True,
        )
    ]


def _central_directory_records(raw: bytes) -> Dict[str, Dict[str, int]]:
    eocd = raw.rfind(b"PK\x05\x06")
    if eocd < 0:
        return {}
    cd_size = struct.unpack_from("<I", raw, eocd + 12)[0]
    cd_offset = struct.unpack_from("<I", raw, eocd + 16)[0]
    records: Dict[str, Dict[str, int]] = {}
    pos = cd_offset

    while pos < cd_offset + cd_size:
        if raw[pos : pos + 4] != b"PK\x01\x02":
            break
        flag = struct.unpack_from("<H", raw, pos + 8)[0]
        method = struct.unpack_from("<H", raw, pos + 10)[0]
        filename_len = struct.unpack_from("<H", raw, pos + 28)[0]
        extra_len = struct.unpack_from("<H", raw, pos + 30)[0]
        comment_len = struct.unpack_from("<H", raw, pos + 32)[0]
        filename = raw[pos + 46 : pos + 46 + filename_len].decode("utf-8", errors="replace")
        records[filename] = {"flag": flag, "method": method}
        pos += 46 + filename_len + extra_len + comment_len
    return records


def _xml_parse_error(section: str) -> Optional[str]:
    try:
        try:
            from lxml import etree

            etree.fromstring(section.encode("utf-8"))
        except ImportError:
            import xml.etree.ElementTree as etree

            etree.fromstring(section)
    except Exception as exc:
        return str(exc)
    return None


def _duplicate_table_id_findings(section: str) -> List[DiagnosticFinding]:
    table_ids = re.findall(r"<hp:tbl\b[^>]*\bid=\"(\d+)\"", section)
    duplicates = {table_id: count for table_id, count in Counter(table_ids).items() if count > 1}
    if not duplicates:
        return []
    return [
        DiagnosticFinding(
            "TBL_ID_DUP",
            "HIGH",
            "Duplicate hp:tbl id values found",
            duplicates,
            repairable=True,
        )
    ]


def _row_count_findings(section: str) -> List[DiagnosticFinding]:
    table_pattern = re.compile(r"<hp:tbl\b[^>]*>.*?</hp:tbl>", re.DOTALL)
    mismatches = []
    for match in table_pattern.finditer(section):
        table_xml = match.group(0)
        row_count = re.search(r"\browCnt=\"(\d+)\"", table_xml)
        if not row_count:
            continue
        declared = int(row_count.group(1))
        actual = len(re.findall(r"<hp:tr\b", table_xml))
        if declared != actual:
            table_id = re.search(r"\bid=\"(\d+)\"", table_xml)
            mismatches.append(
                {
                    "table_id": table_id.group(1) if table_id else None,
                    "declared": declared,
                    "actual": actual,
                    "position": match.start(),
                }
            )
    if not mismatches:
        return []
    return [
        DiagnosticFinding(
            "ROWCNT_MISMATCH",
            "HIGH",
            "hp:tbl rowCnt does not match actual hp:tr count",
            mismatches,
            repairable=True,
        )
    ]


def _style_reference_findings(section: str, header: str) -> List[DiagnosticFinding]:
    findings: List[DiagnosticFinding] = []
    para_defs = set(re.findall(r"<hh:paraPr\b[^>]*\bid=\"(\d+)\"", header))
    char_defs = set(re.findall(r"<hh:charPr\b[^>]*\bid=\"(\d+)\"", header))
    para_refs = set(re.findall(r"paraPrIDRef=\"(\d+)\"", section))
    char_refs = set(re.findall(r"charPrIDRef=\"(\d+)\"", section))

    missing_para = sorted(para_refs - para_defs, key=_sort_int_text)
    missing_char = sorted(char_refs - char_defs, key=_sort_int_text)
    if missing_para:
        findings.append(
            DiagnosticFinding(
                "PARAPR_REF",
                "MEDIUM",
                "section0.xml references undefined paraPr ids",
                missing_para,
            )
        )
    if missing_char:
        findings.append(
            DiagnosticFinding(
                "CHARPR_REF",
                "MEDIUM",
                "section0.xml references undefined charPr ids",
                missing_char,
            )
        )
    return findings


def _sort_int_text(value: str) -> int:
    try:
        return int(value)
    except ValueError:
        return 0

