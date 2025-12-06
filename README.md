# ? Advanced Telegram Bot with Web Admin

A powerful, production-ready Telegram bot featuring a modern Web Dashboard, robust moderation tools, and smart configuration management. Built with Python 3.11, Aiogram 3, FastAPI, and PostgreSQL.

## ? Features

### ? Smart Bot Commands
- **/settings**: Interactive inline menu to configure the bot directly in chat.
- **/simulate <rule> <params>**: Test moderation rules safely before applying them.
- **/ban <user> [reason]**: Ban users with a single command (reply required).
- **/mute <user> [minutes] [reason]**: Temporarily mute users.
- **/info**: View real-time group health statistics.

### ? Web Admin Dashboard
- **Visual Interface**: Manage your bot settings from a beautiful web UI.
- **Group Config**: Edit welcome messages, anti-spam thresholds, and more.
- **Live Updates**: Changes made in the dashboard apply instantly.

### ? Technical Highlights
- **Async Architecture**: Fully asynchronous using `asyncio`, `aiogram`, and `SQLAlchemy`.
- **Dockerized**: Redis and PostgreSQL services managed via Docker Compose.
- **Hot Reloading**: Configuration changes are detected and applied without restarting.
- **Robust Error Handling**: Clear, actionable error messages for database and API issues.

---

## ? Quick Start

### Prerequisites
- Python 3.11+
- Docker & Docker Compose
- A Telegram Bot Token (from [@BotFather](https://t.me/BotFather))

### 1. Clone & Setup
```bash
# Clone the repository
git clone <your-repo-url>
cd main_bot

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment
Create a `.env` file in the root directory:
```dotenv
BOT_TOKEN=123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11
POSTGRES_DB=botdb
POSTGRES_USER=botuser
POSTGRES_PASSWORD=botpass
DB_URL=postgresql+asyncpg://botuser:botpass@localhost:5432/botdb
REDIS_URL=redis://localhost:6379/0
```

### 3. Start Infrastructure
Start Redis and PostgreSQL containers:
```bash
docker compose -f infra/docker/docker-compose.yml up -d
```

### 4. Run the Application
You need two terminal windows:

**Terminal 1: The Bot**
```bash
python -m src.bot.main
```

**Terminal 2: The Web Dashboard**
```bash
uvicorn src.web.api:app --host 0.0.0.0 --port 8001 --reload
```

---

## ? Usage Guide

### Accessing the Dashboard
1. Open your browser to `http://localhost:8001`.
2. Enter your **Group ID** (e.g., `-100123456789`).
   * *Tip: Forward a message from your group to [@JsonDumpBot](https://t.me/JsonDumpBot) to find the ID.*
3. Click **Load Config** to view and edit settings.

### Bot Commands
| Command | Description | Example |
|---------|-------------|---------|
| `/start` | Initialize the bot | `/start` |
| `/settings` | Open config menu | `/settings` |
| `/simulate` | Test rules | `/simulate anti_spam 5 10` |
| `/ban` | Ban a user | Reply with `/ban spammer` |
| `/mute` | Mute a user | Reply with `/mute 60 bad language` |
| `/info` | Group stats | `/info` |

---

## ? API & Postman

You can test the API endpoints using Postman or `curl`.

**Base URL**: `http://localhost:8001`

### 1. Get Group Configuration
*   **Method**: `GET`
*   **URL**: `/api/groups/{group_id}`
*   **Example**: `http://localhost:8001/api/groups/-100123456789`

### 2. Update Welcome Message
*   **Method**: `POST`
*   **URL**: `/api/groups/{group_id}/welcome`
*   **Headers**: `Content-Type: application/json`
*   **Body**:
    ```json
    {
        "welcome_msg": "Hello from Postman! ?"
    }
    ```

---

## ? Troubleshooting

**Database Connection Failed?**
- Ensure Docker containers are running: `docker ps`
- Check `.env` credentials match `docker-compose.yml`.

**"Invalid URL" Error?**
- Telegram buttons cannot link to `localhost`. Use the callback button provided in `/settings` to view the link instead.

**Bot not responding?**
- Check the logs in Terminal 1.
- Ensure you didn't start multiple instances (Conflict Error).

---

## ? Project Structure
```
.
??? infra/              # Docker configuration
??? src/
?   ??? bot/            # Main bot logic
?   ??? config/         # Settings & Hot Reload
?   ??? handlers/       # Command handlers (admin, simulation, etc.)
?   ??? models/         # Database models
?   ??? services/       # Business logic (DB, Moderation)
?   ??? web/            # FastAPI app & Static Dashboard
??? .env                # Secrets
??? requirements.txt    # Python dependencies
```
