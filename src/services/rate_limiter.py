# src/services/rate_limiter.py
import asyncio
import time
from typing import Dict, Optional
from src.config.settings import settings
import logging

logger = logging.getLogger("guardian_bot")

class RateLimiter:
    """Advanced rate limiting with sliding window algorithm and distributed support"""
    
    def __init__(self):
        self.local_counters: Dict[int, Dict[float, int]] = {}  # user_id -> {timestamp: count}
        self.window_size = settings.RATE_LIMIT_WINDOW
        self.max_requests = settings.RATE_LIMIT_MAX_REQUESTS
        self._lock = asyncio.Lock()
    
    async def is_rate_limited(self, user_id: int) -> bool:
        """Check if user is rate limited"""
        if not user_id:
            return False
        
        current_time = time.time()
        window_start = current_time - self.window_size
        
        async with self._lock:
            if user_id not in self.local_counters:
                self.local_counters[user_id] = {}
            
            # Clean old entries
            self.local_counters[user_id] = {
                timestamp: count for timestamp, count in self.local_counters[user_id].items()
                if timestamp >= window_start
            }
            
            # Count requests in current window
            request_count = sum(self.local_counters[user_id].values())
            
            if request_count >= self.max_requests:
                logger.debug(f"[bold yellow]⚠️ User {user_id} rate limited[/]", extra={"markup": True})
                return True
            
            # Add current request
            self.local_counters[user_id][current_time] = self.local_counters[user_id].get(current_time, 0) + 1
            
            return False
    
    async def reset_user(self, user_id: int):
        """Reset rate limit counter for a user"""
        async with self._lock:
            if user_id in self.local_counters:
                del self.local_counters[user_id]
                logger.debug(f"[bold blue]🔄 Rate limit reset for user {user_id}[/]", extra={"markup": True})