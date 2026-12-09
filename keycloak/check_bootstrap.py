"""Exercise first-install accounts against an isolated LOCAL Keycloak only.

Run after test_login.py: this test removes the isolated bootstrap administrator.
No production endpoints are called; HTTPS requests are routed to localhost.
"""
import json
from pathlib import Path
import secrets
import sys
import tempfile
from unittest.mock import patch
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import bootstrap_accounts as accounts


def local_open(request, timeout=30):
    url = urlparse(request.full_url)
    if url.hostname != 'auth.dataengineerlab.online':
        raise ValueError('Unexpected test issuer')
    headers = dict(request.header_items())
    headers.update({'Host': 'auth.dataengineerlab.online', 'X-Forwarded-Proto': 'https'})
    local = Request('http://127.0.0.1:8180' + url.path + ('?' + url.query if url.query else ''),
                    data=request.data, method=request.method, headers=headers)
    return urlopen(local, timeout=timeout)


def run(env_file):
    with tempfile.TemporaryDirectory() as directory, patch.object(accounts, 'urlopen', side_effect=local_open):
        state_file = Path(directory) / 'private' / 'accounts.json'
        assert accounts.bootstrap(env_file, state_file)
        state = json.loads(state_file.read_text())
        api = accounts.KeycloakAPI('https://auth.dataengineerlab.online')
        api.authenticate(state['admin']['username'], state['admin']['password'])
        api.check_admin()
        assert api.find_user('master', 'bootstrap-admin') is None
        student = api.find_user('lab', state['student']['username'])
        assert 'UPDATE_PASSWORD' in student['requiredActions']
        groups, _ = api.call('GET', '/admin/realms/lab/users/' + student['id'] + '/groups')
        assert [group['path'] for group in groups] == ['/students']
        owner = api.find_user('master', state['admin']['username'])
        changed_password = secrets.token_urlsafe(32)
        api.call('PUT', '/admin/realms/master/users/' + owner['id'] + '/reset-password',
                 {'type': 'password', 'value': changed_password, 'temporary': False})
        original = state_file.read_bytes()
        assert not accounts.bootstrap(env_file, state_file)
        assert state_file.read_bytes() == original
        api.authenticate(state['admin']['username'], changed_password)
        api.check_admin()
        print('Fresh Keycloak: owner, student group, temporary password, bootstrap removal and repeat run passed')


if __name__ == '__main__':
    run(sys.argv[1])
