
import json
import os

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.core.redis import get_redis
from app.sites import models
from app.sites.router import router
from app.users import models as user_models
from app.users.models import user_sites
from app.users.security import create_access_token
from app.users.router import router as auth_router

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

if not TEST_DATABASE_URL:
    pytest.skip("TEST_DATABASE_URL is required", allow_module_level=True)

if not TEST_DATABASE_URL.startswith("postgresql"):
    pytest.skip("Integration tests require PostgreSQL", allow_module_level=True)


class FakeRedis:
    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value):
        self.data[key] = value

    def delete(self, key):
        self.data.pop(key, None)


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
api.include_router(auth_router)
api.include_router(router)
api.dependency_overrides[get_db] = override_get_db


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-tests-32-bytes-minimum")

    Base.metadata.create_all(bind=test_engine)

    with TestingSessionLocal() as db:
        db.execute(delete(user_sites))
        db.execute(delete(models.Site))
        db.execute(delete(user_models.User))
        db.commit()

    fake_redis = FakeRedis()
    api.dependency_overrides[get_redis] = lambda: fake_redis

    with TestClient(api) as test_client:
        yield test_client

    api.dependency_overrides.pop(get_redis, None)
    Base.metadata.drop_all(bind=test_engine)


def create_user(client, username):
    response = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "password": "StrongPass123",
        },
    )
    assert response.status_code == 201

    with TestingSessionLocal() as db:
        user = db.scalar(
            __import__("sqlalchemy").select(user_models.User).where(
                user_models.User.username == username
            )
        )
        token = create_access_token(user.id)

    return {"Authorization": f"Bearer {token}"}


def test_add_site(client):
    headers = create_user(client, "user_one")

    response = client.post(
        "/api/sites",
        json={"url": "example.com"},
        headers=headers,
    )

    assert response.status_code == 201
    assert response.json()["url"] == "https://example.com"


def test_list_sites(client):
    headers = create_user(client, "user_one")

    client.post(
        "/api/sites",
        json={"url": "example.com"},
        headers=headers,
    )

    response = client.get("/api/sites", headers=headers)

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["url"] == "https://example.com"
    assert response.json()[0]["status"] == "unknown"


def test_list_sites_with_redis_status(client):
    headers = create_user(client, "user_one")

    create_response = client.post(
        "/api/sites",
        json={"url": "example.com"},
        headers=headers,
    )
    site_id = create_response.json()["id"]

    fake_redis = api.dependency_overrides[get_redis]()
    fake_redis.set(
        f"site:{site_id}:status",
        json.dumps(
            {
                "site_id": site_id,
                "url": "https://example.com",
                "status": "up",
                "status_code": 200,
                "response_time_ms": 125.5,
                "checked_at": "2026-12-03T12:00:00+00:00",
                "error": None,
            }
        ),
    )

    response = client.get("/api/sites", headers=headers)

    assert response.status_code == 200
    site = response.json()[0]
    assert site["status"] == "up"
    assert site["status_code"] == 200
    assert site["response_time_ms"] == 125.5


def test_duplicate_site_for_same_user(client):
    headers = create_user(client, "user_one")

    client.post(
        "/api/sites",
        json={"url": "example.com"},
        headers=headers,
    )

    response = client.post(
        "/api/sites",
        json={"url": "https://EXAMPLE.COM/"},
        headers=headers,
    )

    assert response.status_code == 409


def test_same_site_shared_between_users(client):
    headers_one = create_user(client, "user_one")
    headers_two = create_user(client, "user_two")

    response_one = client.post(
        "/api/sites",
        json={"url": "example.com"},
        headers=headers_one,
    )

    response_two = client.post(
        "/api/sites",
        json={"url": "https://example.com/"},
        headers=headers_two,
    )

    assert response_one.status_code == 201
    assert response_two.status_code == 201
    assert response_one.json()["id"] == response_two.json()["id"]

    sites_one = client.get("/api/sites", headers=headers_one).json()
    sites_two = client.get("/api/sites", headers=headers_two).json()

    assert len(sites_one) == 1
    assert len(sites_two) == 1
    assert sites_one[0]["id"] == sites_two[0]["id"]


def test_users_see_only_their_sites(client):
    headers_one = create_user(client, "user_one")
    headers_two = create_user(client, "user_two")

    client.post(
        "/api/sites",
        json={"url": "example.com"},
        headers=headers_one,
    )

    response = client.get("/api/sites", headers=headers_two)

    assert response.status_code == 200
    assert response.json() == []


def test_delete_site_removes_only_user_subscription(client):
    headers_one = create_user(client, "user_one")
    headers_two = create_user(client, "user_two")

    response = client.post(
        "/api/sites",
        json={"url": "example.com"},
        headers=headers_one,
    )
    site_id = response.json()["id"]

    client.post(
        "/api/sites",
        json={"url": "example.com"},
        headers=headers_two,
    )

    delete_response = client.delete(
        f"/api/sites/{site_id}",
        headers=headers_one,
    )

    assert delete_response.status_code == 204
    assert client.get("/api/sites", headers=headers_one).json() == []
    assert len(client.get("/api/sites", headers=headers_two).json()) == 1


def test_sites_require_authentication(client):
    response = client.get("/api/sites")
    assert response.status_code == 401


def test_invalid_site(client):
    headers = create_user(client, "user_one")

    response = client.post(
        "/api/sites",
        json={"url": "ftp://example.com"},
        headers=headers,
    )

    assert response.status_code == 422


def test_delete_missing_site(client):
    headers = create_user(client, "user_one")

    response = client.delete("/api/sites/999999", headers=headers)
    assert response.status_code == 404


def test_delete_site_after_last_user_unsubscribes(client):
    headers = create_user(client, "last_user")

    response = client.post(
        "/api/sites",
        json={"url": "example.com"},
        headers=headers,
    )
    assert response.status_code == 201

    site_id = response.json()["id"]

    fake_redis = api.dependency_overrides[get_redis]()
    redis_key = f"site:{site_id}:status"
    fake_redis.set(redis_key, '{"status": "up"}')

    delete_response = client.delete(
        f"/api/sites/{site_id}",
        headers=headers,
    )

    assert delete_response.status_code == 204
    assert fake_redis.get(redis_key) is None

    with TestingSessionLocal() as db:
        assert db.get(models.Site, site_id) is None
