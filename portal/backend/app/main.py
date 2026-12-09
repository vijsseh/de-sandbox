from __future__ import annotations

import hashlib
import ast
import json
import logging
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from contextlib import asynccontextmanager
from urllib.parse import quote

from fastapi import Cookie, FastAPI, File, Header, HTTPException, Response, UploadFile
import bcrypt
from sqlalchemy import select
from .db import DagUpload, Invite, OidcIdentity, PortalSession, Student, build_database
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings
from kafka import KafkaProducer
import requests
from starlette.middleware.sessions import SessionMiddleware
from . import oidc

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    oidc_enabled: bool = False
    oidc_issuer_url: str = "https://auth.dataengineerlab.online/realms/lab"
    oidc_client_id: str = "portal"
    oidc_client_secret: str = ""
    oidc_session_secret: str = ""
    database_url: str = "sqlite:///./portal.db"
    portal_base_url: str = "http://localhost:5173"
    jupyterhub_url: str = "https://jupyter.dataengineerlab.online"
    airflow_url: str = "https://airflow.dataengineerlab.online"
    kafka_ui_url: str = "https://kafka-admin.dataengineerlab.online"
    invite_ttl_hours: int = 48
    dag_upload_dir: str = "/app/airflow-dags"
    kafka_bootstrap_servers: str = "kafka:9092"
    kafka_events_topic: str = "student-events"
    admin_token: str
    airflow_provisioning_enabled: bool = False
    airflow_api_url: str = "https://airflow.dataengineerlab.online/api/v1"
    airflow_admin_username: str = ""
    airflow_admin_password: str = ""
    jupyterhub_provisioning_enabled: bool = False
    jupyterhub_provisioning_url: str = "http://hub:8081/hub/api/provision/users"
    jupyterhub_provisioning_token: str = ""


settings = Settings()
SessionLocal = build_database(settings.database_url)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield


app = FastAPI(title="Student Portal API", version="0.1.0", lifespan=lifespan)
oidc.configure(settings)
if settings.oidc_enabled:
    app.add_middleware(SessionMiddleware, secret_key=settings.oidc_session_secret,
                       session_cookie="oidc_flow", max_age=600, same_site="lax", https_only=True)
app.include_router(oidc.router)


class InviteResponse(BaseModel):
    invite_url: str
    expires_at: datetime


class RegistrationRequest(BaseModel):
    username: str = Field(pattern=r"^[a-z][a-z0-9]{2,31}$")
    password: str = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    username: str
    password: str


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def password_digest(password: str) -> bytes:
    return hashlib.sha256(password.encode("utf-8")).digest()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password_digest(password), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    if password_hash == "!oidc-only":
        return False
    return bcrypt.checkpw(password_digest(password), password_hash.encode("ascii"))


def current_student(session_token: str | None):
    if not session_token:
        raise HTTPException(status_code=401, detail="Authentication required")
    with SessionLocal() as db:
        session = db.get(PortalSession, token_hash(session_token))
        if not session or session.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
            raise HTTPException(status_code=401, detail="Session expired")
        student = db.get(Student, session.username)
        if not student:
            raise HTTPException(status_code=401, detail="Student not found")
        if settings.oidc_enabled and not db.scalar(select(OidcIdentity).where(OidcIdentity.username == student.username)):
            raise HTTPException(status_code=401, detail="Please sign in with Keycloak")
        return student


def publish_event(event: str, payload: dict) -> None:
    # Events never contain passwords or invitation tokens.
    try:
        producer = KafkaProducer(
            bootstrap_servers=settings.kafka_bootstrap_servers,
            value_serializer=lambda value: json.dumps(value).encode("utf-8"),
        )
        producer.send(settings.kafka_events_topic, {"event": event, **payload})
        producer.flush(2)
        producer.close()
    except Exception as exc:
        logger.warning("Kafka event was not published: %s", exc)


