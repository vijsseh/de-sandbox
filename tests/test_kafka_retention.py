from pathlib import Path
import unittest


class KafkaRetentionTests(unittest.TestCase):
    def test_kafka_has_50_mib_retention_and_one_default_partition(self):
        compose = (Path(__file__).parents[1] / "compose.yaml").read_text()
        self.assertIn("KAFKA_LOG_RETENTION_BYTES: 52428800", compose)
        self.assertIn("KAFKA_LOG_RETENTION_CHECK_INTERVAL_MS: 60000", compose)
        self.assertIn("KAFKA_NUM_PARTITIONS: 1", compose)
        self.assertIn("PRODUCER_RATE: ${PRODUCER_RATE:-10}", compose)
        producer = (Path(__file__).parents[1] / "images" / "producer" / "producer.py").read_text()
        self.assertIn('os.getenv("PRODUCER_RATE", "10")', producer)


if __name__ == "__main__":
    unittest.main()
