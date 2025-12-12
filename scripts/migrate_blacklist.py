
# """
# Database migration script to add new columns to blacklisted_items table
# Run this script to update your database schema for sticker pack support
# """

# # Ensure src imports work regardless of run location
# import sys
# import os
# sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# import asyncio
# from sqlalchemy import text
# from src.services.database import AsyncSessionLocal, engine

# async def migrate():
#     """Add new columns to blacklisted_items table"""
    
#     migrations = [
#         "ALTER TABLE blacklisted_items ADD COLUMN IF NOT EXISTS file_id VARCHAR;",
#         "ALTER TABLE blacklisted_items ADD COLUMN IF NOT EXISTS pack_name VARCHAR;",
#         "ALTER TABLE blacklisted_items ADD COLUMN IF NOT EXISTS pack_id VARCHAR;",
#     ]
    
#     async with AsyncSessionLocal() as session:
#         for migration in migrations:
#             try:
#                 await session.execute(text(migration))
#                 print(f"✅ Executed: {migration}")
#             except Exception as e:
#                 print(f"⚠️  Migration may have already been applied or error: {e}")
        
#         await session.commit()
#         print("\n✅ Migration completed successfully!")

# if __name__ == "__main__":
#     print("🔄 Running blacklist migration...")
#     asyncio.run(migrate())

#     # --- Fix missing columns/tables for main bot ---
#     from sqlalchemy import text
#     async def fix_main_schema():
#         print("🔄 Running main schema migration...")
#         migrations = [
#             # Add missing columns to groups table
#             "ALTER TABLE groups ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT NOW();",
#             "ALTER TABLE groups ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP DEFAULT NOW();",
#             # Create logs table if not exists
#             "CREATE TABLE IF NOT EXISTS logs (id SERIAL PRIMARY KEY, group_id INTEGER NOT NULL, admin_id INTEGER, user_id INTEGER, action VARCHAR(64), reason TEXT, duration INTEGER, timestamp TIMESTAMP DEFAULT NOW());"
#         ]
#         async with AsyncSessionLocal() as session:
#             for migration in migrations:
#                 try:
#                     await session.execute(text(migration))
#                     print(f"✅ Executed: {migration}")
#                 except Exception as e:
#                     print(f"⚠️  Migration may have already been applied or error: {e}")
#             await session.commit()
#         print("✅ Main schema migration completed!")

#     asyncio.run(fix_main_schema())
