#!/usr/bin/env python3
"""
Database seeding script for Slack Clone.
Creates default workspace and channel during setup.
"""
import asyncio
import sys
from pathlib import Path

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from app.core.database import get_db
from app.core.config import settings
from prisma import Prisma
import structlog

logger = structlog.get_logger(__name__)

async def seed_database():
    """Seed the database with default data."""
    try:
        logger.info("Starting database seeding...")
        
        # Connect to database
        db = Prisma()
        await db.connect()
        
        # Ensure workspace "1" exists, create if needed
        logger.info("Ensuring workspace '1' exists...")
        workspace = await db.workspace.find_unique(where={"id": "1"})
        
        if not workspace:
            logger.info("Workspace '1' not found, creating it...")
            # Create system user first if needed
            system_user = await db.user.find_unique(where={"clerkId": "system"})
            if not system_user:
                # Check if email already exists
                existing_user = await db.user.find_first(
                    where={"email": "system@bajwa.com"}
                )
                
                if existing_user:
                    # Update existing user
                    system_user = await db.user.update(
                        where={"id": existing_user.id},
                        data={"clerkId": "system"}
                    )
                else:
                    # Create new system user
                    system_user = await db.user.create(
                        data={
                            "clerkId": "system",
                            "email": "system@bajwa.com",
                            "username": "system",
                            "fullName": "System",
                            "timezone": "UTC",
                            "status": "offline"
                        }
                    )
            
            # Create workspace "1"
            workspace = await db.workspace.create(
                data={
                    "id": "1",
                    "name": "General Workspace",
                    "slug": "general-workspace",
                    "description": "Default workspace for all users",
                    "ownerId": system_user.id,
                    "isDefault": True,
                    "allowGuestAccess": True,
                    "requireApproval": False
                }
            )
            logger.info(f"Created workspace '1': {workspace.name}")
        
        logger.info(f"Found workspace '1': {workspace.name}")
        
        # Check if default channel already exists
        existing_channel = await db.channel.find_first(
            where={"name": "general", "workspaceId": "1"}
        )
        
        if existing_channel:
            logger.info("Default channel already exists, skipping channel creation")
            return
        
        # Get system user (should exist from workspace creation above)
        logger.info("Getting system user...")
        system_user = await db.user.find_unique(where={"clerkId": "system"})
        if not system_user:
            logger.error("System user not found after workspace creation")
            raise Exception("System user not found")
        logger.info(f"System user ready: {system_user.id}")
        
        # Create default channel in workspace "1"
        logger.info("Creating default channel in workspace '1'...")
        channel = await db.channel.create(
            data={
                "name": "general",
                "description": "General discussion channel",
                "workspaceId": "1",
                "isDefault": True,
                "createdBy": system_user.id
            }
        )
        logger.info(f"Created channel: {channel.id}")
        
        # Create a welcome message
        logger.info("Creating welcome message...")
        welcome_message = await db.message.create(
            data={
                "content": "Welcome to Slack Clone! This is the general channel where everyone can chat.",
                "userId": system_user.id,
                "workspaceId": "1",
                "channelId": channel.id,
                "messageType": "text"
            }
        )
        logger.info(f"Created welcome message: {welcome_message.id}")
        
        logger.info("Database seeding completed successfully!")
        
    except Exception as e:
        logger.error(f"Error seeding database: {e}")
        raise
    finally:
        await db.disconnect()

async def main():
    """Main function to run the seeding."""
    try:
        await seed_database()
        print("✅ Database seeding completed successfully!")
    except Exception as e:
        print(f"❌ Database seeding failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
