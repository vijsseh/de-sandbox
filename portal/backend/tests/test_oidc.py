import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

_db = tempfile.TemporaryDirectory()
os.environ.update(ADMIN_TOKEN='test-admin', DATABASE_URL='sqlite:///' + str(Path(_db.name) / 'portal.db'), OIDC_ENABLED='true', OIDC_ISSUER_URL='https://auth.example/realms/lab', OIDC_CLIENT_SECRET='test-secret', OIDC_SESSION_SECRET='test-cookie-secret-at-least-32-characters', PORTAL_BASE_URL='https://portal.example')
from app.main import app, SessionLocal, settings
from app.db import OidcIdentity, PortalSession, Student


@pytest.fixture(autouse=True)
def reset_database():
    with SessionLocal.begin() as db:
        for model in (OidcIdentity, PortalSession, Student):
            db.query(model).delete()


@pytest.fixture
def client():
    with TestClient(app, base_url='https://portal.example') as client:
        yield client


def claims(**updates):
    return {'iss': settings.oidc_issuer_url, 'sub': 'subject-123', 'preferred_username': 'studentone', 'groups': ['/students'], **updates}


def callback(client, identity):
    with patch('app.oidc.oauth.keycloak.authorize_access_token', new=AsyncMock(return_value={'userinfo': identity})):
        return client.get('/api/auth/callback', follow_redirects=False)


def test_legacy_password_login_disabled(client):
    assert client.post('/api/login', json={'username': 'admin', 'password': 'password'}).status_code == 409


def test_legacy_registration_disabled(client):
    assert client.post('/api/invites/anything/register', json={'username': 'newuser', 'password': 'long-enough-password'}).status_code == 409


def test_callback_rejects_missing_state(client):
    # Exercise Authlib rather than mocking the token exchange.
    response = client.get('/api/auth/callback?code=forged&state=unknown', follow_redirects=False)
    assert response.status_code == 400
    assert 'portal_session' not in response.cookies


def test_authorization_uses_state_nonce_pkce_and_fixed_callback(client):
    from app.oidc import oauth
    metadata = {'issuer': settings.oidc_issuer_url, 'authorization_endpoint': settings.oidc_issuer_url + '/protocol/openid-connect/auth'}
    with patch.object(oauth.keycloak, 'load_server_metadata', new=AsyncMock(return_value=metadata)):
        response = client.get('/api/auth/login', follow_redirects=False)
    from urllib.parse import urlparse, parse_qs
    query = parse_qs(urlparse(response.headers['location']).query)
    assert query['state'] and query['nonce'] and query['code_challenge']
    assert query['code_challenge_method'] == ['S256']
    assert query['redirect_uri'] == ['https://portal.example/api/auth/callback']


def test_member_gets_session_and_stable_identity(client):
    assert callback(client, claims()).status_code == 303
    assert client.get('/api/me').json()['username'] == 'studentone'
    with SessionLocal() as db:
        assert db.query(OidcIdentity).one().subject == 'subject-123'
    assert callback(client, claims()).status_code == 303
    with SessionLocal() as db:
        assert db.query(Student).count() == 1


@pytest.mark.parametrize('identity', [claims(groups=[]), claims(preferred_username='admin'), claims(iss='https://evil.example'), claims(sub=''), claims(preferred_username='../bad')])
def test_untrusted_or_unapproved_identity_is_rejected(client, identity):
    assert callback(client, identity).status_code == 403
    with SessionLocal() as db:
        assert db.query(Student).count() == 0


def test_existing_username_cannot_be_claimed(client):
    with SessionLocal.begin() as db:
        db.add(Student(username='studentone', password_hash='legacy', created_at=datetime.now(timezone.utc)))
    assert callback(client, claims()).status_code == 409
    with SessionLocal() as db:
        assert db.query(OidcIdentity).count() == 0
        assert db.get(Student, 'studentone').password_hash == 'legacy'


def test_different_subject_cannot_take_over_user(client):
    assert callback(client, claims()).status_code == 303
    assert callback(client, claims(sub='another-subject')).status_code == 409


