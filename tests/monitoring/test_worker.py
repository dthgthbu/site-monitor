
import asyncio
import socket

import pytest

from app.monitoring.worker import (
    PublicDNSResolver,
    save_results,
)


class FakeLoop:
    def __init__(self, address):
        self.address = address

    async def getaddrinfo(self, *args, **kwargs):
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                (self.address, 443),
            )
        ]


@pytest.mark.asyncio
async def test_resolver_accepts_public_ip(monkeypatch):
    loop = FakeLoop("8.8.8.8")

    monkeypatch.setattr(
        asyncio,
        "get_running_loop",
        lambda: loop,
    )

    resolver = PublicDNSResolver()

    result = await resolver.resolve(
        "example.com",
        443,
    )

    assert len(result) == 1
    assert result[0]["host"] == "8.8.8.8"


@pytest.mark.asyncio
async def test_resolver_blocks_private_ip(monkeypatch):
    loop = FakeLoop("192.168.1.1")

    monkeypatch.setattr(
        asyncio,
        "get_running_loop",
        lambda: loop,
    )

    resolver = PublicDNSResolver()

    with pytest.raises(OSError):
        await resolver.resolve(
            "internal.example",
            443,
        )


@pytest.mark.asyncio
async def test_resolver_blocks_loopback_ip(monkeypatch):
    loop = FakeLoop("127.0.0.1")

    monkeypatch.setattr(
        asyncio,
        "get_running_loop",
        lambda: loop,
    )

    resolver = PublicDNSResolver()

    with pytest.raises(OSError):
        await resolver.resolve(
            "localhost",
            443,
        )


def test_save_results_to_redis():
    class FakeRedis:
        def __init__(self):
            self.saved = {}

        def setex(self, key, ttl, value):
            self.saved[key] = {
                "ttl": ttl,
                "value": value,
            }

    fake_redis = FakeRedis()

    results = [
        {
            "site_id": 2,
            "url": "https://example.com",
            "status": "up",
            "status_code": 200,
            "response_time_ms": 100.5,
            "checked_at": "2026-12-03T12:00:00+00:00",
            "error": None,
        }
    ]

    save_results(fake_redis, results)

    assert "site:2:status" in fake_redis.saved
    assert fake_redis.saved["site:2:status"]["ttl"] > 0
