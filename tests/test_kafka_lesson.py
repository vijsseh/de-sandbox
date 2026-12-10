import json
from pathlib import Path


LESSONS = Path(__file__).parents[1] / "jupyterhub" / "lessons"


def _source() -> str:
    notebook = next(LESSONS.glob("*.ipynb"))
    data = json.loads(notebook.read_text())
    return "\n".join("".join(cell.get("source", [])) for cell in data["cells"])


def test_only_simple_kafka_lesson_remains():
    assert [p.name for p in LESSONS.glob("*.ipynb")] == ["01_kafka_read.ipynb"]


def test_kafka_lesson_is_non_aggregating_and_uses_local_two():
    source = _source()
    assert '.master("local[2]")' in source
    assert '.format("kafka")' in source
    assert '.option("kafka.bootstrap.servers", "kafka:9092")' in source
    assert '.option("subscribe", "orders")' in source
    assert '.format("console")' in source
    assert '.format("parquet")' in source
    assert 's3a://' in source
    assert ".groupBy(" not in source
    assert "awaitTermination" in source


def test_spark_defaults_avoid_fixed_port_collisions():
    config = (LESSONS.parents[1] / "spark" / "config" / "spark-defaults.conf").read_text()
    assert "spark.master                     local[2]" in config
    assert "spark.driver.port                0" in config
    assert "spark.blockManager.port          0" in config
    assert "spark.ui.port                    4040" in config
    assert "spark.ui.reverseProxy            false" in config
    assert "spark.port.maxRetries            0" in config
