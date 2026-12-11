import importlib.util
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
    def test_database_name_is_safe_and_personal(self):
        self.assertEqual(module.database_name('alice'), 'student_alice')
        for username in ('', 'alice;DROP DATABASE default', '../bob', 'a`b'):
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
