"""Run inside the portal image with unittest (no additional test dependencies)."""
import os
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

directory = tempfile.TemporaryDirectory()
os.environ.update(ADMIN_TOKEN='test-only', DATABASE_URL='sqlite:///' + directory.name + '/portal.db')
from fastapi import HTTPException
from app.main import clickhouse_query, ClickHouseQuery, settings


class ConsoleApiTests(unittest.TestCase):
    @patch('app.main.execute_query')
    def test_anonymous_request_does_not_execute_sql(self, execute):
        with self.assertRaises(HTTPException) as error:
            clickhouse_query(ClickHouseQuery(sql='SELECT 1'), portal_session=None, origin=None)
        self.assertEqual(error.exception.status_code, 401)
        execute.assert_not_called()

    @patch('app.main.execute_query')
    @patch('app.main.current_student', return_value=SimpleNamespace(username='alice'))
    def test_database_comes_from_authenticated_profile(self, student, execute):
        execute.return_value = {'database': 'student_alice', 'result': {'text': ''}}
        result = clickhouse_query(ClickHouseQuery(sql='SELECT 1'), portal_session='session', origin=None)
        student.assert_called_once_with('session')
        execute.assert_called_once_with('alice', 'SELECT 1')
        self.assertEqual(result['database'], 'student_alice')

    @patch('app.main.execute_query')
    def test_foreign_origin_is_rejected(self, execute):
        with self.assertRaises(HTTPException) as error:
            clickhouse_query(ClickHouseQuery(sql='DROP TABLE t'), portal_session='session', origin='https://evil.example')
        self.assertEqual(error.exception.status_code, 403)
        execute.assert_not_called()


if __name__ == '__main__':
    unittest.main()
