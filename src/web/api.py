from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from src.web.auth import validate_telegram_hash
from src.web.websockets import router as ws_router

app = FastAPI()
app.include_router(ws_router)

class TelegramAuthData(BaseModel):
    id: int
    first_name: str
    username: str = ""
    photo_url: str = ""
    auth_date: int
    hash: str

@app.post("/auth/telegram")
async def telegram_auth(data: TelegramAuthData):
    if not validate_telegram_hash(data.model_dump()):
        raise HTTPException(status_code=401, detail="Invalid auth data")
    
    # Generate JWT token here (omitted for brevity)
    return {"token": "mock-jwt-token", "user": data}

@app.get("/health")
async def health_check():
    return {"status": "ok"}
