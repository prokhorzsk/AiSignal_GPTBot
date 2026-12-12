import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from bot.config import settings
from bot.throttling import setup_throttling
from bot.handlers import routers


async def main():
    logging.basicConfig(level=logging.INFO)

    bot = Bot(token=settings.bot_token)
    dp = Dispatcher(storage=MemoryStorage())
    # Anti-flood: signals call TradingView/Chart-Img/OpenAI, so requests are rate-limited per user
    setup_throttling(dp, limit=6, window=20, max_text_length=500, exempt_user_ids=settings.admin_ids)

    for r in routers:
        dp.include_router(r)

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
