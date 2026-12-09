"""Generate missing secrets without printing them; activation is explicit."""
import argparse
import json
import os
from pathlib import Path
import secrets
import tempfile


def configure(path, activate=False):
    path = Path(path)
    original = path.read_text()
    values = {}
    for line in original.splitlines():
        if line.strip() and not line.lstrip().startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            values[key] = value
    secret_names = ['KEYCLOAK_DB_PASSWORD', 'KEYCLOAK_ADMIN_PASSWORD', 'PORTAL_OIDC_CLIENT_SECRET',
                    'PORTAL_OIDC_SESSION_SECRET', 'JUPYTERHUB_OIDC_CLIENT_SECRET',
                    'AIRFLOW_OIDC_CLIENT_SECRET', 'KAFKA_UI_OIDC_CLIENT_SECRET']
    updates = {name: values.get(name) or secrets.token_urlsafe(48) for name in secret_names}
    updates.update({'OIDC_ISSUER_URL': 'https://auth.dataengineerlab.online/realms/lab',
                    'KEYCLOAK_ADMIN_USERNAME': values.get('KEYCLOAK_ADMIN_USERNAME') or 'bootstrap-admin',
                    'COMPOSE_PROFILES': ','.join(dict.fromkeys(filter(None, [*values.get('COMPOSE_PROFILES', '').split(','), 'identity'])))})
    if activate:
        updates.update(OIDC_ENABLED='true', KAFKA_UI_AUTH_TYPE='OAUTH2',
                       KAFKA_UI_OIDC_CONFIG='file:/etc/kafbat/oidc.yml',
                       AIRFLOW_PROVISIONING_ENABLED='true', JUPYTERHUB_PROVISIONING_ENABLED='false')
    else:
        updates['OIDC_ENABLED'] = values.get('OIDC_ENABLED') or 'false'
    lines = [line for line in original.splitlines() if line.split('=', 1)[0] not in updates]
    content = '\n'.join(lines + [f'{key}={value}' for key, value in updates.items()]) + '\n'
    # Keep a protected copy for rollback; never overwrite the initial snapshot.
    backup = path.with_name(path.name + '.pre-oidc')
    if not backup.exists():
        fd = os.open(backup, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, 'w') as stream:
            stream.write(original)
    if content == original:
        private = path.stat().st_mode & 0o777 == 0o600
        os.chmod(path, 0o600)
        return not private
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix='.oidc-env-')
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(content)
        stat = path.stat()
        os.chown(temporary, stat.st_uid, stat.st_gid)
        os.replace(temporary, path)
        return True
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('env_file')
    parser.add_argument('--activate', action='store_true')
    args = parser.parse_args()
    print(json.dumps({"changed": configure(args.env_file, args.activate)}))
