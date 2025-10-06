#!/usr/bin/env python3
"""
Complete database setup script for Slack Clone.
Runs migrations and seeds default data.
"""
import asyncio
import sys
import subprocess
from pathlib import Path

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

import structlog

logger = structlog.get_logger(__name__)

async def run_migrations():
    """Run database migrations."""
    try:
        logger.info("Running database migrations...")
        
        # Generate Prisma client
        result = subprocess.run(
            ["python", "-m", "prisma", "generate"],
            cwd=Path(__file__).parent.parent,
            capture_output=True,
            text=True
        )
        
        if result.returncode != 0:
            logger.error(f"Prisma generate failed: {result.stderr}")
            raise Exception(f"Prisma generate failed: {result.stderr}")
        
        logger.info("Prisma client generated successfully")
        
        # Push schema to database
        result = subprocess.run(
            ["python", "-m", "prisma", "db", "push"],
            cwd=Path(__file__).parent.parent,
            capture_output=True,
            text=True
        )
        
        if result.returncode != 0:
            logger.error(f"Database push failed: {result.stderr}")
            raise Exception(f"Database push failed: {result.stderr}")
        
        logger.info("Database schema pushed successfully")
        
    except Exception as e:
        logger.error(f"Error running migrations: {e}")
        raise


async def main():
    """Main setup function."""
    try:
        print("Starting Slack Clone database setup...")
        
        # Step 0: Generate Prisma client FIRST (critical for imports)
        print("Generating Prisma client...")
        import subprocess
        prisma_result = subprocess.run(
            ["python", "-m", "prisma", "generate"],
            cwd=Path(__file__).parent.parent,
            capture_output=True,
            text=True
        )
        
        if prisma_result.returncode != 0:
            print(f"Prisma generate failed: {prisma_result.stderr}")
            raise Exception(f"Prisma generate failed: {prisma_result.stderr}")
        else:
            print("Prisma client generated successfully!")
        
        # Step 1: Run migrations
        print("Running database migrations...")
        await run_migrations()
        print("Migrations completed")
        
        # Step 2: Seed database (optional - don't fail if it doesn't work)
        print("Seeding database with default data...")
        try:
            from scripts.seed_database import seed_database
            await seed_database()
            print("Database seeding completed")
        except Exception as e:
            print(f"Database seeding failed (non-critical): {e}")
            print("Continuing without seeding...")
        
        # Step 3: Workspace migration (optional - don't fail if it doesn't work)
        print("Running workspace migration...")
        try:
            from scripts.create_workspace_1_and_merge_users import main as workspace_migration
            await workspace_migration()
            print("Workspace migration completed")
        except Exception as e:
            print(f"Workspace migration failed (non-critical): {e}")
            print("Continuing without workspace migration...")
        
        # Step 4: New features migration (optional - don't fail if it doesn't work)
        print("Running new features migration...")
        try:
            from scripts.migrate_new_features import migrate_database as new_features_migration
            await new_features_migration()
            print("New features migration completed")
        except Exception as e:
            print(f"New features migration failed (non-critical): {e}")
            print("Continuing without new features migration...")
        
        print("Database setup completed successfully!")
        print("\nWhat was created:")
        print("   - Database schema and tables")
        print("   - Prisma client generated")
        print("   - Optional: Default workspace, channels, and system data")
        print("\nYou can now start the backend server!")
        
    except Exception as e:
        print(f"Database setup failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
