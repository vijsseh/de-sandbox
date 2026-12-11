import os
import re
import json
import secrets
import sys
from pathlib import Path

from jupyterhub.handlers import BaseHandler
from tornado.web import HTTPError
from tornado.httpclient import AsyncHTTPClient

c = get_config()


class ProvisionUserHandler(BaseHandler):
    """Internal endpoint used by the student portal to create Hub users."""

    def initialize(self):
        self._provisioning_authenticator = self.settings["app"].authenticator

    def check_xsrf_cookie(self):
        """Use the dedicated provisioning token instead of browser XSRF."""
        return None

    async def post(self):
        expected = os.environ.get("JUPYTERHUB_PROVISIONING_TOKEN", "")
        provided = self.request.headers.get("X-Provisioning-Token", "")
        if not expected or not secrets.compare_digest(provided, expected):
            raise HTTPError(401, "Provisioning authentication required")
        try:
            payload = json.loads(self.request.body.decode("utf-8"))
            username = payload["username"]
            password = payload["password"]
        except (ValueError, KeyError, UnicodeDecodeError) as exc:
            raise HTTPError(400, "username and password are required") from exc

        if not isinstance(username, str) or not isinstance(password, str):
            raise HTTPError(400, "username and password must be strings")
        if self._provisioning_authenticator.user_exists(username):
            self.set_status(409)
            self.finish({"username": username, "status": "exists"})
            return
        user = self._provisioning_authenticator.create_user(
            username,
            password,
            email=f"{username}@dataengineerlab.online",
            is_authorized=True,
        )
        if user is None:
            raise HTTPError(400, "JupyterHub rejected the user or password")
        self.finish({"username": username, "status": "created"})


c.JupyterHub.extra_handlers = [(r"/api/provision/users", ProvisionUserHandler)]

# -------------------------
# JupyterHub
# -------------------------

c.JupyterHub.bind_url = "http://0.0.0.0:8000"

# Hub login and single-user JupyterLab both default to denying iframe embedding.
# Trust only our HTTPS portal and same-origin frames; retain all auth/XSRF checks.
portal_frame_policy = "frame-ancestors 'self' https://dataengineerlab.online"
c.JupyterHub.tornado_settings = {
    "headers": {
        "Content-Security-Policy": portal_frame_policy + "; report-uri /hub/security/csp-report",
    },
}
c.Spawner.args = [
    "--ServerApp.tornado_settings=" + json.dumps({
        "headers": {"Content-Security-Policy": portal_frame_policy},
    }),
]

# Адрес, по которому студенческие контейнеры
# смогут обращаться к Hub внутри Docker-сети.
c.JupyterHub.hub_bind_url = "http://0.0.0.0:8081"
c.JupyterHub.hub_connect_url = "http://hub:8081"

# База пользователей JupyterHub.
c.JupyterHub.db_url = "sqlite:////srv/jupyterhub/jupyterhub.sqlite"

# Hub-managed service: stop idle servers after 1 hour, all servers after 3 hours.
# Includes admin notebooks; user accounts and persistent volumes are retained.
c.JupyterHub.services = [{
    "name": "idle-culler",
    "command": [
        sys.executable, "-m", "jupyterhub_idle_culler",
        "--timeout=3600",
        "--max-age=10800",
        "--cull-every=60",
        "--cull-admin-users=True",
        "--cull-users=False",
    ],
}]
c.JupyterHub.load_roles = [{
    "name": "idle-culler",
    "services": ["idle-culler"],
    "scopes": ["list:users", "read:users:activity", "read:servers", "delete:servers"],
}]

# -------------------------
# Авторизация (только локальный тест)
# -------------------------

# Авторизация через логин и пароль
c.JupyterHub.authenticator_class = "native"

# Администратор
c.Authenticator.admin_users = {"admin"}

# Новые пользователи должны пройти проверку NativeAuthenticator
c.Authenticator.allow_all = True
c.Authenticator.allow_existing_users = False
c.Authenticator.auto_login = False

# Регистрация доступна, но требуется подтверждение
c.NativeAuthenticator.username_pattern = r"^[a-z][a-z0-9]*$"
c.NativeAuthenticator.enable_signup = True
c.NativeAuthenticator.open_signup = False

