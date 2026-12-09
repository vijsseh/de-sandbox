"""Run the actual environment tasks twice on localhost, with an isolated .env.

Does not install packages, contact a server, or change the repository's .env.
Requires ansible-playbook and PyYAML (provided by ansible-core).
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import yaml

ROOT = Path(__file__).resolve().parents[1]


def replace_paths(value, env_file):
    if isinstance(value, str):
        return value.replace('/opt/de-sandbox/.env', str(env_file)).replace('/opt/de-sandbox', str(ROOT))
    if isinstance(value, list):
        return [replace_paths(item, env_file) for item in value]
    if isinstance(value, dict):
        return {key: replace_paths(item, env_file) for key, item in value.items()}
    return value


def run():
    with tempfile.TemporaryDirectory() as directory:
        env_file = Path(directory) / '.env'
        source = yaml.safe_load((ROOT / 'ansible/environment.yml').read_text())[0]
        # Git checkout and Compose are tested separately. Execute the real generation tasks and expressions.
        tasks = [task for task in source['tasks'] if 'ansible.builtin.git' not in task and
                 task.get('name') != 'Validate generated Compose configuration']
        tasks = replace_paths(tasks, env_file)
        account_task = next(task for task in yaml.safe_load((ROOT / 'ansible/identity.yml').read_text())[0]['tasks']
                            if task['name'].startswith('Create or resume initial accounts'))
        condition = account_task['when']
        for previous_oidc, state_exists, expected in [(False, False, True), (False, True, True), (True, False, False), (True, True, True)]:
            tasks.append({'name': 'Set installation scenario', 'ansible.builtin.set_fact': {
                'sandbox_environment': {'oidc_enabled': previous_oidc},
                'keycloak_bootstrap_state': {'stat': {'exists': state_exists}},
            }})
            tasks.append({'name': 'Check account bootstrap policy', 'ansible.builtin.assert': {
                'that': [f'({condition}) == {str(expected).lower()}']}})
        tasks.append({'name': 'Explicit opt-out must skip bootstrap', 'ansible.builtin.assert': {
            'that': [f'not ({condition})']}, 'vars': {'keycloak_create_initial_accounts': False,
                'sandbox_environment': {'oidc_enabled': False}, 'keycloak_bootstrap_state': {'stat': {'exists': True}}}})
        playbook = [{'hosts': 'localhost', 'gather_facts': False, 'vars': {
            'letsencrypt_email': 'operator@example.test', 'ansible_python_interpreter': sys.executable}, 'tasks': tasks}]
        path = Path(directory) / 'environment.yml'
        path.write_text(yaml.safe_dump(playbook))
        command = ['ansible-playbook', '-i', 'localhost,', '-c', 'local', str(path)]
        subprocess.run(command, cwd=ROOT, check=True)
        original = env_file.read_bytes()
        subprocess.run(command, cwd=ROOT, check=True)
        assert env_file.read_bytes() == original
        assert env_file.stat().st_mode & 0o777 == 0o600
        print('Actual Ansible tasks: first run, unchanged second run and existing-account policy passed')


if __name__ == '__main__':
    run()
