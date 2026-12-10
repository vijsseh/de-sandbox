import json
import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def notebook_code(path):
    notebook = json.loads(path.read_text())
    return "\n".join(
        "".join(cell.get("source", []))
        for cell in notebook["cells"]
        if cell.get("cell_type") == "code"
    )


class SparkExampleTests(unittest.TestCase):
    def test_kafka_s3_lesson_is_valid_and_uses_checkpointed_streaming(self):
        path = ROOT / "jupyterhub/lessons/03_kafka_to_s3_streaming.ipynb"
        code = notebook_code(path)
        ast.parse(code)
        self.assertIn("format(\"kafka\")", code)
        self.assertIn("writeStream", code)
        self.assertIn("checkpointLocation", code)
        self.assertIn(".format(\"parquet\")", code)
        self.assertIn("s3a://", code)
        self.assertNotIn("AWS_SECRET_ACCESS_KEY", code)
        self.assertIn("os.environ[\"KAFKA_PASSWORD\"]", code)

    def test_spark_dependencies_include_kafka_and_s3a(self):
        pom = (ROOT / "spark/dependencies/pom.xml").read_text()
        self.assertIn("hadoop-aws", pom)
        self.assertIn("spark-sql-kafka-0-10", pom)
