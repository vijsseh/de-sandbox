import json
from pathlib import Path


def test_kafka_s3_connection_lesson_uses_shared_s3_environment_and_avro():
    path = Path(__file__).parents[1] / "jupyterhub" / "lessons" / "connections" / "kafka_s3_test.ipynb"
    source = "\n".join("".join(cell.get("source", [])) for cell in json.loads(path.read_text())["cells"])
    assert "S3_ACCESS_KEY" in source
    assert "S3_SECRET_KEY" in source
    assert "SimpleAWSCredentialsProvider" in source
    assert "from_avro" in source
    assert "SCHEMA_REGISTRY_URL" in source
    assert "s3a://{S3_BUCKET}/flink_test" not in source
    assert "s3a://{S3_BUCKET}/kafka_orders" in source
