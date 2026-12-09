"""Authorization-code OIDC login. Tokens remain on the server."""
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import IntegrityError

from .db import OidcIdentity, PortalSession, Student

router = APIRouter()
oauth = OAuth()
RESERVED_NAMES = {'admin', 'administrator', 'root', 'airflow', 'jupyterhub', 'portal', 'keycloak'}


def configure(settings):
    if not settings.oidc_enabled:
        return
    if (not settings.oidc_issuer_url.startswith('https://') or
            not settings.portal_base_url.startswith('https://') or
            not settings.oidc_client_secret or len(settings.oidc_session_secret) < 32):
        raise RuntimeError('OIDC requires HTTPS issuer/portal URLs, client secret and a session secret of at least 32 characters')
    oauth.register(
        name='keycloak',
        client_id=settings.oidc_client_id,
        client_secret=settings.oidc_client_secret,
        server_metadata_url=settings.oidc_issuer_url.rstrip('/') + '/.well-known/openid-configuration',
        client_kwargs={'scope': 'openid profile email', 'code_challenge_method': 'S256'},
    )


def validate_identity(claims, settings):
    username = claims.get('preferred_username', '')
    if (claims.get('iss') != settings.oidc_issuer_url or not claims.get('sub') or
            not isinstance(username, str) or not re.fullmatch(r'[a-z][a-z0-9]{2,31}', username) or
            username in RESERVED_NAMES or '/students' not in claims.get('groups', [])):
        raise HTTPException(403, 'An approved student identity is required')
    return username


@router.get('/api/auth/config')
def auth_config():
    from .main import settings
    return {'oidc_enabled': settings.oidc_enabled}


@router.get('/api/auth/login')
async def login(request: Request):
    from .main import settings
    if not settings.oidc_enabled:
        raise HTTPException(404)
    return await oauth.keycloak.authorize_redirect(
        request, settings.portal_base_url.rstrip('/') + '/api/auth/callback',
    )


@router.get('/api/auth/callback')
async def callback(request: Request):
    from .main import SessionLocal, settings, token_hash
    if not settings.oidc_enabled:
        raise HTTPException(404)
    try:
        # Authlib validates state, issuer, signature, audience, expiry and nonce.
        token = await oauth.keycloak.authorize_access_token(request)
    except (OAuthError, ValueError):
        raise HTTPException(400, 'OIDC authentication failed; please start login again') from None
    claims = token.get('userinfo') or {}
    username = validate_identity(claims, settings)
    raw_token = secrets.token_urlsafe(32)
    try:
        with SessionLocal.begin() as db:
            identity = db.get(OidcIdentity, (settings.oidc_issuer_url, claims['sub']))
            if identity:
                if identity.username != username:
                    raise HTTPException(409, 'Identity rename requires administrator migration')
            else:
                if db.get(Student, username):
                    raise HTTPException(409, 'Username already exists; administrator migration required')
                db.add(Student(username=username, password_hash='!oidc-only', created_at=datetime.now(timezone.utc)))
                db.add(OidcIdentity(issuer=settings.oidc_issuer_url, subject=claims['sub'], username=username))
            db.add(PortalSession(token_hash=token_hash(raw_token), username=username,
                                 expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
    except IntegrityError:
        raise HTTPException(409, 'Concurrent identity registration; please retry login') from None
    request.session.clear()
    response = RedirectResponse('/', status_code=303)
    response.set_cookie('portal_session', raw_token, httponly=True, secure=True, samesite='lax', max_age=3600)
    return response


def logout_url(settings):
    return settings.oidc_issuer_url.rstrip('/') + '/protocol/openid-connect/logout?' + urlencode({
        'client_id': settings.oidc_client_id,
        'post_logout_redirect_uri': settings.portal_base_url.rstrip('/') + '/',
    })
