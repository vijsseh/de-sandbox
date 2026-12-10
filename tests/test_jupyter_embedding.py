"""Regression checks for the embedding policy delivered to Hub and notebooks."""

import json
from pathlib import Path
import runpy
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


class Config(SimpleNamespace):
    def __getattr__(self, name):
        value = Config()
        setattr(self, name, value)
        return value


def load_config():
    config = Config()
    # Loading configuration must not start a Hub or require its Docker image.
    handlers = ModuleType("jupyterhub.handlers")
    handlers.BaseHandler = object
    web = ModuleType("tornado.web")
    web.HTTPError = RuntimeError
    with patch.dict(sys.modules, {"jupyterhub.handlers": handlers, "tornado.web": web}):
        runpy.run_path(
            str(ROOT / "jupyterhub/jupyterhub_config.py"),
            init_globals={"get_config": lambda: config},
        )
    return config


class EmbeddingPolicyTests(unittest.TestCase):
    def setUp(self):
        self.config = load_config()

    def assert_portal_only(self, headers):
        policy = headers["Content-Security-Policy"]
        directives = {
            parts[0]: parts[1:]
            for entry in policy.split(";")
            if (parts := entry.split())
        }
        self.assertEqual(
            set(directives["frame-ancestors"]),
            {"'self'", "https://dataengineerlab.online"},
            "Permit the HTTPS portal and same-origin frames, never arbitrary sites",
        )
        self.assertNotIn(headers.get("X-Frame-Options", "").upper(), {"DENY", "SAMEORIGIN"})

    def test_hub_login_allows_portal_embedding(self):
        settings = vars(self.config.JupyterHub).get("tornado_settings", {})
        self.assert_portal_only(settings.get("headers", {}))

    def test_spawned_lab_allows_portal_embedding(self):
        args = vars(self.config.Spawner).get("args", [])
        settings_args = [arg for arg in args if arg.startswith("--ServerApp.tornado_settings=")]
        self.assertEqual(len(settings_args), 1, "Notebook servers need their own CSP")
        settings = json.loads(settings_args[0].split("=", 1)[1])
        self.assert_portal_only(settings["headers"])
        self.assertNotIn("disable_check_xsrf", settings)
        self.assertNotIn("allow_origin", settings)

    def test_student_containers_receive_read_only_lessons(self):
        volumes = self.config.DockerSpawner.volumes
        lessons_mount = next(
            value for key, value in volumes.items()
            if key.endswith("/jupyterhub/lessons")
        )
        self.assertEqual(lessons_mount["bind"], "/home/jovyan/work/lessons")
        self.assertEqual(lessons_mount["mode"], "ro")


if __name__ == "__main__":
    unittest.main()
