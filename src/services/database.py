# src/services/database.py

# ============ GROUP AUTO-CREATION ============

# async def create_group_if_missing(group_id: int, group_name: str = "Unknown Group") -> bool:
#     """Ensure a group exists in the DB, create if missing."""
#     if _db is None:
#         return False
#     try:
#         doc = await _db.groups.find_one({"group_id": group_id})
#         if not doc:
#             config = GroupConfig(group_id=group_id, group_name=group_name)
#             await _db.groups.insert_one(config.model_dump())
#             logger.info(f"Created new group entry: {group_id} - {group_name}")
#         return True
#     except Exception as e:
#         logger.error(f"Error creating group if missing: {e}")
#         return False
# """
# Async MongoDB database layer using Motor driver.
# Replaces SQLAlchemy with pure async MongoDB operations.
# """




import logging
from typing import Optional, List, Dict, Any
from datetime import datetime
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING
from src.config.settings import settings
from src.models.group import (
    GroupConfig, MemberSchema, BanSchema, WarningSchema, 
    RuleSchema, ChatMessageSchema, BlacklistedItemSchema, LogSchema
)

logger = logging.getLogger(__name__)

# Global MongoDB connection
_db: Optional[AsyncIOMotorDatabase] = None


# async def init_db() -> None:
#     """Initialize MongoDB connection and create indexes."""
#     global _db
#     try:
#         client = AsyncIOMotorClient(settings.MONGODB_URL)
#         _db = client.botdb
#         await _db.command("ping")
#         logger.info("✓ MongoDB connected successfully")
#         await create_indexes()
#     except Exception as e:
#         logger.error(f"✗ MongoDB connection failed: {e}")
#         raise

async def init_db() -> None:
    """Initialize MongoDB connection and create indexes."""
    global _db
    logger.info(f"🔍 Attempting to connect to MongoDB at {settings.MONGODB_URL}")
    try:
        client = AsyncIOMotorClient(settings.MONGODB_URL)
        _db = client.botdb
        result = await _db.command("ping")
        logger.info(f"✓ MongoDB connected successfully: {result}")
        await create_indexes()
    except Exception as e:
        logger.error(f"✗ MongoDB connection failed: {e}", exc_info=True)
        raise

# src/services/database.py

async def create_group_if_missing(group_id: int, group_name: str = "Unknown Group") -> Optional[Dict[str, Any]]:
    """Ensure a group exists in the DB, create if missing. Returns group dict."""
    global _db
    if _db is None:
        logger.error("MongoDB connection is not initialized")
        return None
    try:
        doc = await _db.groups.find_one({"group_id": group_id})
        if doc:
            # Return the existing document as a dictionary
            return dict(doc)  # ✅ Fixed: return the existing document
        
        # Create new config
        config = GroupConfig(group_id=group_id, group_name=group_name)
        config_dict = config.model_dump()
        await _db.groups.insert_one(config_dict)
        logger.info(f"✅ Created new group: {group_id} - {group_name}")
        return config_dict
    except Exception as e:
        logger.error(f"❌ Failed to create group {group_id}: {e}", exc_info=True)
        return None
    

async def close_db() -> None:
    """Close MongoDB connection."""
    global _db
    if _db:
        _db.client.close()
        logger.info("✓ MongoDB connection closed")


async def create_indexes() -> None:
    """Create all necessary indexes."""
    if _db is None:
        return
    
    try:
        # Groups collection indexes
        groups_col = _db.groups
        await groups_col.create_index([("group_id", ASCENDING)], unique=True)
        
        # Members collection indexes
        members_col = _db.members
        await members_col.create_index([("group_id", ASCENDING), ("status", ASCENDING)])
        await members_col.create_index([("group_id", ASCENDING), ("is_whitelisted", ASCENDING)])
        
        # Bans collection indexes
        bans_col = _db.bans
        await bans_col.create_index([("group_id", ASCENDING), ("user_id", ASCENDING)], unique=True)
        
        # Warnings collection indexes
        warnings_col = _db.warnings
        await warnings_col.create_index([("group_id", ASCENDING), ("user_id", ASCENDING)])
        
        # Logs collection indexes
        logs_col = _db.logs
        await logs_col.create_index([("admin_id", ASCENDING)])
        await logs_col.create_index([("action", ASCENDING), ("timestamp", DESCENDING)])
        
        logger.info("✓ All MongoDB indexes created including admin status index")
    except Exception as e:
        logger.error(f"✗ Index creation failed: {e}", exc_info=True)


