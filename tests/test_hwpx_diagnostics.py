import tempfile
import unittest
import zipfile
from pathlib import Path

from report_workbench.hwpx import validate_hwpx


class HwpxDiagnosticsTest(unittest.TestCase):
    def test_valid_minimal_package_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "valid.hwpx"
            _write_hwpx(path, _section_xml())

            report = validate_hwpx(path)

        self.assertTrue(report.passed)
        self.assertEqual(report.findings, [])

    def test_missing_section_is_critical(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "missing.hwpx"
            with zipfile.ZipFile(path, "w") as zf:
                zf.writestr("mimetype", b"application/hancom")

            report = validate_hwpx(path)

        self.assertFalse(report.passed)
        self.assertEqual(report.findings[0].id, "NO_REQUIRED_ENTRY")
        self.assertEqual(report.findings[0].severity, "CRITICAL")

    def test_xml_parse_error_is_critical(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad-xml.hwpx"
            _write_hwpx(path, "<root>")

            report = validate_hwpx(path)

        self.assertFalse(report.passed)
        self.assertEqual(report.findings[0].id, "XML_PARSE")

    def test_duplicate_table_ids_are_high_severity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "duplicate.hwpx"
            _write_hwpx(path, _section_xml(extra_table='<hp:tbl id="1" rowCnt="1"><hp:tr/></hp:tbl>'))

            report = validate_hwpx(path)

        self.assertEqual([finding.id for finding in report.findings], ["TBL_ID_DUP"])
        self.assertFalse(report.passed)

    def test_row_count_mismatch_is_high_severity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rowcnt.hwpx"
            _write_hwpx(path, _section_xml(row_count=2))

            report = validate_hwpx(path)

        self.assertEqual(report.findings[0].id, "ROWCNT_MISMATCH")
        self.assertEqual(report.findings[0].detail[0]["declared"], 2)
        self.assertEqual(report.findings[0].detail[0]["actual"], 1)

    def test_style_reference_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "style.hwpx"
            _write_hwpx(
                path,
                _section_xml(prefix='<hp:p paraPrIDRef="9" charPrIDRef="8"/>'),
                header='<root xmlns:hh="urn:test"><hh:paraPr id="1"/><hh:charPr id="2"/></root>',
            )

            report = validate_hwpx(path)

        self.assertTrue(any(finding.id == "PARAPR_REF" for finding in report.findings))
        self.assertTrue(any(finding.id == "CHARPR_REF" for finding in report.findings))
        self.assertTrue(report.passed)

    def test_deflated_entry_without_flag_is_high_severity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deflated.hwpx"
            _write_hwpx(path, _section_xml(), compression=zipfile.ZIP_DEFLATED)

            report = validate_hwpx(path)

        self.assertTrue(any(finding.id == "ZIP_FLAG" for finding in report.findings))
        self.assertFalse(report.passed)


def _section_xml(row_count=1, extra_table="", prefix=""):
    return (
        '<root xmlns:hp="urn:test">'
        f"{prefix}"
        f'<hp:tbl id="1" rowCnt="{row_count}"><hp:tr/></hp:tbl>'
        f"{extra_table}"
        "</root>"
    )


def _write_hwpx(path, section, header=None, compression=zipfile.ZIP_STORED):
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("Contents/section0.xml", section.encode("utf-8"), compress_type=compression)
        if header:
            zf.writestr("Contents/header.xml", header.encode("utf-8"), compress_type=zipfile.ZIP_STORED)


if __name__ == "__main__":
    unittest.main()

