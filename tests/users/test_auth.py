
import os

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.users import models
from app.users.router import router


TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

if not TEST_DATABASE_URL:
    pytest.skip(
        "TEST_DATABASE_URL is required",
        allow_module_level=True,
    )

if not TEST_DATABASE_URL.startswith("postgresql"):
    pytest.skip(
        "Integration tests require PostgreSQL",
        allow_module_level=True,
    )


test_engine = create_engine(TEST_DATABASE_URL)

TestingSessionLocal = sessionmaker(
    bind=test_engine,
    autoflush=False,
    autocommit=False,
)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


api = FastAPI()
api.include_router(router)
api.dependency_overrides[get_db] = override_get_db


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-tests")
    monkeypatch.setenv(
        "SECRET_KEY",
        "test-secret-key-for-tests-32-bytes-minimum",
    )

    Base.metadata.create_all(bind=test_engine)

    with TestingSessionLocal() as db:
        db.execute(delete(models.User))
        db.commit()

    with TestClient(api) as test_client:
        yield test_client

    Base.metadata.drop_all(bind=test_engine)


def test_register_user(client):
    response = client.post(
        "/api/auth/register",
        json={
            "username": "test_user",
            "password": "StrongPass123",
        },
    )

    assert response.status_code == 201
    assert response.json()["username"] == "test_user"
    assert "password_hash" not in response.json()


def test_register_duplicate_username(client):
    payload = {
        "username": "test_user",
        "password": "StrongPass123",
    }

    client.post("/api/auth/register", json=payload)
    response = client.post("/api/auth/register", json=payload)

    assert response.status_code == 409


def test_register_short_password(client):
    response = client.post(
        "/api/auth/register",
        json={
            "username": "test_user",
            "password": "123",
        },
    )

    assert response.status_code == 422


def test_login_success(client):
    client.post(
        "/api/auth/register",
        json={
            "username": "test_user",
            "password": "StrongPass123",
        },
    )

    response = client.post(
        "/api/auth/login",
        json={
            "username": "test_user",
            "password": "StrongPass123",
        },
    )

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"]


def test_login_wrong_password(client):
    client.post(
        "/api/auth/register",
        json={
            "username": "test_user",
            "password": "StrongPass123",
        },
    )

    response = client.post(
        "/api/auth/login",
        json={
            "username": "test_user",
            "password": "WrongPass123",
        },
    )

    assert response.status_code == 401
