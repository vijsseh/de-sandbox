"""One-time, resumable initial accounts. Existing accounts/passwords are never reset."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
from urllib.error import HTTPError
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen


class AuthenticationError(RuntimeError):
    pass


class KeycloakAPI:
    def __init__(self, base_url):
        self.base_url = base_url.rstrip('/')
        self.token = None

    def call(self, method, path, body=None, form=False):
        headers = {}
        data = None
        if self.token:
            headers['Authorization'] = 'Bearer ' + self.token
        if body is not None:
            headers['Content-Type'] = 'application/x-www-form-urlencoded' if form else 'application/json'
            data = (urlencode(body) if form else json.dumps(body)).encode()
        try:
            with urlopen(Request(self.base_url + path, data=data, method=method, headers=headers), timeout=30) as response:
                content = response.read()
                return (json.loads(content) if content else None), response.headers
        except HTTPError as exc:
            if exc.code in (401, 403):
                raise AuthenticationError('Keycloak administrator authentication failed') from None
            raise

    def authenticate(self, username, password):
        self.token = None
        try:
            result, _ = self.call('POST', '/realms/master/protocol/openid-connect/token', {
                'grant_type': 'password', 'client_id': 'admin-cli', 'username': username, 'password': password,
            }, form=True)
        except HTTPError as exc:
            if exc.code == 400:
                try:
                    invalid_credentials = json.loads(exc.read()).get('error') == 'invalid_grant'
                except (ValueError, AttributeError):
                    invalid_credentials = False
                if invalid_credentials:
                    raise AuthenticationError('Keycloak administrator authentication failed') from None
            raise
        self.token = result['access_token']

    def check_admin(self):
        self.call('GET', '/admin/realms/lab')

    def ensure_marker_attribute(self, realm):
        profile, _ = self.call('GET', f'/admin/realms/{realm}/users/profile')
        attributes = profile.setdefault('attributes', [])
        marker = next((attribute for attribute in attributes if attribute['name'] == 'de-sandbox-bootstrap'), None)
        if marker is not None:
            if marker.get('permissions') != {'view': ['admin'], 'edit': ['admin']}:
                raise ValueError('Provisioning marker must be an administrator-only attribute')
            return
        attributes.append({'name': 'de-sandbox-bootstrap',
                           'permissions': {'view': ['admin'], 'edit': ['admin']},
                           'multivalued': False})
        self.call('PUT', f'/admin/realms/{realm}/users/profile', profile)

    def find_user(self, realm, username):
        users, _ = self.call('GET', f'/admin/realms/{realm}/users?' + urlencode({'username': username, 'exact': 'true'}))
        if len(users) > 1:
            raise ValueError('Ambiguous Keycloak username; manual review required')
        return users[0] if users else None

    def create_user(self, realm, payload):
        self.call('POST', f'/admin/realms/{realm}/users', payload)
        return self.find_user(realm, payload['username'])

    def grant_master_admin(self, user_id):
        role, _ = self.call('GET', '/admin/realms/master/roles/admin')
        self.call('POST', '/admin/realms/master/users/' + quote(user_id, safe='') + '/role-mappings/realm', [role])

    def delete_user(self, realm, user_id):
        self.call('DELETE', f'/admin/realms/{realm}/users/' + quote(user_id, safe=''))


def save_state(path, state):
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix='.bootstrap-')
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(state, stream, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def bootstrap(env_file, state_file, admin_name='lab-owner', student_name='labstudent', api=None):
    if not re.fullmatch(r'[a-z][a-z0-9-]{2,31}', admin_name):
        raise ValueError('Invalid initial administrator username')
    if (not re.fullmatch(r'[a-z][a-z0-9]{2,31}', student_name) or
            student_name in {'admin', 'administrator', 'root', 'airflow', 'jupyterhub', 'portal', 'keycloak'}):
        raise ValueError('Invalid or reserved initial student username')
    env = {}
    for line in Path(env_file).read_text().splitlines():
        if line.strip() and not line.lstrip().startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            env[key.strip()] = value.strip().strip('\"\'')
    issuer = env['OIDC_ISSUER_URL'].rstrip('/')
    if not issuer.startswith('https://') or not issuer.endswith('/realms/lab'):
        raise ValueError('Expected an HTTPS issuer for realm lab')
    if admin_name == env['KEYCLOAK_ADMIN_USERNAME']:
        raise ValueError('Permanent administrator must differ from the temporary bootstrap administrator')
    path = Path(state_file)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    if path.exists():
        state = json.loads(path.read_text())
        if (state['issuer'] != issuer or state['admin']['username'] != admin_name or
                state['student']['username'] != student_name):
            raise ValueError('Bootstrap parameters changed; refusing to overwrite the recorded identities')
        os.chmod(path, 0o600)
        if state['complete']:
            return False
    else:
        state = {'issuer': issuer, 'marker': secrets.token_urlsafe(24), 'complete': False,
                 'admin': {'username': admin_name, 'password': secrets.token_urlsafe(32)},
                 'student': {'username': student_name, 'password': secrets.token_urlsafe(32)}}
        save_state(path, state)
    api = api or KeycloakAPI(issuer.removesuffix('/realms/lab'))
    try:
        api.authenticate(admin_name, state['admin']['password'])
        api.check_admin()
    except AuthenticationError:
        api.authenticate(env['KEYCLOAK_ADMIN_USERNAME'], env['KEYCLOAK_ADMIN_PASSWORD'])
        api.check_admin()

    def ensure_user(realm, account, temporary):
        user = api.find_user(realm, account['username'])
        if user is not None:
            if user.get('attributes', {}).get('de-sandbox-bootstrap') != [state['marker']]:
                raise ValueError('An unrelated account already uses the requested username; choose another name')
            return user
        payload = {'username': account['username'], 'enabled': True,
                   'attributes': {'de-sandbox-bootstrap': [state['marker']]},
                   'credentials': [{'type': 'password', 'value': account['password'], 'temporary': temporary}]}
        if realm == 'lab':
            payload.update(firstName='Lab', lastName='Student', email=account['username'] + '@dataengineerlab.online',
                           emailVerified=False, groups=['/students'])
        user = api.create_user(realm, payload)
        if not user or user.get('attributes', {}).get('de-sandbox-bootstrap') != [state['marker']]:
            raise ValueError('Keycloak did not preserve the provisioning marker; manual review required')
        return user

    api.ensure_marker_attribute('master')
    api.ensure_marker_attribute('lab')
    owner = ensure_user('master', state['admin'], False)
    api.grant_master_admin(owner['id'])
    # Prove the permanent account works before deleting the temporary administrator.
    api.authenticate(admin_name, state['admin']['password'])
    api.check_admin()
    ensure_user('lab', state['student'], True)
    temporary_admin = api.find_user('master', env['KEYCLOAK_ADMIN_USERNAME'])
    if temporary_admin:
        api.delete_user('master', temporary_admin['id'])
    state['complete'] = True
    save_state(path, state)
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--env-file', required=True)
    parser.add_argument('--state-file', required=True)
    parser.add_argument('--admin-name', default='lab-owner')
    parser.add_argument('--student-name', default='labstudent')
    args = parser.parse_args()
    try:
        changed = bootstrap(args.env_file, args.state_file, args.admin_name, args.student_name)
        print(json.dumps({'changed': changed}))
    except (ValueError, AuthenticationError) as exc:
        parser.exit(1, str(exc) + '\n')
