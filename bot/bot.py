"""
Генератор статей для Telegram-каналов, VK и Дзен.

Запуск:
    1. Создайте файл .env с BOT_TOKEN=...
    2. pip install -r requirements.txt
    3. python bot.py
"""

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

from config import config
from db.storage import init_db, SessionFactory, Storage
from handlers.settings import settings_router
from handlers.topics import topics_router
from handlers.queue import queue_router
from handlers.manual import manual_router
from services.scheduler import start_scheduler, stop_scheduler, set_notify_callback

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


async def notify_user(telegram_id: int, text: str):
    """Отправляет уведомление пользователю."""
    try:
        await bot.send_message(chat_id=telegram_id, text=text, parse_mode=ParseMode.HTML)
    except Exception as e:
        logger.warning(f"Failed to notify {telegram_id}: {e}")


async def set_commands():
    commands = [
        BotCommand(command="start", description="Начать работу"),
        BotCommand(command="menu", description="Главное меню"),
        BotCommand(command="settings", description="Настройки"),
        BotCommand(command="topics", description="Управление темами"),
        BotCommand(command="queue", description="Очередь постов"),
    ]
    await bot.set_my_commands(commands)


async def on_startup():
    logger.info("Initializing database...")
    await init_db()
    logger.info("Database initialized")

    await set_commands()

    set_notify_callback(notify_user)
    start_scheduler()
    logger.info("Bot started successfully")


async def on_shutdown():
    logger.info("Shutting down...")
    stop_scheduler()
    await bot.session.close()


async def main():
    global bot, dp

    if not config.BOT_TOKEN:
        logger.error("BOT_TOKEN not set! Create .env file or set environment variable.")
        sys.exit(1)

    bot = Bot(
        token=config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()

    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    dp.include_router(settings_router)
    dp.include_router(topics_router)
    dp.include_router(queue_router)
    dp.include_router(manual_router)

    logger.info("Starting bot polling...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot stopped")
