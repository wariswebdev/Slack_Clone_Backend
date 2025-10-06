#!/usr/bin/env python3
"""Test database connection"""

import asyncio
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

async def test_database():
    try:
        from app.core.database import get_prisma
        prisma = await get_prisma()
        await prisma.connect()
        print("✅ Database connected successfully")
        
        # Test a simple query
        workspaces = await prisma.workspace.find_many()
        print(f"✅ Found {len(workspaces)} workspaces")
        
        await prisma.disconnect()
        print("✅ Database disconnected successfully")
        
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_database())












