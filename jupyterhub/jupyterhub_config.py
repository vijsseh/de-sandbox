import os
import re
import json
import secrets

from jupyterhub.handlers import BaseHandler
from tornado.web import HTTPError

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

c.DockerSpawner.environment = {
    "SPARK_LOCAL_HOSTNAME": lambda spawner: f"de-{spawner.user.name}"
}

# Удаляем контейнер после остановки,
# но пользовательские файлы сохраняем.
c.DockerSpawner.remove = True

# Отдельный Docker volume для каждого студента.
c.DockerSpawner.volumes = {
    "de-sandbox-user-{username}": "/home/jovyan/work"
}

c.DockerSpawner.notebook_dir = "/home/jovyan/work"

# Ограничиваем привилегии и количество процессов в студенческом контейнере.
c.DockerSpawner.extra_host_config = {
    "cap_drop": ["ALL"],
    "security_opt": ["no-new-privileges:true"],
    "pids_limit": 256,
}

# Сразу открываем JupyterLab.
c.Spawner.default_url = "/lab"

# -------------------------
# Ограничения ресурсов
# -------------------------

c.Spawner.mem_limit = "1.5G"
c.Spawner.cpu_limit = 1.0

# Switch only after the realm, HTTPS endpoint and client secrets are ready.
if os.environ.get("OIDC_ENABLED", "false").lower() == "true":
    issuer = os.environ.get("OIDC_ISSUER_URL", "https://auth.dataengineerlab.online/realms/lab").rstrip("/")
    client_secret = os.environ.get("OIDC_CLIENT_SECRET", "")
    if not issuer.startswith("https://") or not client_secret:
        raise RuntimeError("OIDC requires an HTTPS issuer and a client secret")
    c.JupyterHub.authenticator_class = "generic-oauth"
    c.JupyterHub.extra_handlers = []
    c.Authenticator.admin_users = set()
    c.Authenticator.allow_all = False
    c.Authenticator.username_pattern = r"^(?!(?:admin|administrator|root|airflow|jupyterhub|portal|keycloak)$)[a-z][a-z0-9]{2,31}$"
    c.NativeAuthenticator.enable_signup = False
    c.GenericOAuthenticator.client_id = "jupyterhub"
    c.GenericOAuthenticator.client_secret = client_secret
    c.GenericOAuthenticator.oauth_callback_url = "https://jupyter.dataengineerlab.online/hub/oauth_callback"
    c.GenericOAuthenticator.authorize_url = issuer + "/protocol/openid-connect/auth"
    c.GenericOAuthenticator.token_url = issuer + "/protocol/openid-connect/token"
    c.GenericOAuthenticator.userdata_url = issuer + "/protocol/openid-connect/userinfo"
    c.GenericOAuthenticator.scope = ["openid", "profile", "email"]
    c.GenericOAuthenticator.username_claim = "preferred_username"
    c.GenericOAuthenticator.manage_groups = True
    c.GenericOAuthenticator.auth_state_groups_key = "oauth_user.groups"
    c.GenericOAuthenticator.allowed_groups = {"/students"}
    c.GenericOAuthenticator.admin_groups = {"/lab-admins"}
    c.GenericOAuthenticator.enable_pkce = True
    c.GenericOAuthenticator.auto_login = True
    c.GenericOAuthenticator.allow_existing_users = False
