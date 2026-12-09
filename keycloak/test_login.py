"""Local integration smoke test against an isolated Keycloak test deployment.

Creates and deletes one temporary identity. Never point at the production realm.
Usage: python keycloak/test_login.py /tmp/de-keycloak-check.env
"""
import base64
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import secrets
import sys
from urllib.parse import urlparse, parse_qs
import requests

BASE = 'http://127.0.0.1:8180'
ISSUER = 'https://auth.dataengineerlab.online/realms/lab'
HEADERS = {'X-Forwarded-Proto': 'https', 'Host': 'auth.dataengineerlab.online'}


class Form(HTMLParser):
    action = None
    inputs = None
    def __init__(self):
        super().__init__()
        self.inputs = {}
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'form' and attrs.get('id') == 'kc-form-login':
            self.action = attrs['action']
        if tag == 'input' and attrs.get('type') == 'hidden' and attrs.get('name'):
            self.inputs[attrs['name']] = attrs.get('value', '')


def run(env_file):
    env = dict(line.split('=', 1) for line in Path(env_file).read_text().splitlines() if '=' in line)
    admin = requests.Session()
    admin.headers.update(HEADERS)
    response = admin.post(BASE + '/realms/master/protocol/openid-connect/token', data={
        'grant_type': 'password', 'client_id': 'admin-cli', 'username': 'bootstrap-admin',
        'password': env['KEYCLOAK_ADMIN_PASSWORD'],
    }, timeout=20)
    response.raise_for_status()
    admin.headers['Authorization'] = 'Bearer ' + response.json()['access_token']
    username = 'smoke' + secrets.token_hex(4)
    password = secrets.token_urlsafe(24)
    user_path = None
    try:
        response = admin.post(BASE + '/admin/realms/lab/users', json={
            'username': username, 'enabled': True, 'email': username + '@example.test',
            'firstName': 'Smoke', 'lastName': 'Test', 'emailVerified': True,
            'credentials': [{'type': 'password', 'value': password, 'temporary': False}],
            'groups': ['/students'],
        }, timeout=20)
        response.raise_for_status()
        user_path = urlparse(response.headers['Location']).path
        expected_subject = user_path.rsplit('/', 1)[-1]
        for client, callback in [
            ('portal', 'https://dataengineerlab.online/api/auth/callback'),
            ('jupyterhub', 'https://jupyter.dataengineerlab.online/hub/oauth_callback'),
            ('airflow', 'https://airflow.dataengineerlab.online/oauth-authorized/keycloak'),
            ('kafka-ui', 'https://kafka-admin.dataengineerlab.online/login/oauth2/code/keycloak'),
        ]:
            session = requests.Session()
            session.headers.update(HEADERS)
            verifier = secrets.token_urlsafe(48)
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
            state = secrets.token_urlsafe(24)
            nonce = secrets.token_urlsafe(24)
            response = session.get(BASE + '/realms/lab/protocol/openid-connect/auth', params={
                'client_id': client, 'response_type': 'code', 'scope': 'openid profile email',
                'redirect_uri': callback, 'state': state, 'nonce': nonce,
                'code_challenge': challenge, 'code_challenge_method': 'S256',
            }, timeout=20, allow_redirects=False)
            assert response.status_code == 200, (client, response.status_code)
            form = Form()
            form.feed(response.text)
            assert form.action, (client, 'login form missing')
            # This harness connects directly to the LOCAL HTTP listener behind a simulated TLS proxy.
            # Production cookies remain secure. Never apply this to an actual browser/client.
            for cookie in session.cookies:
                cookie.secure = False
            action = urlparse(form.action)
            response = session.post(BASE + action.path + '?' + action.query,
                                    data={**form.inputs, 'username': username, 'password': password},
                                    timeout=20, allow_redirects=False)
            assert response.status_code == 302, (client, response.status_code, 'login did not redirect')
            redirect = response.headers['Location']
            assert redirect.startswith(callback + '?'), (client, 'unexpected callback')
            query = parse_qs(urlparse(redirect).query)
            assert query['state'] == [state]
            key = {'portal': 'PORTAL', 'jupyterhub': 'JUPYTERHUB', 'airflow': 'AIRFLOW', 'kafka-ui': 'KAFKA_UI'}[client] + '_OIDC_CLIENT_SECRET'
            token = session.post(BASE + '/realms/lab/protocol/openid-connect/token', data={
                'grant_type': 'authorization_code', 'client_id': client, 'client_secret': env[key],
                'code': query['code'][0], 'redirect_uri': callback, 'code_verifier': verifier,
            }, timeout=20)
            token.raise_for_status()
            tokens = token.json()
            # Inspect claims here; application tests separately verify actual JWT signatures and claims.
            encoded = tokens['id_token'].split('.')[1]
            claims = json.loads(base64.urlsafe_b64decode(encoded + '=' * (-len(encoded) % 4)))
            assert claims['iss'] == ISSUER
            assert claims['sub'] == expected_subject
            assert claims['preferred_username'] == username
            assert '/students' in claims['groups']
            assert claims['nonce'] == nonce
            info = session.get(BASE + '/realms/lab/protocol/openid-connect/userinfo',
                               headers={'Authorization': 'Bearer ' + tokens['access_token']}, timeout=20)
            info.raise_for_status()
            assert info.json()['preferred_username'] == username
            assert '/students' in info.json()['groups']
            print(client + ': authorization code, PKCE, identity and group claims OK')
    finally:
        if user_path:
            admin.delete(BASE + user_path, timeout=20).raise_for_status()


if __name__ == '__main__':
    run(sys.argv[1])
