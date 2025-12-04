import hmac
import hashlib
from typing import Dict, Any
from src.config.settings import settings

def validate_telegram_hash(data: Dict[str, Any]) -> bool:
    """Verify Telegram login widget data"""
    if not settings.BOT_TOKEN:
        return False
        
    data = data.copy()
    check_hash = data.pop("hash", "")
    if not check_hash:
        return False
        
    data_check = "\n".join(f"{k}={v}" for k,v in sorted(data.items()))
    secret_key = hashlib.sha256(settings.BOT_TOKEN.encode()).digest()
    
    calculated_hash = hmac.new(
        secret_key, 
        data_check.encode(), 
        hashlib.sha256
    ).hexdigest()
    
    return hmac.compare_digest(check_hash, calculated_hash)
