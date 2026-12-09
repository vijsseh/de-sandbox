"""Airflow FAB OAuth configuration; legacy DB auth remains the default."""
import os
import re
from flask_appbuilder.security.manager import AUTH_DB, AUTH_OAUTH
from airflow.providers.fab.auth_manager.security_manager.override import FabAirflowSecurityManagerOverride

AUTH_TYPE = AUTH_DB

if os.environ.get('OIDC_ENABLED', 'false').lower() == 'true':
    issuer = os.environ.get('OIDC_ISSUER_URL', '').rstrip('/')
    secret = os.environ.get('OIDC_CLIENT_SECRET', '')
    if not issuer.startswith('https://') or not secret:
        raise RuntimeError('OIDC requires an HTTPS issuer and client secret')
    AUTH_TYPE = AUTH_OAUTH
    AUTH_USER_REGISTRATION = True
    AUTH_USER_REGISTRATION_ROLE = 'Public'
    AUTH_ROLES_SYNC_AT_LOGIN = False
    OAUTH_PROVIDERS = [{
        'name': 'keycloak', 'icon': 'fa-key', 'token_key': 'access_token',
        'remote_app': {
            'client_id': 'airflow', 'client_secret': secret,
            'server_metadata_url': issuer + '/.well-known/openid-configuration',
            'client_kwargs': {'scope': 'openid profile email', 'code_challenge_method': 'S256'},
        },
    }]

    class LabSecurityManager(FabAirflowSecurityManagerOverride):
        def oauth_user_info(self, provider, response=None):
            if provider != 'keycloak':
                return {}
            info = self.oauth_remotes[provider].userinfo()
            username = info.get('preferred_username', '')
            if ('/students' not in info.get('groups', []) or
                    not re.fullmatch(r'[a-z][a-z0-9]{2,31}', username) or
                    username in {'admin', 'administrator', 'root', 'airflow', 'jupyterhub', 'portal', 'keycloak'}):
                return {}
            return {'username': username, 'lab_admin': '/lab-admins' in info.get('groups', []), 'email': info.get('email') or f'{username}@dataengineerlab.online',
                    'first_name': info.get('given_name', username), 'last_name': info.get('family_name', 'Student')}

        def auth_user_oauth(self, userinfo):
            if not userinfo.get('username'):
                return None
            user = super().auth_user_oauth(userinfo)
            if user is None:
                return None
            if userinfo.get('lab_admin'):
                user.roles = [self.find_role('Admin')]
                self.update_user(user)
                return user
            # No Viewer inheritance: own-DAG permissions are granted by the portal.
            role_name = 'student_' + user.username
            role = self.find_role(role_name) or self.add_role(role_name)
            for action, resource in [('can_read', 'Website'), ('menu_access', 'DAGs')]:
                permission = self.get_permission(action, resource)
                if permission:
                    self.add_permission_to_role(role, permission)
            user.roles = [role]
            self.update_user(user)
            return user

    SECURITY_MANAGER_CLASS = LabSecurityManager
