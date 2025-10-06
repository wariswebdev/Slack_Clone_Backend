#!/usr/bin/env python3
"""
Script to create workspace "1" if it doesn't exist and merge all users to it.
This script will:
1. Create a system user if it doesn't exist
2. Create workspace "1" if it doesn't exist
3. Merge all users into workspace "1"
4. Create default channels in workspace "1"
5. Clean up any duplicate workspaces
"""

import asyncio
import sys
from pathlib import Path

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from prisma import Prisma
import structlog

logger = structlog.get_logger(__name__)

async def create_system_user(db: Prisma):
    """Create system user if it doesn't exist."""
    try:
        system_user = await db.user.find_unique(where={"clerkId": "system"})
        
        if not system_user:
            logger.info("Creating system user...")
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
                logger.info("Updated existing user to system user")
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
            logger.info(f"Created system user: {system_user.id}")
        else:
            logger.info(f"System user already exists: {system_user.id}")
        
        return system_user
    except Exception as e:
        logger.error(f"Failed to create system user: {e}")
        raise

async def create_workspace_1(db: Prisma, system_user):
    """Create workspace '1' if it doesn't exist."""
    try:
        workspace_1 = await db.workspace.find_unique(where={"id": "1"})
        
        if not workspace_1:
            logger.info("Creating workspace '1'...")
            workspace_1 = await db.workspace.create(
                data={
                    "id": "1",
                    "name": "Default Workspace",
                    "description": "Default workspace for all users",
                    "slug": "default-workspace",
                    "isDefault": True,
                    "allowGuestAccess": True,
                    "requireApproval": False,
                    "ownerId": system_user.id,
                    "memberCount": 0
                }
            )
            logger.info(f"Created workspace '1': {workspace_1.name}")
        else:
            logger.info(f"Workspace '1' already exists: {workspace_1.name}")
        
        return workspace_1
    except Exception as e:
        logger.error(f"Failed to create workspace '1': {e}")
        raise

async def merge_all_users_to_workspace_1(db: Prisma):
    """Merge all users into workspace '1'."""
    try:
        # Get all users
        logger.info("Fetching all users...")
        users = await db.user.find_many()
        logger.info(f"Found {len(users)} users")
        
        if not users:
            logger.info("No users found to merge")
            return
        
        # Add all users to workspace "1"
        logger.info("Adding all users to workspace '1'...")
        added_count = 0
        already_in_count = 0
        
        for user in users:
            # Skip system user
            if user.clerkId == "system":
                continue
                
            # Check if user is already in workspace "1"
            existing_membership = await db.userworkspace.find_first(
                where={
                    "userId": user.id,
                    "workspaceId": "1"
                }
            )
            
            if not existing_membership:
                logger.info(f"Adding user {user.username} ({user.id}) to workspace '1'")
                await db.userworkspace.create(
                    data={
                        "userId": user.id,
                        "workspaceId": "1",
                        "isActive": True,
                        "role": "MEMBER"
                    }
                )
                added_count += 1
            else:
                logger.info(f"User {user.username} already in workspace '1'")
                already_in_count += 1
        
        logger.info(f"Added {added_count} users to workspace '1'")
        logger.info(f"{already_in_count} users were already in workspace '1'")
        
    except Exception as e:
        logger.error(f"Failed to merge users to workspace '1': {e}")
        raise

async def create_default_channels(db: Prisma):
    """Create default channels in workspace '1'."""
    try:
        # Check if default channels already exist
        existing_channels = await db.channel.find_many(
            where={"workspaceId": "1"}
        )
        
        if existing_channels:
            logger.info(f"Found {len(existing_channels)} existing channels in workspace '1'")
            return
        
        logger.info("Creating default channels in workspace '1'...")
        
        # Get system user
        system_user = await db.user.find_unique(where={"clerkId": "system"})
        if not system_user:
            logger.error("System user not found!")
            return
        
        # Create default channels
        default_channels = [
            {
                "name": "general",
                "description": "General discussion",
                "channelType": "public",
                "workspaceId": "1",
                "createdBy": system_user.id
            },
            {
                "name": "random",
                "description": "Random discussion",
                "channelType": "public", 
                "workspaceId": "1",
                "createdBy": system_user.id
            },
            {
                "name": "announcements",
                "description": "Important announcements",
                "channelType": "public",
                "workspaceId": "1",
                "createdBy": system_user.id
            }
        ]
        
        for channel_data in default_channels:
            channel = await db.channel.create(data=channel_data)
            logger.info(f"Created channel: {channel.name}")
        
        logger.info("Default channels created successfully")
        
    except Exception as e:
        logger.error(f"Failed to create default channels: {e}")
        raise

