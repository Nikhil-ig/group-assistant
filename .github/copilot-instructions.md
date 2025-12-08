-- Add missing columns to groups table
ALTER TABLE groups
ADD COLUMN created_at TIMESTAMP DEFAULT NOW(),
ADD COLUMN updated_at TIMESTAMP DEFAULT NOW();

-- Create logs table if missing
CREATE TABLE logs (
    id SERIAL PRIMARY KEY,
    group_id INTEGER NOT NULL,
    admin_id INTEGER,
    user_id INTEGER,
    action VARCHAR(64),
    reason TEXT,
    duration INTEGER,
    timestamp TIMESTAMP DEFAULT NOW()
);# Copilot Instructions for AI Coding Agents

## Project Overview
This is a production-grade Telegram bot with a FastAPI-powered web dashboard, built using Python 3.11+, Aiogram 3, SQLAlchemy (async), and PostgreSQL. The bot and dashboard are fully async, containerized with Docker Compose, and support live configuration reloads.

## Architecture & Key Components
- **src/bot/**: Telegram bot entrypoint and orchestration
- **src/web/**: FastAPI app, REST API, and static dashboard (React/Vite in `dashboard/`)
- **src/services/**: Business logic, DB access, moderation, metrics
- **src/models/**: SQLAlchemy models for DB tables
- **src/handlers/**: Command/event handlers (admin, payment, simulation)
- **src/config/**: Settings, hot reload, environment management
- **infra/docker/**: Docker Compose for Redis/PostgreSQL

## Developer Workflows
- **Start infrastructure**: `docker compose -f infra/docker/docker-compose.yml up -d`
- **Run bot**: `python -m src.bot.main`
- **Run web dashboard**: `uvicorn src.web.api:app --reload --port 8001`
- **Access dashboard**: [http://localhost:8001](http://localhost:8001)
- **API base URL**: `/api/` (see README for endpoints)

## Conventions & Patterns
- **Async everywhere**: All DB, bot, and API logic is async. Use `async def` and `await` for I/O.
- **Settings hot reload**: Config changes in `src/config/settings.py` are detected and applied live.
- **Error handling**: Log errors with clear messages; see `src/web/api.py` for patterns.
- **Group IDs**: Telegram group IDs are negative integers (e.g., `-100123456789`).
- **Bot commands**: Handlers in `src/handlers/` follow Aiogram's dispatcher pattern.
- **Database**: Models in `src/models/`, migrations managed externally (not in repo).
- **Static files**: Served from `src/web/static/` for dashboard frontend.

## Integration Points
- **Telegram**: Aiogram 3 for bot logic, commands, and message handling
- **Web dashboard**: React/Vite frontend in `dashboard/`, served via FastAPI static mount
- **Database**: PostgreSQL via SQLAlchemy async models
- **Redis**: Used for caching and rate limiting

## Examples
- **Add a bot command**: Create handler in `src/handlers/commands.py`, register with dispatcher
- **Add API endpoint**: Implement in `src/web/api.py`, use async SQLAlchemy for DB access
- **Update dashboard UI**: Edit React components in `dashboard/src/components/`

## Troubleshooting
- **DB errors**: Check if columns/tables exist in DB; migrations are manual/outside repo
- **Bot not responding**: Check logs, ensure single instance, verify `.env` and Docker
- **Static files 404**: Confirm files exist in `src/web/static/`

## References
- See `README.md` for setup, commands, and API usage
- See `src/config/settings.py` for config patterns
- See `src/models/` for DB schema

---
Edit this file to keep agent instructions up to date with project changes.
