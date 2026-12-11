import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import MagicMock


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('init_connections', ROOT / 'airflow/init_connections.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ConnectionTests(unittest.TestCase):
    def test_clickhouse_connection_is_shared_http_connection(self):
        session = MagicMock()
        session.query.return_value.filter_by.return_value.first.return_value = None
        connection = MagicMock()
        module.ensure_clickhouse_connection(session, connection, {'CLICKHOUSE_PASSWORD': 'test'})
        self.assertEqual(connection.call_args.kwargs, {
            'conn_id': 'clickhouse_default', 'conn_type': 'http',
            'host': 'http://clickhouse', 'port': 8123, 'login': 'lab', 'password': 'test',
        })

    def test_existing_clickhouse_connection_is_preserved(self):
        session = MagicMock()
        session.query.return_value.filter_by.return_value.first.return_value = object()
        connection = MagicMock()
        module.ensure_clickhouse_connection(session, connection, {})
        connection.assert_not_called()

    def test_creates_only_s3_with_safe_json_encoding(self):
        session = MagicMock()
        session.query.return_value.filter_by.return_value.first.return_value = None
        connection = MagicMock()
        env = {'S3_ACCESS_KEY': 'key', 'S3_SECRET_KEY': 'secret"\\value',
               'S3_ENDPOINT': 'https://s3.example', 'S3_REGION': 'ru-1', 'S3_PATH_STYLE': 'true'}
        module.ensure_connections(session, connection, env)
        self.assertEqual(session.add.call_count, 1)
        connection.assert_called_once()
        s3 = connection.call_args.kwargs
        self.assertEqual(s3['conn_id'], 'selectel_s3')
        self.assertEqual(s3['conn_type'], 'aws')
        self.assertEqual(s3['password'], env['S3_SECRET_KEY'])
        extra = json.loads(s3['extra'])
        self.assertEqual(extra['endpoint_url'], env['S3_ENDPOINT'])
        self.assertEqual(extra['config_kwargs']['s3']['addressing_style'], 'path')

    def test_existing_connections_are_not_overwritten(self):
        session = MagicMock()
        session.query.return_value.filter_by.return_value.first.return_value = object()
        connection = MagicMock()
        module.ensure_connections(session, connection, {})
        connection.assert_not_called()
        session.add.assert_not_called()

    def test_missing_s3_credentials_fails_without_creating_empty_connection(self):
        session = MagicMock()
        session.query.return_value.filter_by.return_value.first.return_value = None
        with self.assertRaisesRegex(ValueError, 'S3_ACCESS_KEY'):
            module.ensure_connections(session, MagicMock(), {})
        session.add.assert_not_called()


if __name__ == '__main__':
    unittest.main()
