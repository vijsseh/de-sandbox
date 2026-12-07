from __future__ import annotations

import hashlib
import json
import logging
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, HTTPException, UploadFile
from passlib.hash import bcrypt
from sqlalchemy import select
from .db import Invite, Student, build_database
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings
from kafka import KafkaProducer

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    database_url: str = "sqlite:///./portal.db"
    portal_base_url: str = "http://localhost:5173"
    jupyterhub_url: str = "https://jupyter.dataengineerlab.online"
    airflow_url: str = "https://airflow.dataengineerlab.online"
    kafka_ui_url: str = "https://kafka-admin.dataengineerlab.online"
    invite_ttl_hours: int = 48
    dag_upload_dir: str = "./uploads"
    kafka_bootstrap_servers: str = "kafka:9092"
    kafka_events_topic: str = "student-events"


settings = Settings()
SessionLocal = build_database(settings.database_url)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield


app = FastAPI(title="Student Portal API", version="0.1.0", lifespan=lifespan)


class InviteResponse(BaseModel):
    invite_url: str
    expires_at: datetime


class RegistrationRequest(BaseModel):
    username: str = Field(pattern=r"^[a-z][a-z0-9]{2,31}$")
    password: str = Field(min_length=12, max_length=128)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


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


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/admin/invites", response_model=InviteResponse)
def create_invite() -> InviteResponse:
    raw_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.invite_ttl_hours)
    with SessionLocal.begin() as db:
        db.add(Invite(token_hash=token_hash(raw_token), expires_at=expires_at, used=False))
    return InviteResponse(invite_url=f"{settings.portal_base_url}/invite/{raw_token}", expires_at=expires_at)


@app.post("/api/invites/{token}/register")
def register(token: str, request: RegistrationRequest) -> dict[str, str]:
    with SessionLocal.begin() as db:
        invite = db.get(Invite, token_hash(token))
        if not invite or invite.used or invite.expires_at < datetime.now(timezone.utc):
            raise HTTPException(status_code=410, detail="Invitation is invalid or expired")
        if db.get(Student, request.username):
            raise HTTPException(status_code=409, detail="Username is already taken")
        db.add(Student(username=request.username, password_hash=bcrypt.hash(request.password), created_at=datetime.now(timezone.utc)))
        invite.used = True
    publish_event("student.registered", {"username": request.username})
    return {"username": request.username, "status": "registered"}


@app.get("/api/me/{username}")
def dashboard(username: str) -> dict:
    with SessionLocal() as db:
        if not db.get(Student, username):
            raise HTTPException(status_code=404, detail="Student not found")
    return {
        "username": username,
        "links": {
            "jupyterhub": settings.jupyterhub_url,
            "airflow": settings.airflow_url,
            "kafka_ui": settings.kafka_ui_url,
        },
    }


@app.post("/api/dags/upload")
async def upload_dag(file: UploadFile = File(...)) -> dict:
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
    safe_name = Path(file.filename).name
    destination = upload_dir / safe_name
    destination.write_bytes(content)
    publish_event("dag.validated", {"filename": safe_name, "valid": True})
    return {"filename": safe_name, "status": "validated", "published": False}
