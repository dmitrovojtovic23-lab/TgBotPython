import asyncio
import logging
import sys
from pathlib import Path
from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from config.settings import config
from database.db import init_db
from handlers import common_router, content_router, admin_router, payment_router, image_router

BASE_DIR = Path(__file__).resolve().parent

async def main():
    # Налаштування логування
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(str(BASE_DIR / "bot.log"), encoding="utf-8")
        ]
    )
    logger = logging.getLogger(__name__)
    logger.info("Запуск Telegram-бота...")

    # Ініціалізація бази даних SQLite
    await init_db()
    logger.info("Базу даних SQLite успішно ініціалізовано.")

    # Створення бота та диспетчера
    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=None)
    )
    dp = Dispatcher()

    # Підключення роутерів (admin, payment та content реєструємо першими)
    dp.include_router(admin_router)
    dp.include_router(image_router)   # Генерація зображень
    dp.include_router(payment_router)
    dp.include_router(content_router)
    dp.include_router(common_router)

    # Пропуск накопичених повідомлень під час простою бота
    await bot.delete_webhook(drop_pending_updates=True)

    try:
        logger.info("Бот готовий до роботи та починає слухати оновлення (Polling)...")
        await dp.start_polling(bot)
    except Exception as e:
        logger.critical(f"Критична помилка в роботі бота: {e}", exc_info=True)
    finally:
        await bot.session.close()
        logger.info("Сесію бота закрито.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logging.info("Бота зупинено вручну.")