# Add this function to get admin activity
async def get_admin_activity(group_id: int, limit: int = 50) -> List[Dict[str, Any]]:
    """Get recent admin activity for the dashboard"""
    if _db is None:
        return []
    try:
        cursor = _db.logs.find({"group_id": group_id}).sort("timestamp", DESCENDING).limit(limit)
        return await cursor.to_list(length=limit)
    except Exception as e:
        logger.error(f"Error getting admin activity: {e}")
        return []



async def health_check() -> bool:
    """Check MongoDB connection health."""
    try:
        if _db:
            await _db.command("ping")
            return True
    except Exception as e:
        logger.error(f"✗ Health check failed: {e}")
    return False


# ============ GROUP CONFIG OPERATIONS ============

async def get_group_config(group_id: int) -> Optional[Dict[str, Any]]:
    """Get group configuration."""
    if _db is None:
        return None
    try:
        doc = await _db.groups.find_one({"group_id": group_id})
        return doc
    except Exception as e:
        logger.error(f"Error getting group config: {e}")
        return None


async def update_group_config(group_id: int, config: GroupConfig) -> bool:
    """Create or update group configuration."""
    if _db is None:
        return False
    try:
        config.updated_at = datetime.utcnow()
        result = await _db.groups.update_one(
            {"group_id": group_id},
            {"$set": config.model_dump()},
            upsert=True
        )
        return result.modified_count > 0 or result.upserted_id is not None
    except Exception as e:
        logger.error(f"Error updating group config: {e}")
        return False


async def update_welcome(group_id: int, welcome_msg: str) -> bool:
    """Update welcome message for a group."""
    if _db is None:
        return False
    try:
        result = await _db.groups.update_one(
            {"group_id": group_id},
            {"$set": {"welcome_msg": welcome_msg, "updated_at": datetime.utcnow()}},
            upsert=True
        )
        return result.modified_count > 0 or result.upserted_id is not None
    except Exception as e:
        logger.error(f"Error updating welcome: {e}")
        return False

# In src/services/database.py
async def get_welcome(group_id: int) -> Optional[str]:
    """Get welcome message for a group."""
    if _db is None:
        return None
    try:
        group = await _db.groups.find_one({"group_id": group_id})
        if group:
            return group.get("welcome_msg")
        return None
    except Exception as e:
        logger.error(f"Error getting welcome message: {e}")
        return None


# ============ MEMBER OPERATIONS ============

async def get_members(group_id: int) -> List[Dict[str, Any]]:
    """Get all members of a group."""
    if _db is None:
        return []
    try:
        cursor = _db.members.find({"group_id": group_id})
        return await cursor.to_list(length=10000)
    except Exception as e:
        logger.error(f"Error getting members: {e}")
        return []


async def get_member(group_id: int, user_id: int) -> Optional[Dict[str, Any]]:
    if _db is None:
        return None
    try:
        return await _db.members.find_one({"group_id": group_id, "user_id": user_id})
    except Exception as e:
        logger.error(f"Error getting member: {e}")
        return None


async def add_or_update_member(group_id: int, member: MemberSchema) -> bool:
    """Add or update a group member."""
    if _db is None:
        return False
    try:
        member_data = member.model_dump()
        member_data["group_id"] = group_id
        result = await _db.members.update_one(
            {"group_id": group_id, "user_id": member.user_id},
            {"$set": member_data},
            upsert=True
        )
        return result.modified_count > 0 or result.upserted_id is not None
    except Exception as e:
        logger.error(f"Error adding/updating member: {e}")
        return False


# ============ BAN OPERATIONS ============

async def get_bans(group_id: int) -> List[Dict[str, Any]]:
    """Get all bans in a group."""
    if _db is None:
        return []
    try:
        cursor = _db.bans.find({"group_id": group_id})
        return await cursor.to_list(length=10000)
    except Exception as e:
        logger.error(f"Error getting bans: {e}")
        return []


async def add_ban(group_id: int, ban: BanSchema) -> bool:
    """Add a ban to a group."""
    if _db is None:
        return False
    try:
        ban_data = ban.model_dump()
        ban_data["group_id"] = group_id
        result = await _db.bans.update_one(
            {"group_id": group_id, "user_id": ban.user_id},
            {"$set": ban_data},
            upsert=True
        )
        return result.modified_count > 0 or result.upserted_id is not None
    except Exception as e:
        logger.error(f"Error adding ban: {e}")
        return False


