import importlib.util
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location('configure_env', Path(__file__).resolve().parents[1] / 'keycloak/configure_env.py')
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class KeycloakEnvTests(unittest.TestCase):
    def test_prepare_preserves_existing_settings_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / '.env'
            original = '# existing configuration\nPORTAL_ADMIN_TOKEN=existing-token\n'
            path.write_text(original)
            MODULE.configure(path)
            first = path.read_text()
            self.assertIn('PORTAL_ADMIN_TOKEN=existing-token', first)
            self.assertIn('OIDC_ENABLED=false', first)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.with_name('.env.pre-oidc').read_text(), original)
            MODULE.configure(path)
            self.assertEqual(path.read_text(), first)
            MODULE.configure(path, activate=True)
            activated = dict(line.split('=', 1) for line in path.read_text().splitlines() if '=' in line)
            prepared = dict(line.split('=', 1) for line in first.splitlines() if '=' in line)
            self.assertEqual(activated['PORTAL_OIDC_CLIENT_SECRET'], prepared['PORTAL_OIDC_CLIENT_SECRET'])
            self.assertEqual(activated['OIDC_ENABLED'], 'true')
            self.assertEqual(activated['KAFKA_UI_AUTH_TYPE'], 'OAUTH2')
            self.assertEqual(path.with_name('.env.pre-oidc').read_text(), original)
