#!/usr/bin/env python3
"""Check existing channels in the database"""

import asyncio
from app.core.database import get_db

async def check_channels():
    try:
        db = await get_db()
        channels = await db.channel.find_many()
        
        print("📋 Existing Channels:")
        for channel in channels:
            print(f"  • {channel.name} (ID: {channel.id}) - Default: {getattr(channel, 'isDefault', False)}")
        
        # Check for general channel specifically
        general_channel = await db.channel.find_first(where={"name": "general"})
        if general_channel:
            print(f"\n✅ General channel found: {general_channel.id}")
        else:
            print("\n❌ General channel not found!")
            
        await db.disconnect()
        
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    asyncio.run(check_channels())












