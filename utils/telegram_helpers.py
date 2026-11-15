import re
import logging
from aiogram import types
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest

logger = logging.getLogger(__name__)


def escape_md(text: str) -> str:
    """Екранує спецсимволи Markdown v1: _, *, `, ["""
    if not text:
        return ""
    for ch in ["_", "*", "`", "["]:
        text = text.replace(ch, f"\\{ch}")
    return text


async def send_ai_response(
    message: types.Message,
    text: str,
    reply_markup=None,
    parse_mode: str = ParseMode.MARKDOWN
):
    """
    Безпечне надсилання відповіді від ШІ до Telegram:
    1. Очищує теги на кшталт <br>, <br/>, <hr>, які часто генерує ШІ.
    2. Розбиває занадто довгі тексти (>4000 символів) на окремі повідомлення.
    3. Якщо Telegram повертає помилку парсингу розмітки (наприклад, незакритий тег або дужка),
       автоматично відправляє текст без розмітки (parse_mode=None), запобігаючи збоям бота.
    """
    if not text:
        return

    # Очищення небажаних HTML-тегів, що ламають парсер Telegram
    cleaned_text = re.sub(r'<\s*br\s*/?\s*>', '\n', text, flags=re.IGNORECASE)
    cleaned_text = re.sub(r'<\s*hr\s*/?\s*>', '\n---\n', cleaned_text, flags=re.IGNORECASE)

    # Розбивка повідомлень на блоки до 4000 символів (ліміт Telegram 4096)
    max_chunk_size = 4000
    chunks = [cleaned_text[i:i + max_chunk_size] for i in range(0, len(cleaned_text), max_chunk_size)]

    for idx, chunk in enumerate(chunks):
        # Клавіатуру чіпляємо лише до останнього повідомлення
        current_markup = reply_markup if idx == len(chunks) - 1 else None
        try:
            await message.answer(chunk, parse_mode=parse_mode, reply_markup=current_markup)
        except TelegramBadRequest as e:
            logger.warning(f"TelegramBadRequest ({e.message}). Надсилаємо як чистий текст без форматування...")
            try:
                await message.answer(chunk, parse_mode=None, reply_markup=current_markup)
            except Exception as fallback_error:
                logger.error(f"Критична помилка надсилання повідомлення: {fallback_error}")
