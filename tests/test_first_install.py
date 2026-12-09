import base64
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ENV = load('prepare_env', 'ansible/files/prepare_env.py')
BOOT = load('bootstrap_accounts', 'keycloak/bootstrap_accounts.py')


class EnvironmentTests(unittest.TestCase):
    def test_empty_host_gets_complete_private_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / '.env'
            result = ENV.prepare(path)
            self.assertTrue(result['created'])
            values = ENV.read_env(path)
            self.assertEqual(len(base64.urlsafe_b64decode(values['AIRFLOW_FERNET_KEY'])), 32)
            for name in ENV.SECRET_NAMES:
                self.assertGreaterEqual(len(values[name]), 32)
                self.assertNotIn('CHANGE_ME', values[name])
            self.assertEqual(values['PORTAL_AIRFLOW_ADMIN_PASSWORD'], values['AIRFLOW_ADMIN_PASSWORD'])
            self.assertEqual(values['PORTAL_BASE_URL'], 'https://dataengineerlab.online')
            self.assertEqual(values['KAFKA_EVENTS_TOPIC'], 'student-events')
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            original = path.read_bytes()
            self.assertFalse(ENV.prepare(path)['created'])
            self.assertEqual(path.read_bytes(), original)

    def test_existing_secrets_and_enabled_oidc_are_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / '.env'
            ENV.prepare(path)
            path.write_text(path.read_text().replace('OIDC_ENABLED=false', 'OIDC_ENABLED=true') + '# operator note\n')
            original = path.read_bytes()
            self.assertTrue(ENV.prepare(path)['oidc_enabled'])
            self.assertEqual(path.read_bytes(), original)

    def test_invalid_existing_environment_is_not_silently_rotated(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / '.env'
            path.write_text('AIRFLOW_DB_PASSWORD=already-in-use\n')
            with self.assertRaises(ValueError):
                ENV.prepare(path)
            self.assertEqual(path.read_text(), 'AIRFLOW_DB_PASSWORD=already-in-use\n')


class FakeKeycloak:
    def __init__(self):
        self.users = {('master', 'bootstrap-admin'): {'id': 'bootstrap', 'username': 'bootstrap-admin', 'password': 'bootstrap-secret', 'admin': True}}
        self.current = None
        self.created = []
        self.fail_student_once = False
        self.forbid_calls = False

    def authenticate(self, username, password):
        if self.forbid_calls:
            raise AssertionError('Completed bootstrap must not log in or change accounts')
        user = self.users.get(('master', username))
        if not user or user['password'] != password:
            raise BOOT.AuthenticationError('invalid credentials')
        self.current = user

    def check_admin(self):
        if not self.current['admin']:
            raise BOOT.AuthenticationError('not an administrator')

    def ensure_marker_attribute(self, realm):
        pass

    def find_user(self, realm, username):
        return self.users.get((realm, username))

    def create_user(self, realm, payload):
        key = (realm, payload['username'])
        assert key not in self.users
        user = {**payload, 'id': str(len(self.created) + 1), 'password': payload['credentials'][0]['value'], 'admin': False}
        self.users[key] = user
        self.created.append(key)
        if realm == 'lab' and self.fail_student_once:
            self.fail_student_once = False
            raise RuntimeError('Connection lost after successful creation')
        return user

    def grant_master_admin(self, user_id):
        for (realm, _), user in self.users.items():
            if realm == 'master' and user['id'] == user_id:
                user['admin'] = True

    def delete_user(self, realm, user_id):
        for key, user in list(self.users.items()):
            if key[0] == realm and user['id'] == user_id:
                del self.users[key]


class KeycloakAuthenticationTests(unittest.TestCase):
    def test_invalid_grant_can_fall_back_to_bootstrap_account(self):
        from io import BytesIO
        from unittest.mock import patch
        from urllib.error import HTTPError
        error = HTTPError('https://auth.example/token', 400, 'Bad Request', {}, BytesIO(b'{"error":"invalid_grant"}'))
        with patch.object(BOOT, 'urlopen', side_effect=error):
            with self.assertRaises(BOOT.AuthenticationError):
                BOOT.KeycloakAPI('https://auth.example').authenticate('new-owner', 'not-created-yet')


class AccountBootstrapTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.env = Path(self.directory.name) / '.env'
        self.env.write_text('KEYCLOAK_ADMIN_USERNAME=bootstrap-admin\nKEYCLOAK_ADMIN_PASSWORD=bootstrap-secret\nOIDC_ISSUER_URL=https://auth.dataengineerlab.online/realms/lab\n')
        self.state = Path(self.directory.name) / 'private' / 'accounts.json'
        self.api = FakeKeycloak()

    def run_bootstrap(self):
        return BOOT.bootstrap(self.env, self.state, api=self.api)

    def test_creates_accounts_then_never_resets_changed_passwords(self):
        self.assertTrue(self.run_bootstrap())
        self.assertNotIn(('master', 'bootstrap-admin'), self.api.users)
        student = self.api.users[('lab', 'labstudent')]
        self.assertEqual(student['groups'], ['/students'])
        self.assertTrue(student['credentials'][0]['temporary'])
        self.assertTrue(self.api.users[('master', 'lab-owner')]['admin'])
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.state.parent.stat().st_mode & 0o777, 0o700)
        original = self.state.read_bytes()
        self.api.users[('master', 'lab-owner')]['password'] = 'changed-by-owner'
        self.api.forbid_calls = True
        self.assertFalse(self.run_bootstrap())
        self.assertEqual(self.state.read_bytes(), original)

    def test_resumes_after_partial_failure_without_duplicate_users(self):
        self.api.fail_student_once = True
        with self.assertRaises(RuntimeError):
            self.run_bootstrap()
        old_state = json.loads(self.state.read_text())
        self.assertTrue(self.run_bootstrap())
        self.assertEqual(len(self.api.created), 2)
        new_state = json.loads(self.state.read_text())
        self.assertEqual(old_state['admin']['password'], new_state['admin']['password'])
        self.assertEqual(old_state['student']['password'], new_state['student']['password'])
        self.assertTrue(new_state['complete'])

    def test_refuses_to_adopt_or_overwrite_an_unrelated_account(self):
        self.api.users[('master', 'lab-owner')] = {'id': 'existing', 'username': 'lab-owner', 'password': 'keep-me', 'admin': True}
        with self.assertRaises(ValueError):
            self.run_bootstrap()
        self.assertEqual(self.api.users[('master', 'lab-owner')]['password'], 'keep-me')
        self.assertEqual(self.api.created, [])

    def test_rejects_reserved_student_name(self):
        with self.assertRaises(ValueError):
            BOOT.bootstrap(self.env, self.state, student_name='admin', api=self.api)
        self.assertFalse(self.state.exists())


if __name__ == '__main__':
    unittest.main()
