from pathlib import Path
import unittest


class ProductPlanTests(unittest.TestCase):
    def test_product_plan_has_three_learning_modes_and_mvp(self):
        document = (Path(__file__).parents[1] / "docs" / "learning-platform-plan.md").read_text()
        for heading in ("Свободная песочница", "Задачи", "Campaign", "MVP"):
            self.assertIn(heading, document)
        self.assertIn("checker", document)
        self.assertIn("изоляц", document.lower())


if __name__ == "__main__":
    unittest.main()
