import asyncio
from aiogram import Bot, Dispatcher

from engine.config import settings
from engine.db import init_db
from bot.handlers import router  # noqa


async def main():
    await init_db()

    bot = Bot(token=settings.bot_token)
    dp = Dispatcher()
    dp.include_router(router)

    print("Telescope bot started")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())