# Пароли и защита от перебора
c.NativeAuthenticator.minimum_password_length = 12
c.NativeAuthenticator.allowed_failed_logins = 5
c.NativeAuthenticator.seconds_before_next_try = 600

# -------------------------
# DockerSpawner
# -------------------------

c.JupyterHub.spawner_class = "dockerspawner.DockerSpawner"

c.DockerSpawner.image = "de-student:test"

c.DockerSpawner.network_name = "de-sandbox-net"
c.DockerSpawner.use_internal_ip = True

c.DockerSpawner.name_template = "de-{username}"


async def provision_clickhouse_database(spawner):
    # Also covers existing/native Hub accounts that are not in the portal DB.
    username = spawner.user.name
    if not re.fullmatch(r"[a-z][a-z0-9]{0,31}", username):
        raise ValueError("Invalid ClickHouse student username")
    password = os.environ.get("CLICKHOUSE_PASSWORD", "")
    if not password:
        raise ValueError("CLICKHOUSE_PASSWORD is required")
    await AsyncHTTPClient().fetch(
        "http://clickhouse:8123/", method="POST",
        body=f"CREATE DATABASE IF NOT EXISTS `student_{username}`",
        auth_username=os.environ.get("CLICKHOUSE_USER", "lab"),
        auth_password=password, request_timeout=10,
    )


c.Spawner.pre_spawn_hook = provision_clickhouse_database

c.DockerSpawner.environment = {
    # Spark reads this before starting its UI; the normal Jupyter proxy strips the prefix.
    "APPLICATION_WEB_PROXY_BASE": lambda spawner: f"{spawner.server.base_url.rstrip('/')}/proxy/4040",
    "SPARK_LOCAL_HOSTNAME": lambda spawner: f"de-{spawner.user.name}",
    "CLICKHOUSE_HOST": "clickhouse",
    "CLICKHOUSE_PORT": "8123",
    "CLICKHOUSE_USER": os.environ.get("CLICKHOUSE_USER", "lab"),
    "CLICKHOUSE_PASSWORD": os.environ.get("CLICKHOUSE_PASSWORD", ""),
    "CLICKHOUSE_DATABASE": lambda spawner: f"student_{spawner.user.name}",
    "S3_ENDPOINT": os.environ.get("S3_ENDPOINT", ""),
    "S3_REGION": os.environ.get("S3_REGION", ""),
    "S3_PATH_STYLE": os.environ.get("S3_PATH_STYLE", "false"),
    "S3_BUCKET": os.environ.get("S3_BUCKET", ""),
    "S3_ACCESS_KEY": os.environ.get("S3_ACCESS_KEY", ""),
    "S3_SECRET_KEY": os.environ.get("S3_SECRET_KEY", ""),
    "KAFKA_BOOTSTRAP_SERVERS": os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"),
    "KAFKA_TOPIC": os.environ.get("KAFKA_TOPIC", "orders"),
    "KAFKA_SECURITY_PROTOCOL": os.environ.get("KAFKA_SECURITY_PROTOCOL", "PLAINTEXT"),
    "KAFKA_SASL_MECHANISM": os.environ.get("KAFKA_SASL_MECHANISM", ""),
    "KAFKA_USERNAME": os.environ.get("KAFKA_USERNAME", ""),
    "KAFKA_PASSWORD": os.environ.get("KAFKA_PASSWORD", ""),
}

# Удаляем контейнер после остановки,
# но пользовательские файлы сохраняем.
c.DockerSpawner.remove = True

# Отдельный Docker volume для каждого студента.
c.DockerSpawner.volumes = {
    "de-sandbox-user-{username}": "/home/jovyan/work",
    os.environ.get(
        "LESSONS_HOST_PATH",
        str(Path(__file__).resolve().parent / "lessons"),
    ): {
        "bind": "/home/jovyan/work/lessons",
        "mode": "ro",
    },
}

c.DockerSpawner.notebook_dir = "/home/jovyan/work"

# Ограничиваем привилегии и количество процессов в студенческом контейнере.
c.DockerSpawner.extra_host_config = {
    "cap_drop": ["ALL"],
    "security_opt": ["no-new-privileges:true"],
    "pids_limit": 512,
}

# Сразу открываем JupyterLab.
c.Spawner.default_url = "/lab"

# -------------------------
# Ограничения ресурсов
# -------------------------

c.Spawner.mem_limit = "2.5G"
c.Spawner.cpu_limit = 2
