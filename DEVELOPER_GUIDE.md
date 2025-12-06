# ? Developer Guide

This guide explains how the project is structured and how to add new features (APIs, Commands, UI).

## ? Project Structure

```
src/
??? bot/
?   ??? main.py           # Entry point for the Telegram Bot
??? config/
?   ??? settings.py       # Loads .env variables
??? handlers/             # Bot command handlers (Add new commands here!)
?   ??? admin.py          # /settings, /ban, /mute
?   ??? simulation.py     # /simulate
??? models/               # Database schemas (SQLAlchemy & Pydantic)
??? services/             # Business logic (Database, Moderation)
??? web/                  # Web Server (FastAPI)
    ??? api.py            # API Endpoints & Static Mount
    ??? static/           # HTML/CSS/JS for the Dashboard
        ??? index.html
```

---

## ? How to Add a New Bot Command

1.  **Create a new handler file** (or use an existing one) in `src/handlers/`.
    *   Example: `src/handlers/my_command.py`
    ```python
    from aiogram import Router
    from aiogram.filters import Command
    from aiogram.types import Message

    router = Router()

    @router.message(Command("hello"))
    async def cmd_hello(msg: Message):
        await msg.reply("Hello World!")
    ```

2.  **Register the router** in `src/bot/main.py`.
    ```python
    from src.handlers import my_command  # Import it

    # ... inside main() ...
    dp.include_router(my_command.router) # Add it
    ```

3.  **Restart the bot**.

---

## ? How to Add a New API Endpoint

1.  **Open `src/web/api.py`**.
2.  **Define your endpoint** using FastAPI decorators.
    ```python
    @app.get("/api/my-endpoint")
    async def my_endpoint():
        return {"message": "Hello from API"}
    ```
3.  **Test it** at `http://localhost:8001/api/my-endpoint`.

---

## ? How to Modify the Web Dashboard

1.  **Edit `src/web/static/index.html`**.
    *   This file contains the HTML, CSS, and JavaScript for the dashboard.
    *   It uses standard `fetch()` calls to talk to the API.

2.  **Refresh your browser**. No server restart needed for HTML changes!

---

## ? Database Changes

1.  **Modify `src/models/`** to add new tables or columns.
2.  **Update `src/services/database.py`** `init_db` function if needed (currently using `create_all` which only creates *new* tables).
    *   *Note: For complex schema changes on existing tables, you should use Alembic migrations (not currently set up).*