def provision_airflow_user(username: str, password: str) -> None:
    if not settings.airflow_provisioning_enabled:
        return
    if not settings.airflow_admin_username or not settings.airflow_admin_password:
        raise HTTPException(status_code=503, detail="Airflow provisioning is not configured")
    role_name = f"student_{username}"
    base = settings.airflow_api_url.rstrip("/")
    auth = (settings.airflow_admin_username, settings.airflow_admin_password)
    viewer = requests.get(f"{base}/roles", auth=auth, params={"limit": 100}, timeout=10)
    if viewer.status_code != 200:
        raise HTTPException(status_code=502, detail="Airflow Viewer role lookup failed")
    viewer_actions = next(
        (role.get("actions", []) for role in viewer.json().get("roles", []) if role.get("name") == "Viewer"),
        [],
    )
    role_response = requests.post(
        f"{base}/roles",
        auth=auth,
        json={"name": role_name, "actions": viewer_actions},
        timeout=10,
    )
    if role_response.status_code not in (200, 201, 409):
        raise HTTPException(status_code=502, detail="Airflow role provisioning failed")
    if role_response.status_code == 409:
        role_update = requests.patch(
            f"{base}/roles/{quote(role_name, safe='')}",
            auth=auth,
            json={"name": role_name, "actions": viewer_actions},
            timeout=10,
        )
        if role_update.status_code not in (200, 201):
            raise HTTPException(status_code=502, detail="Airflow role update failed")

    response = requests.post(
        f"{settings.airflow_api_url.rstrip('/')}/users",
        auth=(settings.airflow_admin_username, settings.airflow_admin_password),
        json={"username": username, "first_name": username, "last_name": "Student", "email": f"{username}@dataengineerlab.online", "password": password, "roles": [{"name": role_name}]},
        timeout=10,
    )
    if response.status_code not in (200, 201, 409):
        raise HTTPException(status_code=502, detail="Airflow user provisioning failed")


def grant_airflow_dag_access(username: str, dag_id: str) -> None:
    if not settings.airflow_provisioning_enabled:
        return
    auth = (settings.airflow_admin_username, settings.airflow_admin_password)
    base = settings.airflow_api_url.rstrip("/")
    role_name = f"student_{username}"
    role_url = f"{base}/roles/{quote(role_name, safe='')}"
    role_response = requests.get(role_url, auth=auth, timeout=10)
    if role_response.status_code == 404 and settings.oidc_enabled:
        created = requests.post(f"{base}/roles", auth=auth,
                                json={"name": role_name, "actions": []}, timeout=10)
        if created.status_code not in (200, 201, 409):
            raise HTTPException(status_code=502, detail="Airflow role creation failed")
        role_response = requests.get(role_url, auth=auth, timeout=10)
    if role_response.status_code != 200:
        raise HTTPException(status_code=502, detail="Airflow role lookup failed")
    role = role_response.json()
    actions = role.get("actions", [])
    existing = {
        (item.get("action", {}).get("name"), item.get("resource", {}).get("name"))
        for item in actions
    }
    resource_name = f"DAG:{dag_id}"
    permissions = [
        ("can_read", resource_name),
        ("can_edit", resource_name),
        ("can_create", resource_name),
        ("can_create", "DAG Runs"),
    ]
    for action_name, permission_resource in permissions:
        permission = (action_name, permission_resource)
        if permission not in existing:
            actions.append({
                "action": {"name": action_name},
                "resource": {"name": permission_resource},
            })
    payload = {"name": role_name, "actions": actions}
    update = None
    for attempt in range(15):
        update = requests.patch(role_url, auth=auth, json=payload, timeout=10)
        if update.status_code in (200, 201):
            return
        if update.status_code not in (400, 404) or attempt == 14:
            logger.warning(
                "Airflow DAG permission update failed: status=%s body=%s",
                update.status_code,
                update.text[:500],
            )
            break
        time.sleep(2)
    raise HTTPException(status_code=502, detail="Airflow DAG permissions failed")


def extract_dag_id(content: bytes, fallback: str) -> str:
    try:
        tree = ast.parse(content.decode("utf-8"))
    except (UnicodeDecodeError, SyntaxError):
        return fallback
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            for keyword in node.keywords:
                if keyword.arg == "dag_id" and isinstance(keyword.value, ast.Constant) and isinstance(keyword.value.value, str):
                    return keyword.value.value
    return fallback


def provision_jupyterhub_user(username: str, password: str) -> None:
    if not settings.jupyterhub_provisioning_enabled:
        return
    if not settings.jupyterhub_provisioning_token:
        raise HTTPException(status_code=503, detail="JupyterHub provisioning is not configured")
    response = requests.post(
        settings.jupyterhub_provisioning_url,
        headers={"X-Provisioning-Token": settings.jupyterhub_provisioning_token},
        json={"username": username, "password": password},
        timeout=10,
    )
    if response.status_code not in (200, 201, 409):
        raise HTTPException(status_code=502, detail="JupyterHub user provisioning failed")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/admin/invites", response_model=InviteResponse)
