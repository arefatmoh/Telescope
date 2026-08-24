import asyncio
from engine.db import init_db


async def run():
    await init_db()
    print("Database initialized ✓")


if __name__ == "__main__":
    asyncio.run(run())