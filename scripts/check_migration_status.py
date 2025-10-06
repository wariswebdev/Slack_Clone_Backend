#!/usr/bin/env python3
"""
Migration status checker to prevent running migrations that are already applied.
"""

import asyncio
import sys
from pathlib import Path

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from prisma import Prisma
from app.core.logging import logger


async def check_migration_status():
    """Check if migrations have already been applied."""
    db = Prisma()
    
    try:
        await db.connect()
        logger.info("Connected to database for migration status check")
        
        # Check if system bot exists (indicates new features migration was run)
        system_bot = await db.user.find_first(
            where={"isSystemBot": True}
        )
        
        if system_bot:
            logger.info("✅ System bot exists - new features migration already applied")
            return True
        else:
            logger.info("❌ System bot not found - new features migration needed")
            return False
            
    except Exception as e:
        logger.error(f"Migration status check failed: {e}")
        return False
    finally:
        await db.disconnect()


async def main():
    """Main function to check migration status."""
    try:
        is_migrated = await check_migration_status()
        if is_migrated:
            print("✅ Migrations already applied - skipping")
            return 0
        else:
            print("❌ Migrations needed - run migration scripts")
            return 1
    except Exception as e:
        print(f"❌ Migration status check failed: {e}")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
