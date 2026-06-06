import tempfile
import unittest
import zipfile
from pathlib import Path

from report_workbench.prompt_packets import render_codex_prompt
from report_workbench.style_profiles import (
    build_style_profiles,
    extract_report_blocks,
    profile_for_program,
)


class StyleProfilesTest(unittest.TestCase):
    def test_extract_report_blocks_parses_sections_and_infers_channel(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "final-report_20260514-20260520.hwpx"
            _write_hwpx(
                report,
                [
                    "검토기준 위반사항 및 특이사항",
                    "프로그램명",
                    "(부제명)",
                    "배한수",
                    "‘Case Study Weekly(92회)’",
                    "자료시간",
                    "2026년 5월 17일(일) 21:10~22:40",
                    "○ 자료내용",
                    "- 의뢰인이 가족 갈등과 사건 배경을 설명하는 흐름을 전달함",
                    "○ 검토내용",
                    '- <22:08~22:10> "민감한 개인 정보를 반복해 제시함" 민감한 개인정보를 불필요하게 반복해 독자에게 불편을 줄 우려가 있음',
                    "- 관련 기준: 자료검토에 관한 기준 제27조(품위 유지)",
                ],
            )

            blocks = extract_report_blocks(report)

        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0]["channel"], "SampleSourceA")
        self.assertEqual(blocks[0]["program_title_base"], "Case Study Weekly")
        self.assertEqual(len(blocks[0]["source_content"]), 1)
        self.assertEqual(len(blocks[0]["problem_lines"]), 1)

    def test_build_style_profiles_groups_by_base_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "final-report_20260514-20260520.hwpx"
            _write_hwpx(
                report,
                [
                    "검토기준 위반사항 및 특이사항",
                    "프로그램명",
                    "(부제명)",
                    "SampleSourceA",
                    "‘Case Study Weekly(739회)<예언 괴담>’",
                    "○ 검토내용",
                    '- <18:59~19:02> "검증되지 않은 예측" 비과학적 내용을 사실처럼 다루어 객관성 검토가 필요함',
                    "- 관련 기준: 자료검토에 관한 기준 제14조(객관성)",
                    "검토기준 위반사항 및 특이사항",
                    "프로그램명",
                    "(부제명)",
                    "SampleSourceA",
                    "‘Case Study Weekly(740회)’",
                    "○ 검토내용",
                    '- <18:18~18:19> "몸싸움 화면" 일방 당사자 진술을 과도하게 부각하여 편파적 인상을 줄 우려가 있음',
                    "- 관련 기준: 자료검토에 관한 기준 제14조(객관성)",
                ],
            )

            report_payload = build_style_profiles([report])
            profile = profile_for_program(
                report_payload,
                {"channel": "SampleSourceA", "program_title": "Case Study Weekly(741회)<다른 사건>"},
            )

        self.assertIsNotNone(profile)
        self.assertEqual(profile["report_blocks"], 2)
        self.assertEqual(profile["problem_blocks"], 2)
        self.assertEqual(profile["common_rules"][0]["rule"], "제14조(객관성)")

    def test_problem_section_stops_at_next_circle_heading(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "final-report_20260514-20260520.hwpx"
            _write_hwpx(
                report,
                [
                    "검토기준 위반사항 및 특이사항",
                    "프로그램명",
                    "(부제명)",
                    "SampleSourceA",
                    "‘Evidence Lab(55회)’",
                    "○ 검토내용",
                    "- 없음",
                    "○ 간접광고 및 협찬 고지",
                    "- 해당사항 없음",
                ],
            )

            report_payload = build_style_profiles([report])
            profile = profile_for_program(
                report_payload,
                {"channel": "SampleSourceA", "program_title": "Evidence Lab(56회)"},
            )

        self.assertIsNotNone(profile)
        self.assertEqual(profile["problem_blocks"], 0)

    def test_render_prompt_includes_style_profile(self):
        prompt = render_codex_prompt(
            {
                "program": {
                    "channel": "SampleSourceA",
                    "program_title": "Case Study Weekly(741회)",
                },
                "evidence": [],
                "candidates": [],
                "sections": {"source_content": [], "problem_content": []},
                "style_profile": {
                    "channel": "SampleSourceA",
                    "program_title_base": "Case Study Weekly",
                    "report_blocks": 2,
                    "problem_blocks": 2,
                    "guidance": ["범죄·사건 재구성에서는 피해자 인권을 우선 점검함"],
                    "common_rules": [{"rule": "제14조(객관성)", "count": 2}],
                    "example_problem_lines": [
                        '<18:59~19:02> "검증되지 않은 예측" 비과학적 내용을 사실처럼 다룸'
                    ],
                },
            }
        )

        self.assertIn("## 과거 보고서 작성 스타일", prompt)
        self.assertIn("Case Study Weekly", prompt)
        self.assertIn("제14조(객관성)", prompt)


def _write_hwpx(path, lines):
    texts = "".join(f"<hp:p><hp:run><hp:t>{line}</hp:t></hp:run></hp:p>" for line in lines)
    section = f'<root xmlns:hp="urn:test">{texts}</root>'
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("Contents/section0.xml", section.encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
