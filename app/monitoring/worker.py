import asyncio
import logging
import os


logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(message)s",
)

logger = logging.getLogger(__name__)


async def main():
    interval = int(os.getenv("CHECK_INTERVAL_SECONDS", "60"))

    logger.info("Site Monitor worker started")
    logger.info("Check interval: %s seconds", interval)
    logger.info("Monitoring logic will be implemented in a later stage")

    while True:
        await asyncio.sleep(interval)


if __name__ == "__main__":
    asyncio.run(main())

cat > tests/web/test_health.py <<'EOF'
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_check():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
