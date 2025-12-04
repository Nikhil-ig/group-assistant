from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    # Bot
    BOT_TOKEN: str
    
    # Database
    DB_URL: str
    
    # Redis
    REDIS_URL: str
    REDIS_PASSWORD: Optional[str] = None
    REDIS_SSL: bool = False
    
    # Security
    HOTRELOAD_SECRET: str = "default-secret-change-me"
    
    # Payments
    STRIPE_SECRET_KEY: Optional[str] = None
    
    class Config:
        env_file = ".env"
        extra = "ignore"

settings = Settings()
