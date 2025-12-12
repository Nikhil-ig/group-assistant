# src/config/settings.py
from pydantic_settings import BaseSettings
from typing import Optional, List
import os
import json
import datetime as time


class Settings(BaseSettings):
    HOTRELOAD_SECRET: str = "default-secret-change-me"
    # Bot configuration
    BOT_TOKEN: str
    BOT_USERNAME: str = "guardian_bot"
    INSTANCE_ID: str = os.getenv("HOSTNAME", "local")
    
    # Database configuration (MongoDB)
    MONGODB_URL: str = os.getenv("MONGODB_URL", "mongodb://localhost:27017/botdb")
    
    # Redis configuration
    REDIS_URL: str
    REDIS_PASSWORD: Optional[str] = None
    REDIS_SSL: bool = False
    REDIS_TIMEOUT: float = 5.0
    
    # Security configuration
    HOTRELOAD_SECRET: str
    API_SECRET_KEY: str = "change-this-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 30
    
    # Rate limiting configuration
    RATE_LIMIT_MAX_REQUESTS: int = 30
    RATE_LIMIT_WINDOW: int = 60  # seconds
    
    # Moderation configuration
    MAX_WARNINGS_BEFORE_BAN: int = 3
    DEFAULT_MUTE_DURATION: int = 60  # minutes
    
    # Web server configuration
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    RELOAD: bool = False
    WORKERS: int = 1
    
    # Metrics configuration
    METRICS_ENABLED: bool = True
    METRICS_PORT: int = 9090
    
    # Logging configuration
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "rich"
    
    # Feature flags
    ENABLE_AI_MODERATION: bool = False
    ENABLE_PREMIUM_FEATURES: bool = False
    ENABLE_PAYMENT_PROCESSING: bool = False  # Add this line
    
    # Payment (add these lines)
    STRIPE_SECRET_KEY: Optional[str] = None  # Add this line
    TELEGRAM_PAYMENTS_TOKEN: Optional[str] = None  # Add this line
    
    # External services
    TELEGRAM_API_URL: str = "https://api.telegram.org"
    SPAM_API_URL: Optional[str] = None
    NSFW_API_URL: Optional[str] = None
    
    # Environment
    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    # import socket
    # INSTANCE_ID = f"{socket.gethostname()}-{int(time.time())}"
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"
        # Add this line to allow defaults to be used when env vars are missing
        env_parse_none_str = "None"
    
    def is_production(self) -> bool:
        """Check if running in production environment"""
        return self.ENVIRONMENT.lower() == "production"
    
    def get_database_config(self) -> dict:
        """Get database configuration as dictionary"""
        return {
            "pool_size": self.DB_POOL_SIZE,
            "max_overflow": self.DB_MAX_OVERFLOW,
            "pool_timeout": self.DB_TIMEOUT,
            "echo": not self.is_production()
        }
    
    def get_redis_config(self) -> dict:
        """Get Redis configuration as dictionary"""
        return {
            "password": self.REDIS_PASSWORD if self.REDIS_PASSWORD else None,
            "ssl": self.REDIS_SSL,
            "timeout": self.REDIS_TIMEOUT
        }

# Load settings
settings = Settings()

# Validate critical settings
if not settings.BOT_TOKEN:
    raise ValueError("BOT_TOKEN is required in environment variables")
if not settings.MONGODB_URL:
    raise ValueError("MONGODB_URL is required in environment variables")
if not settings.REDIS_URL:
    raise ValueError("REDIS_URL is required in environment variables")
if not settings.HOTRELOAD_SECRET:
    raise ValueError("HOTRELOAD_SECRET is required in environment variables")

# Set log level based on environment
import logging
logging.basicConfig(level=getattr(logging, settings.LOG_LEVEL.upper()))