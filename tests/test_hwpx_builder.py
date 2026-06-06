import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path

from report_workbench.hwpx.builder import build_report_shell
from report_workbench.models import ProgramRow, WeeklyRun


class HwpxBuilderTest(unittest.TestCase):
    def test_build_shell_from_synthetic_template(self):
        with tempfile.TemporaryDirectory() as tmp:
            template = Path(tmp) / "template.hwpx"
            output = Path(tmp) / "shell.hwpx"
            _write_template(template)
            run = WeeklyRun(
                run_id="20260528-20260603",
                start_date=date(2026, 5, 28),
                end_date=date(2026, 6, 3),
                programs=[
                    _program("Sample Case(43회)", date(2026, 5, 28), 60, 60),
                    _program("Daily Review 5(1642회)", date(2026, 6, 1), 40, 100),
                    _program("파워인터뷰 화제인(224회)<대표 인터뷰>", date(2026, 5, 29), 50, 150),
                ],
            )

            result = build_report_shell(template, output, run)
            with zipfile.ZipFile(output) as zf:
                section = zf.read("Contents/section0.xml").decode("utf-8")

        self.assertTrue(result.validation.passed)
        self.assertIn("Sample Case(43회)", section)
        self.assertIn("Daily Review 5(1642회)", section)
        self.assertIn("파워인터뷰 화제인(224회)&lt;대표 인터뷰&gt;", section)
        self.assertIn("2026년 5월 28일(목) 06:50~07:50", section)
        self.assertIn("총 150분", section)
        self.assertEqual(section.count("검토기준 위반사항"), 1)
        self.assertIn("○ 검토내용", section)


def _program(title, source_date, duration, cumulative):
    return ProgramRow(
        source_date=source_date,
        source_time="06:50~07:50",
        duration_minutes=duration,
        daily_cumulative_minutes=cumulative,
        source_detail="본방",
        channel="ReviewDesk",
        program_title=title,
        program_type="경제",
        planner="기획자",
        director="연출자",
        cast="진행자",
        writer="-",
        producer="제작사",
        rating="전체관람가",
        overview="프로그램 개요",
        source_row=2,
    )


def _write_template(path):
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("Contents/section0.xml", _section().encode("utf-8"), compress_type=zipfile.ZIP_STORED)


def _section():
    return (
        '<hs:sec xmlns:hs="urn:test" xmlns:hp="urn:test">'
        + _list_table(1)
        + _list_table(2)
        + _list_table(3)
        + _violation_block(90)
        + _audit_block(10)
        + _audit_block(20)
        + "</hs:sec>"
    )


def _list_table(table_id):
    return (
        f'<hp:tbl id="{table_id}" rowCnt="4">'
        + _row(0, ["순서", "날짜", "자료시간", "채널", "프 로 그 램 명", "부문", "비고"])
        + _row(1, ["1", "3/12<hp:lineBreak/>(60분)", "06:50~07:50<hp:lineBreak/>(60분)", "채널", "프로그램", "경제", "본방"])
        + _row(2, ["", "", "", "", "", "", ""])
        + _row(3, ["총 60분"])
        + "</hp:tbl>"
    )


def _audit_block(table_id):
    return (
        f'<hp:p><hp:run><hp:tbl id="{table_id}" rowCnt="1"><hp:tr><hp:tc><hp:subList><hp:p><hp:run><hp:t>방 송 심 의 일 지</hp:t></hp:run></hp:p></hp:subList><hp:cellAddr rowAddr="0"/></hp:tc></hp:tr></hp:tbl></hp:run></hp:p>'
        f'<hp:p><hp:run><hp:tbl id="{table_id + 1}" rowCnt="6"><hp:tr><hp:tc><hp:subList>'
        + _texts(
            [
                "자료사명 ",
                "‘프로그램 제목’",
                "○○○",
                "○○○",
                "진행자/출연자(소속)",
                "2024년 1월 16일(금) 20:30~21:20",
                "○○○",
                "○○○",
                "○○○○○",
                "○○○○○",
                "○ 프로그램 개요",
                "- 해당 프로그램이 어떤 것인지 알 수 있도록 설명",
                "○ 자료내용",
                "- 해당 프로그램의 자료 내용 설명",
                "○ 검토내용",
                "- 없음",
            ]
        )
        + '</hp:subList><hp:cellAddr rowAddr="0"/></hp:tc></hp:tr><hp:tr/><hp:tr/><hp:tr/><hp:tr/><hp:tr/></hp:tbl></hp:run></hp:p>'
    )


def _violation_block(table_id):
    return (
        f'<hp:p><hp:run><hp:tbl id="{table_id}" rowCnt="1"><hp:tr><hp:tc><hp:subList><hp:p><hp:run><hp:t>검토기준 위반사항 및 특이사항</hp:t></hp:run></hp:p></hp:subList><hp:cellAddr rowAddr="0"/></hp:tc></hp:tr></hp:tbl></hp:run></hp:p>'
        f'<hp:p><hp:run><hp:tbl id="{table_id + 1}" rowCnt="6"><hp:tr><hp:tc><hp:subList>'
        + _texts(
            [
                "자료사명 ",
                "‘프로그램 제목’",
                "○○○",
                "○○○",
                "진행자/출연자",
                "2024년 1월 16일(금) 20:30~21:20",
                "○○○",
                "○○○",
                "○○○○○",
                "○○○○○",
                "○ 검토내용",
                "- &lt;20:55~20:59&gt; 해당 자료 시간 표시한 후, 검토기준을 위반한 것으로 판단되는 내용을 요약하여 기술",
                "- 위 검토내용에 대한 관련 기준 명시",
            ]
        )
        + '</hp:subList><hp:cellAddr rowAddr="0"/></hp:tc></hp:tr><hp:tr/><hp:tr/><hp:tr/><hp:tr/><hp:tr/></hp:tbl></hp:run></hp:p>'
    )


def _row(row_addr, values):
    cells = "".join(
        f'<hp:tc><hp:subList><hp:p><hp:run><hp:t>{value}</hp:t></hp:run></hp:p></hp:subList><hp:cellAddr rowAddr="{row_addr}"/></hp:tc>'
        for value in values
    )
    return f"<hp:tr>{cells}</hp:tr>"


def _texts(values):
    return "".join(f'<hp:p paraPrIDRef="17"><hp:run><hp:t>{value}</hp:t></hp:run></hp:p>' for value in values)


if __name__ == "__main__":
    unittest.main()
