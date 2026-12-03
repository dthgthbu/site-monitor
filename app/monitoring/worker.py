
import asyncio
import ipaddress
import json
import logging
import os
import socket
import time

from datetime import datetime, timezone

import aiohttp
import redis

from sqlalchemy import select

from app.core.database import SessionLocal
from app.sites.models import Site


logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(message)s",
)

logger = logging.getLogger(__name__)


REDIS_URL = os.getenv(
    "REDIS_URL",
    "redis://localhost:6379/0",
)

CHECK_INTERVAL = int(
    os.getenv("CHECK_INTERVAL_SECONDS", "60")
)

REQUEST_TIMEOUT = int(
    os.getenv("REQUEST_TIMEOUT_SECONDS", "10")
)

RESULT_TTL = int(
    os.getenv("RESULT_TTL_SECONDS", "300")
)

MAX_CONCURRENT_CHECKS = int(
    os.getenv("MAX_CONCURRENT_CHECKS", "20")
)

USER_AGENT = os.getenv(
    "USER_AGENT",
    "SiteMonitor/1.0",
)


class PublicDNSResolver(aiohttp.abc.AbstractResolver):
    """
    Resolves hostnames and rejects private or non-public IP addresses.

    aiohttp connects to the validated IP while preserving the original
    hostname for HTTP Host and TLS certificate verification.
    """

    async def resolve(
        self,
        host,
        port=0,
        family=socket.AF_INET,
    ):
        loop = asyncio.get_running_loop()

        records = await loop.getaddrinfo(
            host,
            port,
            family=family,
            type=socket.SOCK_STREAM,
        )

        results = []
        seen = set()

        for address_family, socktype, proto, canonname, sockaddr in records:
            ip = ipaddress.ip_address(sockaddr[0])

            if not ip.is_global:
                raise OSError(
                    f"Blocked non-public IP address: {ip}"
                )

            if str(ip) in seen:
                continue

            seen.add(str(ip))

            results.append(
                {
                    "hostname": host,
                    "host": str(ip),
                    "port": port,
                    "family": address_family,
                    "proto": proto,
                    "flags": 0,
                }
            )

        if not results:
            raise OSError(f"No public IP addresses found for {host}")

        return results

    async def close(self):
        pass


def get_sites():
    """Load monitored sites from PostgreSQL."""

    with SessionLocal() as db:
        statement = select(Site).order_by(Site.id)

        sites = db.scalars(statement).all()

        return [
            {
                "id": site.id,
                "url": site.url,
            }
            for site in sites
        ]


async def check_site(session, site, semaphore):
    """Check one site and return its monitoring result."""

    async with semaphore:
        started_at = time.monotonic()

        result = {
            "site_id": site["id"],
            "url": site["url"],
            "status": "down",
            "status_code": None,
            "response_time_ms": None,
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "error": None,
        }

        try:
            async with session.get(
                site["url"],
                allow_redirects=False,
            ) as response:

                result["status_code"] = response.status

                result["status"] = (
                    "up"
                    if 200 <= response.status < 400
                    else "down"
                )

        except asyncio.TimeoutError:
            result["error"] = "Request timed out"

        except aiohttp.ClientError as error:
            result["error"] = str(error)

        except OSError as error:
            result["error"] = str(error)

        except Exception:
            logger.exception(
                "Unexpected error checking %s",
                site["url"],
            )
            result["error"] = "Unexpected monitoring error"

        result["response_time_ms"] = round(
            (time.monotonic() - started_at) * 1000,
            2,
        )

        if result["error"]:
            logger.warning(
                "Site %s is DOWN: %s",
                site["url"],
                result["error"],
            )
        else:
            logger.info(
                "Site %s: %s (HTTP %s, %.2f ms)",
                site["url"],
                result["status"],
                result["status_code"],
                result["response_time_ms"],
            )

        return result


async def check_sites(sites):
    """Check all sites with limited concurrency."""

    semaphore = asyncio.Semaphore(MAX_CONCURRENT_CHECKS)

    timeout = aiohttp.ClientTimeout(
        total=REQUEST_TIMEOUT,
    )

    connector = aiohttp.TCPConnector(
        resolver=PublicDNSResolver(),
        use_dns_cache=False,
    )

    headers = {
        "User-Agent": USER_AGENT,
    }

    async with aiohttp.ClientSession(
        timeout=timeout,
        connector=connector,
        headers=headers,
        trust_env=False,
    ) as session:

        tasks = [
            check_site(session, site, semaphore)
            for site in sites
        ]

        return await asyncio.gather(*tasks)


def save_results(redis_client, results):
    """Save monitoring results in Redis with TTL."""

    for result in results:
        key = f"site:{result['site_id']}:status"

        redis_client.setex(
            key,
            RESULT_TTL,
            json.dumps(result),
        )


def run_cycle(redis_client):
    """Execute one complete monitoring cycle."""

    sites = get_sites()

    if not sites:
        logger.info("No sites to monitor")
        return

    logger.info("Starting monitoring cycle: %s sites", len(sites))

    results = asyncio.run(check_sites(sites))

    save_results(redis_client, results)

    logger.info(
        "Monitoring cycle completed: %s sites checked",
        len(results),
    )


def main():
    logger.info("Starting Site Monitor Worker")

    redis_client = redis.Redis.from_url(
        REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
    )

    while True:
        try:
            redis_client.ping()

            run_cycle(redis_client)

        except Exception:
            logger.exception("Monitoring cycle failed")

        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
