import json
import os

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from sqlalchemy import delete, create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.core.redis import get_redis
from app.sites import models
from app.sites.router import router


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
api.include_router(router)

api.dependency_overrides[get_db] = override_get_db


@pytest.fixture
def client():
    Base.metadata.create_all(bind=test_engine)

    with TestingSessionLocal() as db:
        db.execute(delete(models.Site))
        db.commit()

    fake_redis = FakeRedis()

    api.dependency_overrides[get_redis] = lambda: fake_redis

    with TestClient(api) as test_client:
        yield test_client

    api.dependency_overrides.pop(get_redis, None)
    Base.metadata.drop_all(bind=test_engine)


def test_add_site(client):
    response = client.post(
        "/api/sites",
        json={"url": "example.com"},
    )

    assert response.status_code == 201
    assert response.json()["url"] == "https://example.com"


def test_list_sites(client):
    client.post("/api/sites", json={"url": "example.com"})

    response = client.get("/api/sites")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["url"] == "https://example.com"
    assert response.json()[0]["status"] == "unknown"


def test_list_sites_with_redis_status(client):
    create_response = client.post(
        "/api/sites",
        json={"url": "example.com"},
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

    response = client.get("/api/sites")

    assert response.status_code == 200

    site = response.json()[0]

    assert site["status"] == "up"
    assert site["status_code"] == 200
    assert site["response_time_ms"] == 125.5
    assert site["checked_at"] == "2026-12-03T12:00:00Z"


def test_duplicate_site(client):
    client.post("/api/sites", json={"url": "example.com"})

    response = client.post(
        "/api/sites",
        json={"url": "https://EXAMPLE.COM/"},
    )

    assert response.status_code == 409


def test_invalid_site(client):
    response = client.post(
        "/api/sites",
        json={"url": "ftp://example.com"},
    )

    assert response.status_code == 422


def test_delete_site(client):
    create_response = client.post(
        "/api/sites",
        json={"url": "example.com"},
    )

    site_id = create_response.json()["id"]

    response = client.delete(f"/api/sites/{site_id}")

    assert response.status_code == 204

    list_response = client.get("/api/sites")

    assert list_response.json() == []


def test_delete_missing_site(client):
    response = client.delete("/api/sites/999999")

    assert response.status_code == 404
