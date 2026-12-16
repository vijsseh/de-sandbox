from pathlib import Path
import unittest


ROOT = Path(__file__).parents[1]
THEORY = ROOT / "portal" / "frontend" / "public" / "theory"


class TheoryTests(unittest.TestCase):
    def test_theory_materials_include_readme_and_ten_lessons(self):
        names = {path.name for path in THEORY.glob("*.md")}
        self.assertIn("README.md", names)
        self.assertIn("streaming_lab_assignment_v3.md", names)
        for index in range(1, 11):
            self.assertTrue(any(name.startswith(f"{index:02d}-") for name in names))

    def test_workspace_exposes_theory_tab(self):
        source = (ROOT / "portal" / "frontend" / "src" / "main.tsx").read_text()
        self.assertIn('"Теория"', source)
        self.assertIn("<Theory", source)

    def test_workspace_links_streaming_assignment(self):
        source = (ROOT / "portal" / "frontend" / "src" / "Theory.tsx").read_text()
        self.assertIn('"streaming_lab_assignment_v3.md"', source)
        self.assertIn('"Практическое задание"', source)

    def test_theory_renders_markdown_as_html(self):
        source = (ROOT / "portal" / "frontend" / "src" / "Theory.tsx").read_text()
        self.assertIn('from "marked"', source)
        self.assertIn("dangerouslySetInnerHTML", source)
