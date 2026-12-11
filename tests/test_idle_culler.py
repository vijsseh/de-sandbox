import ast
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]


def configured_value(name):
    tree = ast.parse((ROOT / 'jupyterhub/jupyterhub_config.py').read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(ast.unparse(t) == name for t in node.targets):
            return eval(compile(ast.Expression(node.value), '<hub-config>', 'eval'), {'sys': sys})
    raise AssertionError(f'Missing configuration: {name}')


class IdleCullerTests(unittest.TestCase):
    def test_managed_service_limits_idle_and_total_lifetime(self):
        service = next(s for s in configured_value('c.JupyterHub.services') if s['name'] == 'idle-culler')
        command = service['command']
        self.assertEqual(command[:3], [sys.executable, '-m', 'jupyterhub_idle_culler'])
        for option in ('--timeout=3600', '--max-age=10800', '--cull-every=60',
                       '--cull-admin-users=True', '--cull-users=False'):
            self.assertIn(option, command)
        self.assertFalse(service.get('admin', False))

    def test_service_has_only_server_culling_permissions(self):
        role = next(r for r in configured_value('c.JupyterHub.load_roles') if 'idle-culler' in r.get('services', []))
        self.assertEqual(set(role['scopes']), {'list:users', 'read:users:activity', 'read:servers', 'delete:servers'})

    def test_containers_removed_but_user_volume_persistent(self):
        self.assertIs(configured_value('c.DockerSpawner.remove'), True)
        source = (ROOT / 'jupyterhub/jupyterhub_config.py').read_text()
        self.assertIn('"de-sandbox-user-{username}": "/home/jovyan/work"', source)

    def test_culler_installed_in_hub_image(self):
        self.assertIn('jupyterhub-idle-culler==1.4.0', (ROOT / 'images/hub/Dockerfile').read_text())


if __name__ == '__main__':
    unittest.main()
