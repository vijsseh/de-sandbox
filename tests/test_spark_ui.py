import ast
import unittest
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]


class SparkUiTests(unittest.TestCase):
    def test_ui_uses_fixed_port_without_silent_fallback(self):
        settings = dict(
            line.split(None, 1)
            for line in (ROOT / 'spark/config/spark-defaults.conf').read_text().splitlines()
            if line.strip() and not line.lstrip().startswith('#')
        )
        self.assertEqual(settings['spark.ui.port'], '4040')
        self.assertEqual(settings['spark.ui.reverseProxy'], 'false')
        self.assertEqual(settings['spark.port.maxRetries'], '0')

    def test_proxy_base_is_derived_from_each_spawned_server(self):
        tree = ast.parse((ROOT / 'jupyterhub/jupyterhub_config.py').read_text())
        environment = next(
            node.value for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            and any(ast.unparse(target) == 'c.DockerSpawner.environment' for target in node.targets)
        )
        expression = next(
            value for key, value in zip(environment.keys, environment.values)
            if isinstance(key, ast.Constant) and key.value == 'APPLICATION_WEB_PROXY_BASE'
        )
        proxy_base = eval(compile(ast.Expression(expression), '<proxy-base>', 'eval'))
        for prefix in ('/user/alice/', '/user/bob/', '/user/alice/named/'):
            spawner = SimpleNamespace(server=SimpleNamespace(base_url=prefix))
            self.assertEqual(proxy_base(spawner), prefix.rstrip('/') + '/proxy/4040')


if __name__ == '__main__':
    unittest.main()
