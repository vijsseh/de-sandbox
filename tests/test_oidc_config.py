import json
from pathlib import Path
import unittest
from unittest.mock import patch
from test_jupyter_embedding import load_config

ROOT = Path(__file__).resolve().parents[1]


class OidcConfigTests(unittest.TestCase):
    def test_realm_is_closed_and_has_exact_callbacks(self):
        realm = json.loads((ROOT / 'keycloak/lab-realm.json').read_text())
        self.assertFalse(realm['registrationAllowed'])
        self.assertFalse(realm['editUsernameAllowed'])
        self.assertTrue(realm['bruteForceProtected'])
        self.assertEqual(realm['sslRequired'], 'all')
        scopes = {scope['name'] for scope in realm['clientScopes']}
        clients = {c['clientId']: c for c in realm['clients']}
        for client in clients.values():
            self.assertTrue(set(client['defaultClientScopes']) <= scopes)
        expected = {
            'portal': 'https://dataengineerlab.online/api/auth/callback',
            'jupyterhub': 'https://jupyter.dataengineerlab.online/hub/oauth_callback',
            'airflow': 'https://airflow.dataengineerlab.online/oauth-authorized/keycloak',
            'kafka-ui': 'https://kafka-admin.dataengineerlab.online/login/oauth2/code/keycloak',
        }
        self.assertEqual(set(clients), set(expected))
        for name, callback in expected.items():
            client = clients[name]
            self.assertEqual(client['redirectUris'], [callback])
            self.assertFalse(client['publicClient'])
            self.assertFalse(client['directAccessGrantsEnabled'])
            self.assertFalse(client['implicitFlowEnabled'])
            self.assertFalse(client['serviceAccountsEnabled'])
            self.assertTrue(client['secret'].startswith('${'))

    def test_kafka_ui_embedding_is_limited_to_portal(self):
        template = (ROOT / 'ansible/templates/nginx-jupyterhub.conf.j2').read_text()
        kafka_location = template.split('proxy_pass http://127.0.0.1:8089;', 1)[1]
        self.assertIn('proxy_hide_header X-Frame-Options;', kafka_location)
        self.assertIn("frame-ancestors 'self' https://dataengineerlab.online", kafka_location)
        self.assertEqual(template.count('proxy_hide_header X-Frame-Options;'), 1)

    def test_hub_uses_group_gate_and_no_username_admin(self):
        with patch.dict('os.environ', {'OIDC_ENABLED': 'true', 'OIDC_CLIENT_SECRET': 'test', 'OIDC_ISSUER_URL': 'https://auth.dataengineerlab.online/realms/lab'}):
            config = load_config()
        self.assertEqual(config.JupyterHub.authenticator_class, 'generic-oauth')
        self.assertFalse(config.Authenticator.allow_all)
        self.assertEqual(config.Authenticator.admin_users, set())
        self.assertEqual(config.GenericOAuthenticator.allowed_groups, {'/students'})
        self.assertTrue(config.GenericOAuthenticator.enable_pkce)
        self.assertFalse(config.NativeAuthenticator.enable_signup)
        self.assertEqual(config.JupyterHub.extra_handlers, [])

    def test_hub_does_not_silently_fall_back_without_secret(self):
        with patch.dict('os.environ', {'OIDC_ENABLED': 'true', 'OIDC_CLIENT_SECRET': ''}):
            with self.assertRaises(RuntimeError):
                load_config()


if __name__ == '__main__':
    unittest.main()
