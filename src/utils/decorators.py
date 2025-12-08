# src/utils/decorators.py
import asyncio
import time
import functools
from typing import Any, Callable, Optional, Type
from functools import wraps
import logging

logger = logging.getLogger("guardian_bot")

def async_retry(max_attempts: int = 3, delay: float = 1.0, backoff_factor: float = 2.0):
    """Decorator for retrying async functions with exponential backoff"""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            last_exception = None
            
            for attempt in range(max_attempts):
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    last_exception = e
                    if attempt < max_attempts - 1:
                        wait_time = delay * (backoff_factor ** attempt)
                        logger.warning(
                            f"[bold yellow]⚠️ Retry attempt {attempt + 1}/{max_attempts} for {func.__name__}[/] - "
                            f"waiting {wait_time:.2f}s",
                            extra={"markup": True}
                        )
                        await asyncio.sleep(wait_time)
                    else:
                        logger.error(
                            f"[bold red]❌ Max retries ({max_attempts}) exceeded for {func.__name__}[/]: {str(e)}",
                            exc_info=True,
                            extra={"markup": True}
                        )
            
            raise last_exception
        return wrapper
    return decorator

def circuit_breaker(max_failures: int = 5, reset_timeout: float = 60.0):
    """Decorator implementing circuit breaker pattern"""
    def decorator(func: Callable) -> Callable:
        failure_count = 0
        last_failure_time = 0
        circuit_open = False
        
        @wraps(func)
        async def wrapper(*args, **kwargs):
            nonlocal failure_count, last_failure_time, circuit_open
            
            current_time = time.time()
            
            # Check if circuit should be closed after timeout
            if circuit_open and (current_time - last_failure_time) > reset_timeout:
                logger.warning(f"[bold yellow]⚠️ Circuit breaker resetting for {func.__name__}[/]", extra={"markup": True})
                circuit_open = False
                failure_count = 0
            
            # If circuit is open, fail fast
            if circuit_open:
                raise Exception(f"Circuit breaker is open for {func.__name__}")
            
            try:
                result = await func(*args, **kwargs)
                # Reset failure count on success
                failure_count = 0
                return result
            except Exception as e:
                failure_count += 1
                last_failure_time = current_time
                
                if failure_count >= max_failures:
                    circuit_open = True
                    logger.critical(
                        f"[bold red]🔥 Circuit breaker opened for {func.__name__} after {failure_count} failures[/]",
                        exc_info=True,
                        extra={"markup": True}
                    )
                
                raise
        
        return wrapper
    return decorator

def timing(func: Callable) -> Callable:
    """Decorator to measure function execution time"""
    @wraps(func)
    async def wrapper(*args, **kwargs):
        start_time = time.time()
        try:
            result = await func(*args, **kwargs)
            duration = time.time() - start_time
            logger.debug(
                f"[bold blue]⏱️ {func.__name__}[/] executed in [bold green]{duration:.4f}s[/]",
                extra={"markup": True}
            )
            return result
        except Exception as e:
            duration = time.time() - start_time
            logger.error(
                f"[bold red]❌ {func.__name__}[/] failed after [bold yellow]{duration:.4f}s[/]: {str(e)}",
                exc_info=True,
                extra={"markup": True}
            )
            raise
    return wrapper

def cache_result(ttl: int = 300):
    """Decorator to cache function results"""
    cache = {}
    
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Create cache key from function name and arguments
            key = f"{func.__name__}:{str(args)}:{str(kwargs)}"
            
            # Check cache
            if key in cache:
                cached_result, timestamp = cache[key]
                if time.time() - timestamp < ttl:
                    logger.debug(f"[bold blue]💾 Cache hit for {func.__name__}[/]", extra={"markup": True})
                    return cached_result
            
            # Call function and cache result
            result = await func(*args, **kwargs)
            cache[key] = (result, time.time())
            logger.debug(f"[bold blue]💾 Cached result for {func.__name__}[/]", extra={"markup": True})
            return result
        return wrapper
    return decorator