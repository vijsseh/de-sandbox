from pathlib import Path
import unittest


class ClickHouseLogRetentionTests(unittest.TestCase):
    def test_system_logs_have_bounded_retention(self):
        config = (Path(__file__).parents[1] / "clickhouse" / "config.d" / "lab.xml").read_text()
        for table in ("trace_log", "text_log", "metric_log", "asynchronous_metric_log", "part_log", "query_views_log"):
            self.assertIn(f"<{table}>", config)
            self.assertIn("<ttl>event_date + INTERVAL 3 DAY DELETE</ttl>", config)


if __name__ == "__main__":
    unittest.main()
