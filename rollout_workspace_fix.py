#!/usr/bin/env python3
"""
Rollout script for workspace consolidation fix.
This script will:
1. Run the migration to consolidate all users to workspace "1"
2. Verify the migration was successful
3. Provide next steps for deployment
"""

import asyncio
import sys
from pathlib import Path

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent))

from scripts.migrate_workspace import migrate_workspace
from prisma import Prisma
import structlog

logger = structlog.get_logger(__name__)

async def verify_migration():
    """Verify that the migration was successful."""
    try:
        db = Prisma()
        await db.connect()
        
        # Check workspace count
        workspaces = await db.workspace.find_many()
        workspace_1 = await db.workspace.find_unique(where={"id": "1"})
        users_in_workspace_1 = await db.userworkspace.find_many(
            where={"workspaceId": "1"}
        )
        
        logger.info(f"Workspace count: {len(workspaces)}")
        logger.info(f"Workspace '1' exists: {workspace_1 is not None}")
        logger.info(f"Users in workspace '1': {len(users_in_workspace_1)}")
        
        if len(workspaces) == 1 and workspace_1 and workspace_1.id == "1":
            logger.info("✅ Migration verification successful!")
            return True
        else:
            logger.error("❌ Migration verification failed!")
            return False
            
    except Exception as e:
        logger.error(f"Verification failed: {e}")
        return False
    finally:
        await db.disconnect()

async def main():
    """Main rollout function."""
    print("🚀 Starting Workspace Consolidation Rollout")
    print("=" * 50)
    
    try:
        # Step 1: Run migration
        print("Step 1: Running workspace migration...")
        await migrate_workspace()
        
        # Step 2: Verify migration
        print("\nStep 2: Verifying migration...")
        success = await verify_migration()
        
        if success:
            print("\n✅ ROLLOUT COMPLETED SUCCESSFULLY!")
            print("=" * 50)
            print("Next steps:")
            print("1. Restart your backend service")
            print("2. All new users will automatically be added to workspace '1'")
            print("3. All existing users are now in workspace '1'")
            print("4. No frontend changes needed - it already uses workspace '1'")
            print("\n🎉 Workspace chaos has been eliminated!")
        else:
            print("\n❌ ROLLOUT FAILED!")
            print("Please check the logs and run the migration script manually:")
            print("python scripts/migrate_workspace.py")
            sys.exit(1)
            
    except Exception as e:
        print(f"\n❌ Rollout failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
