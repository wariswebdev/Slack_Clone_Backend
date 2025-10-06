#!/usr/bin/env python3
"""
Move channels from Default Workspace to My Workspace.
"""

import asyncio
from prisma import Prisma

async def move_channels():
    db = Prisma()
    try:
        await db.connect()
        print("✅ Connected to database")
        
        # Get the workspaces
        my_workspace = await db.workspace.find_first(
            where={"name": "My Workspace"}
        )
        default_workspace = await db.workspace.find_first(
            where={"name": "Default Workspace"}
        )
        
        if not my_workspace:
            print("❌ My Workspace not found")
            return
            
        if not default_workspace:
            print("❌ Default Workspace not found")
            return
            
        print(f"📁 My Workspace: {my_workspace.name} (ID: {my_workspace.id})")
        print(f"📁 Default Workspace: {default_workspace.name} (ID: {default_workspace.id})")
        
        # Get channels from default workspace
        channels = await db.channel.find_many(
            where={"workspaceId": default_workspace.id}
        )
        
        print(f"📋 Found {len(channels)} channels in Default Workspace")
        
        # Move each channel to My Workspace
        for channel in channels:
            print(f"🔄 Moving channel: {channel.name}")
            await db.channel.update(
                where={"id": channel.id},
                data={"workspaceId": my_workspace.id}
            )
            print(f"✅ Moved {channel.name}")
        
        # Verify the move
        my_channels = await db.channel.find_many(
            where={"workspaceId": my_workspace.id}
        )
        print(f"✅ My Workspace now has {len(my_channels)} channels:")
        for ch in my_channels:
            print(f"  - {ch.name}")
            
    except Exception as e:
        print(f"❌ Error: {e}")
    finally:
        await db.disconnect()

if __name__ == "__main__":
    asyncio.run(move_channels())
