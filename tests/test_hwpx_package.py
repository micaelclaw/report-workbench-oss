import tempfile
import unittest
import zipfile
from pathlib import Path

from report_workbench.hwpx import validate_hwpx
from report_workbench.hwpx.package import read_hwpx_files, save_hwpx_preserving_package


class HwpxPackageTest(unittest.TestCase):
    def test_save_patches_deflate_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source.hwpx"
            output = Path(tmp) / "output.hwpx"
            with zipfile.ZipFile(source, "w") as zf:
                zf.writestr(
                    "Contents/section0.xml",
                    b'<root xmlns:hp="urn:test"><hp:tbl id="1" rowCnt="1"><hp:tr/></hp:tbl></root>',
                    compress_type=zipfile.ZIP_DEFLATED,
                )
            files, infos = read_hwpx_files(source)

            save_hwpx_preserving_package(output, files, infos)
            report = validate_hwpx(output)

        self.assertTrue(report.passed)
        self.assertFalse(any(finding.id == "ZIP_FLAG" for finding in report.findings))


if __name__ == "__main__":
    unittest.main()

