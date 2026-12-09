import runpy
from airflow import settings
from airflow.utils import db
from airflow.www.app import create_app
from unittest.mock import Mock

db.initdb()
app = create_app(testing=True)
with app.test_request_context():
    sm = app.appbuilder.sm
    assert type(sm).__name__ == 'LabSecurityManager'
    assert sm.auth_user_oauth({}) is None
    sm.oauth_remotes['keycloak'] = Mock()
    sm.oauth_remotes['keycloak'].userinfo.return_value = {'preferred_username': 'studentone', 'groups': ['/students']}
    info = sm.oauth_user_info('keycloak')
    assert info['username'] == 'studentone'
    user = sm.auth_user_oauth(info)
    assert user is not None
    assert [r.name for r in user.roles] == ['student_studentone']
    assert all(p.resource.name != 'DAGs' or p.action.name != 'can_read' for p in user.roles[0].permissions)
    sm.oauth_remotes['keycloak'].userinfo.return_value = {'preferred_username': 'admin', 'groups': ['/students']}
    assert sm.oauth_user_info('keycloak') == {}
    sm.oauth_remotes['keycloak'].userinfo.return_value = {'preferred_username': 'studenttwo', 'groups': []}
    assert sm.oauth_user_info('keycloak') == {}
    sm.oauth_remotes['keycloak'].userinfo.return_value = {'preferred_username': 'teacherone', 'groups': ['/students', '/lab-admins']}
    teacher = sm.auth_user_oauth(sm.oauth_user_info('keycloak'))
    assert [r.name for r in teacher.roles] == ['Admin']
    sm.oauth_remotes['keycloak'].userinfo.return_value = {'preferred_username': 'teacherone', 'groups': ['/students']}
    teacher = sm.auth_user_oauth(sm.oauth_user_info('keycloak'))
    assert [r.name for r in teacher.roles] == ['student_teacherone']
    print('Airflow OAuth registration, role and admin revocation checks passed')