async def cleanup_duplicate_workspaces(db: Prisma):
    """Clean up any duplicate workspaces (keep only workspace '1')."""
    try:
        # Get all workspaces except "1"
        other_workspaces = await db.workspace.find_many(
            where={"id": {"not": "1"}}
        )
        
        if other_workspaces:
            logger.info(f"Found {len(other_workspaces)} workspaces to delete")
            for workspace in other_workspaces:
                logger.info(f"Deleting workspace: {workspace.name} (ID: {workspace.id})")
            
            # Delete all workspaces except "1"
            deleted_count = await db.workspace.delete_many(
                where={"id": {"not": "1"}}
            )
            logger.info(f"Deleted {deleted_count} workspaces")
        else:
            logger.info("No duplicate workspaces to clean up")
        
    except Exception as e:
        logger.error(f"Failed to cleanup duplicate workspaces: {e}")
        raise

async def update_workspace_member_count(db: Prisma):
    """Update the member count for workspace '1'."""
    try:
        # Count users in workspace "1"
        user_count = await db.userworkspace.count(
            where={"workspaceId": "1", "isActive": True}
        )
        
        # Update workspace member count
        await db.workspace.update(
            where={"id": "1"},
            data={"memberCount": user_count}
        )
        
        logger.info(f"Updated workspace '1' member count to {user_count}")
        
    except Exception as e:
        logger.error(f"Failed to update member count: {e}")
        raise

async def verify_setup(db: Prisma):
    """Verify the setup is correct."""
    try:
        logger.info("Verifying setup...")
        
        # Check workspace "1" exists
        workspace_1 = await db.workspace.find_unique(where={"id": "1"})
        if not workspace_1:
            raise Exception("Workspace '1' not found!")
        
        # Check users in workspace "1"
        users_in_workspace = await db.userworkspace.find_many(
            where={"workspaceId": "1", "isActive": True}
        )
        
        # Check channels in workspace "1"
        channels = await db.channel.find_many(where={"workspaceId": "1"})
        
        # Check total workspaces
        all_workspaces = await db.workspace.find_many()
        
        logger.info(f"✅ Workspace '1' exists: {workspace_1.name}")
        logger.info(f"✅ Users in workspace '1': {len(users_in_workspace)}")
        logger.info(f"✅ Channels in workspace '1': {len(channels)}")
        logger.info(f"✅ Total workspaces: {len(all_workspaces)}")
        
        if len(all_workspaces) == 1 and all_workspaces[0].id == "1":
            logger.info("✅ Setup verification successful!")
            return True
        else:
            logger.error("❌ Setup verification failed!")
            return False
        
    except Exception as e:
        logger.error(f"Setup verification failed: {e}")
        return False

async def main():
    """Main function to run the workspace creation and user merging."""
    try:
        logger.info("Starting workspace '1' creation and user merging...")
        
        # Connect to database
        db = Prisma()
        await db.connect()
        
        # Step 1: Create system user
        system_user = await create_system_user(db)
        
        # Step 2: Create workspace "1"
        workspace_1 = await create_workspace_1(db, system_user)
        
        # Step 3: Merge all users to workspace "1"
        await merge_all_users_to_workspace_1(db)
        
        # Step 4: Create default channels
        await create_default_channels(db)
        
        # Step 5: Clean up duplicate workspaces
        await cleanup_duplicate_workspaces(db)
        
        # Step 6: Update member count
        await update_workspace_member_count(db)
        
        # Step 7: Verify setup
        success = await verify_setup(db)
        
        if success:
            logger.info("🎉 Workspace '1' creation and user merging completed successfully!")
            print("✅ All users are now in workspace '1'")
            print("✅ Default channels created")
            print("✅ Duplicate workspaces cleaned up")
        else:
            logger.error("❌ Setup verification failed!")
            print("❌ Setup verification failed!")
            sys.exit(1)
        
    except Exception as e:
        logger.error(f"Script failed: {e}")
        print(f"❌ Script failed: {e}")
        sys.exit(1)
    finally:
        await db.disconnect()

if __name__ == "__main__":
    asyncio.run(main())