def create_invite(x_admin_token: str | None = Header(default=None)) -> InviteResponse:
    if not x_admin_token or not secrets.compare_digest(x_admin_token, settings.admin_token):
        raise HTTPException(status_code=401, detail="Admin authentication required")
    raw_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.invite_ttl_hours)
    with SessionLocal.begin() as db:
        db.add(Invite(token_hash=token_hash(raw_token), expires_at=expires_at, used=False))
    return InviteResponse(invite_url=f"{settings.portal_base_url}/invite/{raw_token}", expires_at=expires_at)


@app.post("/api/invites/{token}/register")
def register(token: str, request: RegistrationRequest) -> dict[str, str]:
    if settings.oidc_enabled:
        raise HTTPException(409, "Accounts are managed in Keycloak; use single sign-on")
    with SessionLocal.begin() as db:
        invite = db.get(Invite, token_hash(token))
        if not invite or invite.used or invite.expires_at < datetime.now(timezone.utc):
            raise HTTPException(status_code=410, detail="Invitation is invalid or expired")
        if db.get(Student, request.username):
            raise HTTPException(status_code=409, detail="Username is already taken")
        provision_airflow_user(request.username, request.password)
        provision_jupyterhub_user(request.username, request.password)
        db.add(Student(username=request.username, password_hash=hash_password(request.password), created_at=datetime.now(timezone.utc)))
        invite.used = True
    publish_event("student.registered", {"username": request.username})
    return {"username": request.username, "status": "registered"}


@app.post("/api/login")
def login(request: LoginRequest, response: Response) -> dict[str, str]:
    if settings.oidc_enabled:
        raise HTTPException(409, "Use single sign-on")
    with SessionLocal.begin() as db:
        student = db.get(Student, request.username)
        if not student or not verify_password(request.password, student.password_hash):
            raise HTTPException(status_code=401, detail="Invalid credentials")
        raw_token = secrets.token_urlsafe(32)
        db.add(PortalSession(token_hash=token_hash(raw_token), username=student.username, expires_at=datetime.now(timezone.utc) + timedelta(hours=12)))
    response.set_cookie("portal_session", raw_token, httponly=True, secure=True, samesite="lax", max_age=43200)
    return {"username": request.username}


@app.post("/api/logout")
def logout(response: Response, portal_session: str | None = Cookie(default=None)) -> dict[str, str]:
    if portal_session:
        with SessionLocal.begin() as db:
            db.query(PortalSession).filter_by(token_hash=token_hash(portal_session)).delete()
    response.delete_cookie("portal_session")
    return {"status": "logged_out", **({"logout_url": oidc.logout_url(settings)} if settings.oidc_enabled else {})}


@app.get("/api/me")
def dashboard(portal_session: str | None = Cookie(default=None)) -> dict:
    student = current_student(portal_session)
    return {
        "username": student.username,
        "links": {
            "jupyterhub": settings.jupyterhub_url,
            "airflow": settings.airflow_url,
            "kafka_ui": settings.kafka_ui_url,
        },
    }


@app.post("/api/dags/upload")
async def upload_dag(file: UploadFile = File(...), portal_session: str | None = Cookie(default=None)) -> dict:
    student = current_student(portal_session)
    if not file.filename or not file.filename.endswith(".py"):
        raise HTTPException(status_code=400, detail="Only .py DAG files are accepted")
    content = await file.read()
    if len(content) > 256 * 1024:
        raise HTTPException(status_code=413, detail="DAG is too large")
    try:
        compile(content.decode("utf-8"), file.filename, "exec")
    except (UnicodeDecodeError, SyntaxError) as exc:
        raise HTTPException(status_code=400, detail=f"DAG validation failed: {exc}") from exc
    upload_dir = Path(settings.dag_upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    original_name = Path(file.filename).name
    safe_stem = Path(original_name).stem.replace("-", "_")
    safe_suffix = Path(original_name).suffix.lower()
    safe_name = f"{student.username}__{safe_stem}{safe_suffix}"
    dag_id = extract_dag_id(content, Path(safe_name).stem)
    destination = upload_dir / safe_name
    destination.write_bytes(content)
    with SessionLocal.begin() as db:
        db.merge(DagUpload(
            dag_id=dag_id,
            username=student.username,
            filename=safe_name,
            created_at=datetime.now(timezone.utc),
        ))
    grant_airflow_dag_access(student.username, dag_id)
    publish_event("dag.validated", {"filename": safe_name, "valid": True})
    publish_event("dag.published", {"filename": safe_name})
    return {"filename": safe_name, "dag_id": dag_id, "status": "published", "published": True}
