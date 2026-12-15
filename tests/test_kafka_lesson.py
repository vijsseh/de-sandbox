import json
from pathlib import Path


LESSONS = Path(__file__).parents[1] / "jupyterhub" / "lessons"


def _source() -> str:
    notebook = next(LESSONS.glob("*.ipynb"))
    data = json.loads(notebook.read_text())
    return "\n".join("".join(cell.get("source", [])) for cell in data["cells"])


def test_only_simple_kafka_lesson_remains():
    assert "01_kafka_read.ipynb" in [p.name for p in LESSONS.glob("*.ipynb")]


def test_kafka_lesson_is_non_aggregating_and_uses_local_two():
    source = _source()
    assert ".master('local[2]')" in source
    assert ".format('kafka')" in source
    assert ".option('kafka.bootstrap.servers', BOOTSTRAP)" in source
    assert ".option('subscribe', 'product_views,payments')" in source
    assert '"orders"' in source
    assert "Schema Registry" in source
    assert 'spark.hadoop.fs.s3a.access.key' in source
    assert 'S3_ACCESS_KEY' in source
    assert 'S3_SECRET_KEY' in source
    assert ".format('console')" in source
    assert ".format('parquet')" in source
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


def test_streaming_producer_uses_schema_registry_and_three_topics():
    producer = (LESSONS.parents[1] / "images" / "producer" / "producer.py").read_text()
    assert "SchemaRegistryClient" in producer
    assert "AvroSerializer" in producer
    assert '"product_views", "orders", "payments"' in producer
    assert "SCHEMA_REGISTRY_URL" in producer
    assert "auto.register.schemas" in producer


def test_compose_provides_schema_registry_to_producer():
    compose = (LESSONS.parents[1] / "compose.yaml").read_text()
    assert "schema-registry:" in compose
    assert "SCHEMA_REGISTRY_URL: http://schema-registry:8081" in compose
    assert "schema-registry" in compose.split("kafka-producer:", 1)[1].split("kafka:", 1)[0]
