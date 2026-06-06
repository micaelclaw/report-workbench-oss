import tempfile
import unittest
from pathlib import Path

from report_workbench.config import ConfigurationError
from report_workbench.regulations import find_regulation_references, load_regulation_index


class RegulationTest(unittest.TestCase):
    def test_loads_articles_from_markdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "regulation_source-review.md").write_text(
                "# 자료검토에 관한 기준\n\n제9조(공정성) 자료은 진실을 왜곡하지 아니하여야 한다.\n",
                encoding="utf-8",
            )

            index = load_regulation_index(root)

        self.assertEqual(len(index.references), 1)
        self.assertEqual(index.references[0].regulation_name, "자료검토에 관한 기준")
        self.assertEqual(index.references[0].article, "제9조")
        self.assertEqual(index.references[0].title, "공정성")

    def test_keyword_lookup_returns_relevant_article(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "regulation_home-shopping-review.md").write_text(
                "# 상품소개 및 판매자료 검토에 관한 기준\n\n"
                "제58조(투자자문업ㆍ투자일임업) 투자 운용실적을 보장하는 표현을 하여서는 아니 된다.\n",
                encoding="utf-8",
            )
            index = load_regulation_index(root)

            matches = find_regulation_references("투자 수익 보장 운용실적", index)

        self.assertEqual(matches[0].article, "제58조")

    def test_missing_index_is_blocking_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ConfigurationError):
                load_regulation_index(Path(tmp))


if __name__ == "__main__":
    unittest.main()
