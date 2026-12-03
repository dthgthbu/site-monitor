# AGENTS.md

## Project overview

Site Monitor is a website availability monitoring service built with
Python 3.12+, FastAPI, PostgreSQL and Redis.

## Project structure

- app/sites/ - adding, storing and retrieving monitored websites.
- app/normalization/ - URL validation and normalization.
- app/monitoring/ - background worker and Redis status storage.
- app/web/ - HTML interface and static files.
- app/core/ - application configuration and infrastructure connections.
- app/main.py - FastAPI application entry point.
- tests/ - tests organized by application feature.
- migrations/ - database migrations.

## Architecture rules

- Organize code by features, not by technical layers.
- Keep module responsibilities separate.
- Dependencies must flow in one direction.
- The web interface and API must read monitoring statuses only from Redis.
- Only the background worker may send HTTP requests to monitored websites.
- Adding or viewing a website must never trigger an HTTP request to that website.
- The worker must check each unique normalized URL only once per cycle.

## Development rules

- Use Python 3.11+.
- Use type hints where practical.
- Keep functions small and focused.
- Read configuration from environment variables.
- Never commit secrets or .env files.
- Do not introduce unnecessary dependencies.
- Add or update tests when changing functionality.
- Do not modify unrelated modules.

## Testing

Run all tests:

    pytest -v

Run the application:

    docker compose up --build

Check application health:

    curl http://localhost:8000/health

## Important restrictions

- Never make external website requests from API handlers.
- Never read monitoring statuses from PostgreSQL.
- Never expose internal network resources through URL monitoring.
- Never commit passwords, tokens or other secrets.
- Do not bypass tests or CI requirements.
