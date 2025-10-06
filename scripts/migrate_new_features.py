#!/usr/bin/env python3
"""
Database migration script for new features:
1. Private Channels
2. Superadmin Access
3. System Bot
4. Channel-Ticket Linking
5. Multiple Ticket Assignees
"""

import asyncio
import sys
import os
from pathlib import Path

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from prisma import Prisma
from app.core.logging import logger


async def migrate_database():
    """Apply database migrations for new features."""
    db = Prisma()
    
    try:
        await db.connect()
        logger.info("Connected to database")
        
        # 1. Create system bot user if it doesn't exist
        logger.info("Creating system bot user...")
        system_bot = await db.user.find_first(
            where={"isSystemBot": True}
        )
        
        if not system_bot:
            # Check if email already exists
            existing_user = await db.user.find_first(
                where={"email": "system@bajwa.com"}
            )
            
            if existing_user:
                # Update existing user to be system bot
                system_bot = await db.user.update(
                    where={"id": existing_user.id},
                    data={"isSystemBot": True}
                )
                logger.info(f"Updated existing user to system bot: {system_bot.id}")
            else:
                # Create new system bot user
                system_bot = await db.user.create(
                    data={
                        "clerkId": "system_bot",
                        "email": "system@bajwa.com",
                        "username": "system_bot",
                        "fullName": "System Bot",
                        "avatarUrl": None,
                        "isSystemBot": True,
                        "status": "online"
                    }
                )
                logger.info(f"Created system bot user: {system_bot.id}")
        else:
            logger.info(f"System bot user already exists: {system_bot.id}")
        
        # 2. Update existing channels to have isPrivate field (default False)
        logger.info("Updating existing channels with isPrivate field...")
        try:
            # First check if isPrivate column exists
            column_exists = await db.execute_raw("""
                SELECT EXISTS (
                    SELECT FROM information_schema.columns 
                    WHERE table_schema = 'public' 
                    AND table_name = 'channels' 
                    AND column_name = 'isPrivate'
                );
            """)
            
            if column_exists[0][0]:
                channels_updated = await db.channel.update_many(
                    where={"isPrivate": None},  # Update channels where isPrivate is not set
                    data={"isPrivate": False}
                )
                logger.info(f"Updated {channels_updated} channels with isPrivate field")
            else:
                logger.info("isPrivate column doesn't exist yet, skipping update")
        except Exception as e:
            logger.warning(f"Could not update channels with isPrivate field: {e}")
        
        
        
        # 3. Migrate to multiple ticket assignees
        await migrate_multiple_assignees(db)
        
        logger.info("Database migration completed successfully!")
        
    except Exception as e:
        logger.error(f"Migration failed: {str(e)}")
        raise
    finally:
        await db.disconnect()
        logger.info("Disconnected from database")


