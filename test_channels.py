#!/usr/bin/env python3
import asyncio
from prisma import Prisma

async def test_channels():
    db = Prisma()
    try:
        await db.connect()
        channels = await db.channel.find_many()
        print(f'Found {len(channels)} channels')
        for ch in channels:
            print(f'  - {ch.name} (ID: {ch.id})')
    except Exception as e:
        print(f'Error: {e}')
    finally:
        await db.disconnect()

if __name__ == "__main__":
    asyncio.run(test_channels())
