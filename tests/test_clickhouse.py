import importlib.util
import json
import ast
import os
import re
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('clickhouse', ROOT / 'portal/backend/app/clickhouse.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ClickHouseTests(unittest.TestCase):
    @patch.object(module.requests, 'post')
    def test_console_uses_personal_database_and_limits_results(self, post):
        response = post.return_value
        response.status_code = 200
        response.iter_content.return_value = [b'{"meta":[{"name":"n"}],"data":[{"n":1}],"rows":1}']
        result = module.execute_query('alice', 'SELECT 1 AS n', {'CLICKHOUSE_PASSWORD': 'test'})
        self.assertEqual(result['database'], 'student_alice')
        self.assertEqual(result['result']['data'], [{'n': 1}])
        self.assertEqual(post.call_args.kwargs['params']['database'], 'student_alice')
        self.assertEqual(post.call_args.kwargs['params']['max_result_rows'], 1000)
        self.assertEqual(post.call_args.kwargs['params']['max_execution_time'], 10)
        response.close.assert_called_once()

    @patch.object(module.requests, 'post')
    def test_console_accepts_ddl_and_rejects_empty_sql(self, post):
        post.return_value.status_code = 200
        post.return_value.iter_content.return_value = []
        self.assertEqual(module.execute_query('alice', 'CREATE TABLE t (n UInt8) ENGINE=Memory',
                                             {'CLICKHOUSE_PASSWORD': 'test'})['result'], {'text': ''})
        with self.assertRaises(ValueError):
            module.execute_query('alice', '   ', {'CLICKHOUSE_PASSWORD': 'test'})

    @patch.object(module.requests, 'post')
    def test_numeric_text_format_and_block_sized_limits(self, post):
        post.return_value.status_code = 200
        post.return_value.iter_content.return_value = [b'42\n']
        self.assertEqual(module.execute_query('alice', 'SELECT 42 FORMAT TabSeparated',
                         {'CLICKHOUSE_PASSWORD': 'test'})['result'], {'text': '42\n'})
        post.return_value.iter_content.return_value = [json.dumps({
            'meta': [{'name': 'n'}], 'data': [{'n': n} for n in range(1100)], 'rows': 1100,
        }).encode()]
        result = module.execute_query('alice', 'SELECT n', {'CLICKHOUSE_PASSWORD': 'test'})['result']
        self.assertEqual(len(result['data']), 1000)
        self.assertTrue(result['truncated'])

    @patch.object(module.requests, 'post')
    def test_console_propagates_sql_error_and_bounds_response(self, post):
        response = post.return_value
        response.status_code = 400
        response.iter_content.return_value = [b'Unknown table']
        with self.assertRaisesRegex(ValueError, 'Unknown table'):
            module.execute_query('alice', 'SELECT * FROM missing', {'CLICKHOUSE_PASSWORD': 'test'})
        response.status_code = 200
        response.iter_content.return_value = [b'x' * (1024 * 1024 + 1)]
        with self.assertRaisesRegex(ValueError, 'large'):
            module.execute_query('alice', 'SELECT huge', {'CLICKHOUSE_PASSWORD': 'test'})

    def test_database_name_is_safe_and_personal(self):
        self.assertEqual(module.database_name('alice'), 'student_alice')
        self.assertEqual(module.database_name('Student_01.test'), 'student_Student_01.test')
        for username in ('', 'ab', 'alice;DROP DATABASE default', '../bob', 'a`b', 'русский'):
            with self.assertRaises(ValueError):
                module.database_name(username)

    @patch.object(module.requests, 'post')
    def test_provision_is_idempotent_and_does_not_put_password_in_url(self, post):
        env = {'CLICKHOUSE_HOST': 'clickhouse', 'CLICKHOUSE_PORT': '8123',
               'CLICKHOUSE_USER': 'lab', 'CLICKHOUSE_PASSWORD': 'test-secret'}
        module.ensure_database('alice', env)
        args, kwargs = post.call_args
        self.assertEqual(args[0], 'http://clickhouse:8123/')
        self.assertEqual(kwargs['auth'], ('lab', 'test-secret'))
        self.assertEqual(kwargs['data'], 'CREATE DATABASE IF NOT EXISTS `student_alice`')
        self.assertEqual(kwargs['timeout'], 10)
        post.return_value.raise_for_status.assert_called_once()

    @patch.object(module.requests, 'post')
    def test_missing_password_does_not_send_request(self, post):
        with self.assertRaises(ValueError):
            module.ensure_database('alice', {})
        post.assert_not_called()

    @patch.object(module.requests, 'post')
    def test_http_failure_is_not_ignored(self, post):
        post.return_value.raise_for_status.side_effect = module.requests.HTTPError('failed')
        with self.assertRaises(module.requests.HTTPError):
            module.ensure_database('alice', {'CLICKHOUSE_PASSWORD': 'test'})


class HubClickHouseTests(unittest.IsolatedAsyncioTestCase):
    async def test_native_hub_account_gets_database_before_spawn(self):
        tree = ast.parse((ROOT / 'jupyterhub/jupyterhub_config.py').read_text())
        function = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef)
                        and n.name == 'provision_clickhouse_database')
        client = Mock(fetch=AsyncMock())
        scope = {'os': os, 're': re, 'AsyncHTTPClient': lambda: client}
        exec(compile(ast.Module(body=[function], type_ignores=[]), '<hook>', 'exec'), scope)
        with patch.dict(os.environ, {'CLICKHOUSE_PASSWORD': 'test', 'CLICKHOUSE_USER': 'lab'}):
            await scope['provision_clickhouse_database'](SimpleNamespace(user=SimpleNamespace(name='admin')))
        self.assertEqual(client.fetch.call_args.kwargs['body'],
                         'CREATE DATABASE IF NOT EXISTS `student_admin`')
        self.assertIn('c.Spawner.pre_spawn_hook = provision_clickhouse_database',
                      (ROOT / 'jupyterhub/jupyterhub_config.py').read_text())


if __name__ == '__main__':
    unittest.main()
