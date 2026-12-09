"""Create a fresh installation's .env; never rotate an existing installation."""
import argparse
import base64
import json
import os
from pathlib import Path
import secrets
import tempfile

SECRET_NAMES = (
    'AIRFLOW_DB_PASSWORD', 'AIRFLOW_ADMIN_PASSWORD', 'AIRFLOW_WEBSERVER_SECRET_KEY',
    'KAFKA_UI_PASSWORD', 'PORTAL_DB_PASSWORD', 'PORTAL_ADMIN_TOKEN',
    'JUPYTERHUB_PROVISIONING_TOKEN',
)
DEFAULTS = {
    'AIRFLOW_ADMIN_USERNAME': 'admin',
    'AIRFLOW_ADMIN_EMAIL': 'admin@dataengineerlab.online',
    'AIRFLOW_DEFAULT_TIMEZONE': 'UTC',
    'AIRFLOW_BASE_URL': 'https://airflow.dataengineerlab.online',
    'KAFKA_UI_USERNAME': 'student-readonly',
    'PORTAL_BASE_URL': 'https://dataengineerlab.online',
    'JUPYTERHUB_URL': 'https://jupyter.dataengineerlab.online',
    'KAFKA_UI_URL': 'https://kafka-admin.dataengineerlab.online',
    'AIRFLOW_API_URL': 'https://airflow.dataengineerlab.online/api/v1',
    'AIRFLOW_PROVISIONING_ENABLED': 'false',
    'JUPYTERHUB_PROVISIONING_ENABLED': 'false',
    'KAFKA_BOOTSTRAP_SERVERS': 'kafka:9092',
    'KAFKA_EVENTS_TOPIC': 'student-events',
    'OIDC_ENABLED': 'false',
}


def read_env(path):
    values = {}
    for line in Path(path).read_text().splitlines():
        if line.strip() and not line.lstrip().startswith('#') and '=' in line:
            name, value = line.split('=', 1)
            values[name.strip()] = value.strip().strip('\"\'')
    return values


def validate(values):
    required = (*SECRET_NAMES, 'AIRFLOW_FERNET_KEY', 'PORTAL_AIRFLOW_ADMIN_USERNAME',
                'PORTAL_AIRFLOW_ADMIN_PASSWORD', *DEFAULTS)
    missing = [name for name in required if not values.get(name) or values[name].startswith('CHANGE_ME')]
    if missing:
        raise ValueError('Existing .env must be completed manually; missing/placeholder keys: ' + ', '.join(missing))
    try:
        valid_fernet = len(base64.urlsafe_b64decode(values['AIRFLOW_FERNET_KEY'])) == 32
    except (ValueError, TypeError):
        valid_fernet = False
    if not valid_fernet:
        raise ValueError('AIRFLOW_FERNET_KEY is invalid; refusing to replace an existing key')
    for name in ('PORTAL_BASE_URL', 'JUPYTERHUB_URL', 'KAFKA_UI_URL', 'AIRFLOW_BASE_URL', 'AIRFLOW_API_URL'):
        if not values[name].startswith('https://'):
            raise ValueError(name + ' must be an HTTPS URL')


def prepare(path):
    path = Path(path)
    created = False
    if not path.exists():
        values = {**DEFAULTS, **{name: secrets.token_urlsafe(48) for name in SECRET_NAMES}}
        values['AIRFLOW_FERNET_KEY'] = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
        values['PORTAL_AIRFLOW_ADMIN_USERNAME'] = values['AIRFLOW_ADMIN_USERNAME']
        values['PORTAL_AIRFLOW_ADMIN_PASSWORD'] = values['AIRFLOW_ADMIN_PASSWORD']
        fd, temporary = tempfile.mkstemp(dir=path.parent, prefix='.initial-env-')
        try:
            with os.fdopen(fd, 'w') as stream:
                stream.write('# Generated on first installation. Keep this file private and backed up.\n')
                stream.write(''.join(f'{key}={value}\n' for key, value in values.items()))
                stream.flush()
                os.fsync(stream.fileno())
            try:
                # Atomic creation without overwriting a concurrent installation's secrets.
                os.link(temporary, path)
                created = True
            except FileExistsError:
                pass
        finally:
            os.unlink(temporary)
    values = read_env(path)
    validate(values)
    os.chmod(path, 0o600)
    return {'created': created, 'oidc_enabled': values.get('OIDC_ENABLED', 'false').lower() == 'true'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('env_file')
    args = parser.parse_args()
    try:
        print(json.dumps(prepare(args.env_file)))
    except ValueError as exc:
        parser.exit(1, str(exc) + '\n')