async def remove_ban(group_id: int, user_id: int) -> bool:
    """Remove a ban from a user."""
    if _db is None:
        return False
    try:
        result = await _db.bans.delete_one({"group_id": group_id, "user_id": user_id})
        return result.deleted_count > 0
    except Exception as e:
        logger.error(f"Error removing ban: {e}")
        return False


# ============ WARNING OPERATIONS ============

async def add_warning(group_id: int, warning: WarningSchema) -> bool:
    """Add a warning to a user."""
    if _db is None:
        return False
    try:
        warning_data = warning.model_dump()
        warning_data["group_id"] = group_id
        result = await _db.warnings.insert_one(warning_data)
        return result.inserted_id is not None
    except Exception as e:
        logger.error(f"Error adding warning: {e}")
        return False


async def get_warning_count(group_id: int, user_id: int) -> int:
    """Get warning count for a user."""
    if _db is None:
        return 0
    try:
        count = await _db.warnings.count_documents({"group_id": group_id, "user_id": user_id})
        return count
    except Exception as e:
        logger.error(f"Error getting warning count: {e}")
        return 0
    

async def get_warnings(group_id: int, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    if _db is None:
        return []
    try:
        query = {"group_id": group_id}
        if user_id is not None:
            query["user_id"] = user_id
        cursor = _db.warnings.find(query).sort("created_at", -1)
        return await cursor.to_list(length=1000)
    except Exception as e:
        logger.error(f"Error fetching warnings: {e}")
        return []


async def remove_warnings(group_id: int, user_id: int) -> bool:
    """Remove all warnings for a user."""
    if _db is None:
        return False
    try:
        result = await _db.warnings.delete_many({"group_id": group_id, "user_id": user_id})
        return result.deleted_count > 0
    except Exception as e:
        logger.error(f"Error removing warnings: {e}")
        return False


# Add this to src/services/database.py
async def get_user_restrictions(group_id: int, user_id: int) -> Optional[Dict[str, Any]]:
    """Get restrictions for a specific user"""
    if _db is None:
        return None
    try:
        member = await _db.members.find_one({"group_id": group_id, "user_id": user_id})
        if member:
            return {
                "restricted_features": member.get("restricted_features", []),
                "restriction_reason": member.get("restriction_reason"),
                "restriction_set_by": member.get("restriction_set_by"),
                "restriction_set_at": member.get("restriction_set_at")
            }
        return None
    except Exception as e:
        logger.error(f"Error getting user restrictions: {e}")
        return None

async def get_restricted_users(group_id: int) -> List[Dict[str, Any]]:
    """Get all users with restrictions in a group"""
    if _db is None:
        return []
    try:
        cursor = _db.members.find({
            "group_id": group_id,
            "restricted_features": {"$exists": True, "$ne": []}
        })
        return await cursor.to_list(length=1000)
    except Exception as e:
        logger.error(f"Error getting restricted users: {e}")
        return []


# ============ LOGGING OPERATIONS ============


# Add this function to handle logging properly
async def add_log(group_id: int, log_data: dict) -> bool:
    """Add a log entry to the database"""
    if _db is None:
        return False
    try:
        # Ensure required fields exist
        if "timestamp" not in log_data:
            log_data["timestamp"] = datetime.utcnow()
        
        # Add group_id to log data
        log_data["group_id"] = group_id
        
        # Insert into logs collection
        result = await _db.logs.insert_one(log_data)
        
        if result.inserted_id:
            logger.debug(f"Successfully logged action {log_data.get('action', 'unknown')} for group {group_id}")
            return True
        else:
            logger.warning(f"Failed to insert log entry for group {group_id}")
            return False
    except Exception as e:
        logger.error(f"Error adding log entry: {e}", exc_info=True)
        return False

# Add this function to get admin members with more details
async def get_admin_members(group_id: int) -> List[Dict[str, Any]]:
    """Get all admin members in a group"""
    if _db is None:
        return []
    try:
        cursor = _db.members.find({
            "group_id": group_id,
            "status": "admin"
        }).sort("last_active", DESCENDING)
        
        admins = await cursor.to_list(length=100)
        return admins
    except Exception as e:
        logger.error(f"Error getting admin members: {e}", exc_info=True)
        return []
    

async def log_action(group_id: int, log: LogSchema) -> bool:
    """Log a moderation action."""
    if _db is None:
        return False
    try:
        log_data = log.model_dump()
        log_data["group_id"] = group_id
        result = await _db.logs.insert_one(log_data)
        return result.inserted_id is not None
    except Exception as e:
        logger.error(f"Error logging action: {e}")
        return False
    



async def get_logs(group_id: int, limit: int = 100) -> List[Dict[str, Any]]:
    """Get recent moderation logs."""
    if _db is None:
        return []
    try:
        cursor = _db.logs.find({"group_id": group_id}).sort("timestamp", DESCENDING).limit(limit)
        return await cursor.to_list(length=limit)
    except Exception as e:
        logger.error(f"Error getting logs: {e}")
        return []


# ============ RULES OPERATIONS ============

async def add_rule(group_id: int, rule: RuleSchema) -> bool:
    """Add a rule to a group."""
    if _db is None:
        return False
    try:
        rule_data = rule.model_dump()
        rule_data["group_id"] = group_id
        result = await _db.rules.insert_one(rule_data)
        return result.inserted_id is not None
    except Exception as e:
        logger.error(f"Error adding rule: {e}")
        return False


async def get_rules(group_id: int) -> List[Dict[str, Any]]:
    """Get all rules for a group."""
    if _db is None:
        return []
    try:
        cursor = _db.rules.find({"group_id": group_id}).sort("position", ASCENDING)
        return await cursor.to_list(length=1000)
    except Exception as e:
        logger.error(f"Error getting rules: {e}")
        return []


# ============ CHAT MESSAGE OPERATIONS ============

async def add_chat_message(group_id: int, message: ChatMessageSchema) -> bool:
    """Archive a chat message."""
    if _db is None:
        return False
    try:
        msg_data = message.model_dump()
        msg_data["group_id"] = group_id
        result = await _db.chat_history.insert_one(msg_data)
        return result.inserted_id is not None
    except Exception as e:
        logger.error(f"Error adding chat message: {e}")
        return False


async def get_chat_history(group_id: int, limit: int = 100) -> List[Dict[str, Any]]:
    """Get recent chat history."""
    if _db is None:
        return []
    try:
        cursor = _db.chat_history.find({"group_id": group_id}).sort("created_at", DESCENDING).limit(limit)
        return await cursor.to_list(length=limit)
    except Exception as e:
        logger.error(f"Error getting chat history: {e}")
        return []


# ============ BLACKLIST OPERATIONS ============

async def add_to_blacklist(group_id: int, item: BlacklistedItemSchema) -> bool:
    """Add sticker/GIF to blacklist."""
    if _db is None:
        return False
    try:
        item_data = item.model_dump()
        item_data["group_id"] = group_id
        result = await _db.blacklist.update_one(
            {"group_id": group_id, "file_unique_id": item.file_unique_id},
            {"$set": item_data},
            upsert=True
        )
        return result.modified_count > 0 or result.upserted_id is not None
    except Exception as e:
        logger.error(f"Error adding to blacklist: {e}")
        return False


async def get_blacklist(group_id: int) -> List[Dict[str, Any]]:
    """Get blacklist for a group."""
    if _db is None:
        return []
    try:
        cursor = _db.blacklist.find({"group_id": group_id})
        return await cursor.to_list(length=10000)
    except Exception as e:
        logger.error(f"Error getting blacklist: {e}")
        return []


# async def remove_from_blacklist(group_id: int, file_unique_id: str) -> bool:
#     """Remove item from blacklist."""
#     if _db is None:
#         return False
#     try:
#         result = await _db.blacklist.delete_one({"group_id": group_id, "file_unique_id": file_unique_id})
#         return result.deleted_count > 0
#     except Exception as e:
#         logger.error(f"Error removing from blacklist: {e}")
#         return False

async def remove_from_blacklist(group_id: int, file_unique_id: str) -> bool:
    if _db is None:
        return False
    try:
        result = await _db.blacklist.delete_one({"group_id": group_id, "file_unique_id": file_unique_id})
        return result.deleted_count > 0
    except Exception as e:
        logger.error(f"Error removing from blacklist: {e}")
        return False
    


#################### In Future Implementations ####################

# async def backfill_admin_data(group_id: int, bot: Bot):
#     """Backfill admin data for existing groups"""
#     try:
#         # Get chat administrators
#         chat = await bot.get_chat(group_id)
#         admins = await chat.get_administrators()
        
#         for admin in admins:
#             member = MemberSchema(
#                 user_id=admin.user.id,
#                 full_name=admin.user.full_name or admin.user.first_name,
#                 username=admin.user.username or "",
#                 status="admin",
#                 is_whitelisted=True
#             )
#             await add_or_update_member(group_id, member)
            
#         logger.info(f"✅ Backfilled admin data for group {group_id}")
#         return True
#     except Exception as e:
#         logger.error(f"❌ Failed to backfill admin data: {e}")
#         return False