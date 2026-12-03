
import asyncio
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import main


def test_health_check():
    result = asyncio.run(main.health_check())
    assert result == {"status": "ok"}


def test_readiness_check_success(monkeypatch):
    @contextmanager
    def fake_connect():
        yield SimpleNamespace(
            execute=lambda query: None
        )

    class FakeRedis:
        def ping(self):
            return True

    monkeypatch.setattr(
        main.engine,
        "connect",
        fake_connect,
    )
    monkeypatch.setattr(
        main,
        "get_redis",
        lambda: FakeRedis(),
    )

    result = asyncio.run(main.readiness_check())

    assert result == {
        "status": "ready",
        "checks": {
            "postgres": "ok",
            "redis": "ok",
        },
    }


def test_readiness_check_redis_failure(monkeypatch):
    @contextmanager
    def fake_connect():
        yield SimpleNamespace(
            execute=lambda query: None
        )

    class FakeRedis:
        def ping(self):
            raise ConnectionError("Redis unavailable")

    monkeypatch.setattr(
        main.engine,
        "connect",
        fake_connect,
    )
    monkeypatch.setattr(
        main,
        "get_redis",
        lambda: FakeRedis(),
    )

    with pytest.raises(HTTPException) as error:
        asyncio.run(main.readiness_check())

    assert error.value.status_code == 503
    assert error.value.detail["checks"]["postgres"] == "ok"
    assert error.value.detail["checks"]["redis"] == "error"
