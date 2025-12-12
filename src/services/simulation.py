# src/services/simulation.py

from typing import List, Dict, Any
from datetime import datetime, timedelta
from pydantic import BaseModel

# from src.models.group import GroupConfig
from src.models.pydantic_models import GroupConfig

from src.services.moderation import ModerationEngine
from src.services.database import get_chat_history, get_group_config

class SimulatedAction(BaseModel):
    user_id: int
    message_id: int
    action: str
    reason: str
    timestamp: datetime

class SimulationReport(BaseModel):
    rule_type: str
    params: List[str]
    total_messages: int
    actions: List[SimulatedAction]
    affected_users: Dict[int, int]
    risk_level: str  # LOW, MEDIUM, HIGH

class SimulationEngine:
    def __init__(self, moderation_engine: ModerationEngine, db_session):
        self.moderation_engine = moderation_engine
        self.db = db_session

    async def run(
        self,
        group_id: int,
        rule_type: str,
        params: List[str],
        hours_back: int = 24
    ) -> SimulationReport:
        # Get historical messages
        since = datetime.utcnow() - timedelta(hours=hours_back)
        messages = await get_chat_history(group_id, limit=100)
        
        if not messages:
            # For demo purposes, if no messages, we can't simulate much.
            # In a real app we might want to return an empty report or mock data.
            pass

        # Create test config
        base_config = await get_group_config(group_id)
        test_config = base_config.model_copy(deep=True)
        
        # Apply rule changes
        if rule_type == "anti_spam":
            test_config.anti_spam.threshold = int(params[0])
            test_config.anti_spam.window_sec = int(params[1])
        
        # Execute dry-run
        actions = []
        affected_users = {}
        
        for msg in messages:
            if msg.from_user.id in test_config.admins:
                continue
                
            action = await self.moderation_engine.check_message(
                msg, test_config, dry_run=True
            )
            
            if action:
                actions.append(SimulatedAction(
                    user_id=msg.from_user.id,
                    message_id=msg.message_id,
                    action=action.type,
                    reason=action.reason,
                    timestamp=msg.date
                ))
                affected_users[msg.from_user.id] = affected_users.get(msg.from_user.id, 0) + 1
        
        # Calculate risk
        risk_level = "LOW"
        if len(actions) > len(messages) * 0.2:
            risk_level = "HIGH"
        elif len(actions) > len(messages) * 0.05:
            risk_level = "MEDIUM"
        
        return SimulationReport(
            rule_type=rule_type,
            params=params,
            total_messages=len(messages),
            actions=actions,
            affected_users=affected_users,
            risk_level=risk_level
        )