def test_subject_rename_cannot_switch_local_identity(client):
    assert callback(client, claims()).status_code == 303
    assert callback(client, claims(preferred_username='otherstudent')).status_code == 409


def test_logout_invalidates_local_session_and_returns_idp_logout(client):
    callback(client, claims())
    response = client.post('/api/logout')
    assert response.status_code == 200
    assert response.json()['logout_url'].startswith(settings.oidc_issuer_url + '/protocol/openid-connect/logout?')
    assert client.get('/api/me').status_code == 401


def test_old_password_session_does_not_survive_oidc_switch(client):
    from app.main import token_hash
    from datetime import timedelta
    with SessionLocal.begin() as db:
        db.add(Student(username='oldstudent', password_hash='legacy', created_at=datetime.now(timezone.utc)))
        db.add(PortalSession(token_hash=token_hash('old-session'), username='oldstudent', expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
    client.cookies.set('portal_session', 'old-session')
    assert client.get('/api/me').status_code == 401


@pytest.mark.parametrize('bad_claim', ['iss', 'aud', 'nonce', 'exp', 'signature'])
def test_real_id_token_validation_rejects_bad_tokens(bad_claim):
    """Use actual JWT verification, not a mocked successful OAuth callback."""
    import asyncio
    import time
    from authlib.jose import JsonWebKey, jwt
    from app.oidc import oauth
    key = JsonWebKey.generate_key('RSA', 2048, is_private=True, options={'kid': 'test-key'})
    wrong_key = JsonWebKey.generate_key('RSA', 2048, is_private=True, options={'kid': 'test-key'})
    now = int(time.time())
    payload = {'iss': settings.oidc_issuer_url, 'aud': 'portal', 'sub': 'subject-123', 'nonce': 'expected-nonce', 'iat': now, 'exp': now + 300}
    if bad_claim == 'iss': payload['iss'] = 'https://evil.example'
    if bad_claim == 'aud': payload['aud'] = 'another-client'
    if bad_claim == 'nonce': payload['nonce'] = 'other-nonce'
    if bad_claim == 'exp': payload['exp'] = now - 3600
    signed = jwt.encode({'alg': 'RS256', 'kid': 'test-key'}, payload, wrong_key if bad_claim == 'signature' else key).decode()
    metadata = {'issuer': settings.oidc_issuer_url, 'id_token_signing_alg_values_supported': ['RS256']}
    with patch.object(oauth.keycloak, 'load_server_metadata', new=AsyncMock(return_value=metadata)), patch.object(oauth.keycloak, 'fetch_jwk_set', new=AsyncMock(return_value={'keys': [key.as_dict()]})):
        with pytest.raises(Exception):
            asyncio.run(oauth.keycloak.parse_id_token({'id_token': signed}, nonce='expected-nonce'))


def test_real_id_token_validation_accepts_valid_token():
    import asyncio
    import time
    from authlib.jose import JsonWebKey, jwt
    from app.oidc import oauth
    key = JsonWebKey.generate_key('RSA', 2048, is_private=True, options={'kid': 'test-key'})
    now = int(time.time())
    payload = {**claims(), 'aud': 'portal', 'nonce': 'expected-nonce', 'iat': now, 'exp': now + 300}
    signed = jwt.encode({'alg': 'RS256', 'kid': 'test-key'}, payload, key).decode()
    metadata = {'issuer': settings.oidc_issuer_url, 'id_token_signing_alg_values_supported': ['RS256']}
    with patch.object(oauth.keycloak, 'load_server_metadata', new=AsyncMock(return_value=metadata)), patch.object(oauth.keycloak, 'fetch_jwk_set', new=AsyncMock(return_value={'keys': [key.as_dict()]})):
        result = asyncio.run(oauth.keycloak.parse_id_token({'id_token': signed}, nonce='expected-nonce'))
    assert result['sub'] == 'subject-123'


def test_oidc_only_account_cannot_use_password_login_after_rollback(client):
    callback(client, claims())
    with patch.object(settings, 'oidc_enabled', False):
        assert client.post('/api/login', json={'username': 'studentone', 'password': 'anything'}).status_code == 401
