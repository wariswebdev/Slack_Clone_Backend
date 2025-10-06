#!/usr/bin/env python3
"""
Test API endpoints without authentication to debug the issue.
"""

import asyncio
import sys
from pathlib import Path

# Add the parent directory to the path so we can import from app
sys.path.append(str(Path(__file__).parent))

from prisma import Prisma

async def test_database_directly():
    """Test database connection directly."""
    db = Prisma()
    
    try:
        await db.connect()
        print("✅ Database connected successfully")
        
        # Test workspaces
        workspaces = await db.workspace.find_many()
        print(f"✅ Found {len(workspaces)} workspaces")
        for ws in workspaces:
            print(f"  - {ws.name} (ID: {ws.id})")
        
        # Test channels
        channels = await db.channel.find_many()
        print(f"✅ Found {len(channels)} channels")
        for ch in channels:
            print(f"  - {ch.name} (ID: {ch.id})")
        
        # Test users
        users = await db.user.find_many()
        print(f"✅ Found {len(users)} users")
        for user in users:
            print(f"  - {user.email} (ID: {user.id})")
            
    except Exception as e:
        print(f"❌ Database error: {e}")
    finally:
        await db.disconnect()

if __name__ == "__main__":
    asyncio.run(test_database_directly())