async def migrate_multiple_assignees(db: Prisma):
    """Migrate from single assignee to multiple assignees."""
    try:
        logger.info("🚀 Starting multiple assignees migration...")
        
        # Check if ticket_assignees table already exists
        logger.info("🔍 Checking if ticket_assignees table exists...")
        try:
            table_exists = await db.execute_raw("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_schema = 'public' 
                    AND table_name = 'ticket_assignees'
                );
            """)
            
            # Handle different result formats
            exists = False
            if isinstance(table_exists, list) and len(table_exists) > 0:
                if isinstance(table_exists[0], dict):
                    exists = table_exists[0].get('exists', False)
                elif isinstance(table_exists[0], (list, tuple)) and len(table_exists[0]) > 0:
                    exists = table_exists[0][0]
                else:
                    exists = bool(table_exists[0])
            
            if exists:
                logger.info("✅ ticket_assignees table already exists, skipping creation")
            else:
                # Create the ticket_assignees table
                logger.info("📋 Creating ticket_assignees table...")
                await db.execute_raw("""
                    CREATE TABLE "ticket_assignees" (
                        "id" TEXT NOT NULL PRIMARY KEY,
                        "ticketId" TEXT NOT NULL,
                        "userId" TEXT NOT NULL,
                        "assignedAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        CONSTRAINT "ticket_assignees_ticketId_fkey" FOREIGN KEY ("ticketId") REFERENCES "tickets"("id") ON DELETE CASCADE ON UPDATE CASCADE,
                        CONSTRAINT "ticket_assignees_userId_fkey" FOREIGN KEY ("userId") REFERENCES "users"("id") ON DELETE CASCADE ON UPDATE CASCADE
                    );
                """)
                
                # Create unique constraint
                logger.info("🔒 Creating unique constraint...")
                await db.execute_raw("""
                    CREATE UNIQUE INDEX "ticket_assignees_ticketId_userId_key" ON "ticket_assignees"("ticketId", "userId");
                """)
        except Exception as e:
            logger.warning(f"Could not check table existence: {e}")
            # Continue with creation attempt
        
        # Check if assignedToId column exists and migrate data
        logger.info("🔍 Checking if assignedToId column exists...")
        try:
            column_exists = await db.execute_raw("""
                SELECT EXISTS (
                    SELECT FROM information_schema.columns 
                    WHERE table_schema = 'public' 
                    AND table_name = 'tickets' 
                    AND column_name = 'assignedToId'
                );
            """)
            
            # Handle different result formats
            exists = False
            if isinstance(column_exists, list) and len(column_exists) > 0:
                if isinstance(column_exists[0], dict):
                    exists = column_exists[0].get('exists', False)
                elif isinstance(column_exists[0], (list, tuple)) and len(column_exists[0]) > 0:
                    exists = column_exists[0][0]
                else:
                    exists = bool(column_exists[0])
            
            if exists:
                logger.info("📦 Migrating existing assignee data...")
                
                # Get all tickets with assignedToId
                tickets_with_assignees = await db.execute_raw("""
                    SELECT id, "assignedToId" FROM tickets 
                    WHERE "assignedToId" IS NOT NULL
                """)
                
                migrated_count = 0
                for ticket in tickets_with_assignees:
                    ticket_id = ticket['id']
                    assigned_to_id = ticket['assignedToId']
                    
                    # Check if this assignment already exists in new table
                    existing = await db.execute_raw("""
                        SELECT id FROM "ticket_assignees" 
                        WHERE "ticketId" = %s AND "userId" = %s
                    """, ticket_id, assigned_to_id)
                    
                    if not existing:
                        # Insert into new table
                        await db.execute_raw("""
                            INSERT INTO "ticket_assignees" ("id", "ticketId", "userId", "assignedAt")
                            VALUES (gen_random_uuid()::text, %s, %s, NOW())
                        """, ticket_id, assigned_to_id)
                        migrated_count += 1
                    else:
                        logger.info(f"Assignment already exists for ticket {ticket_id}, skipping")
                
                logger.info(f"✅ Migrated {migrated_count} ticket assignments")
                
                # Remove the old assignedToId column
                logger.info("🗑️ Removing old assignedToId column...")
                await db.execute_raw("""
                    ALTER TABLE "tickets" DROP COLUMN "assignedToId";
                """)
                
                # Remove the old foreign key constraint if it exists
                logger.info("🔓 Removing old foreign key constraint...")
                try:
                    await db.execute_raw("""
                        ALTER TABLE "tickets" DROP CONSTRAINT "tickets_assignedToId_fkey";
                    """)
                except Exception as e:
                    logger.warning(f"Could not remove old constraint (may not exist): {e}")
            else:
                logger.info("✅ assignedToId column already removed, skipping migration")
        except Exception as e:
            logger.warning(f"Could not check column existence: {e}")
            # Continue without migration
        
        logger.info("🎉 Multiple assignees migration completed successfully!")
        
    except Exception as e:
        logger.error(f"❌ Multiple assignees migration failed: {e}")
        raise


async def migrate_multiple_assignees_only():
    """Migrate only multiple assignees - called from run_dev.py"""
    db = Prisma()
    try:
        await db.connect()
        logger.info("Connected to database for multiple assignees migration")
        await migrate_multiple_assignees(db)
        logger.info("Multiple assignees migration completed successfully!")
        return 0
    except Exception as e:
        logger.error(f"Multiple assignees migration failed: {str(e)}")
        return 1
    finally:
        await db.disconnect()
        logger.info("Disconnected from database")

async def main():
    """Main migration function."""
    try:
        await migrate_database()
        print("✅ Database migration completed successfully!")
        return 0
    except Exception as e:
        print(f"❌ Database migration failed: {str(e)}")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
