# src/services/metrics.py
import asyncio
import time
from typing import Dict, Any
from prometheus_client import Counter, Histogram, Gauge
import logging
from src.config.settings import settings

logger = logging.getLogger("guardian_bot")

class MetricsCollector:
    """Advanced metrics collection and reporting"""
    
    def __init__(self):
        self.request_count = Counter('telegram_bot_requests_total', 'Total Bot Requests', ['command', 'group_id'])
        self.request_duration = Histogram('telegram_bot_request_duration_seconds', 'Request Duration')
        self.active_users = Gauge('telegram_bot_active_users', 'Number of Active Users', ['group_id'])
        self.bot_uptime = Gauge('telegram_bot_uptime_seconds', 'Bot Uptime in Seconds')
        self.database_query_time = Histogram('telegram_bot_db_query_duration_seconds', 'Database Query Duration', ['query_type'])
        self.cache_hit_ratio = Gauge('telegram_bot_cache_hit_ratio', 'Cache Hit Ratio', ['cache_type'])
        self.moderation_actions = Counter('telegram_bot_moderation_actions_total', 'Total Moderation Actions', ['action', 'group_id'])
        
        self.start_time = time.time()
        self.bot_uptime.set(0)
    
    async def collect_metrics(self):
        """Background task to collect and report metrics"""
        try:
            logger.info("[bold green]📊 Starting metrics collection[/]", extra={"markup": True})
            
            while True:
                # Update uptime
                self.bot_uptime.set(time.time() - self.start_time)
                
                # Collect additional metrics every 30 seconds
                await asyncio.sleep(30)
                
        except asyncio.CancelledError:
            logger.info("[bold blue]ℹ️ Metrics collection stopped[/]", extra={"markup": True})
        except Exception as e:
            logger.error(
                f"[bold red]❌ Error in metrics collection[/]: {str(e)}",
                exc_info=True,
                extra={"markup": True}
            )
    
    def track_command(self, command: str, group_id: int, duration: float):
        """Track command execution metrics"""
        self.request_count.labels(command=command, group_id=str(group_id)).inc()
        self.request_duration.observe(duration)
    
    def track_moderation_action(self, action: str, group_id: int):
        """Track moderation action metrics"""
        self.moderation_actions.labels(action=action, group_id=str(group_id)).inc()
    
    def track_database_query(self, query_type: str, duration: float):
        """Track database query metrics"""
        self.database_query_time.labels(query_type=query_type).observe(duration)
    
    def track_cache_hit(self, cache_type: str, hit: bool):
        """Track cache hit/miss metrics"""
        # This is a simplified implementation - in production you'd track hit ratio over time
        pass