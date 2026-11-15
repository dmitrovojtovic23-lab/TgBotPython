import asyncio
import logging
import urllib.request
import urllib.parse
from io import BytesIO

from PIL import Image

from aiogram import Router, F, types
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from keyboards.reply import main_menu_keyboard, cancel_keyboard
from keyboards.inline import payment_options_inline
from database.db import check_and_spend_limit, get_user_language
from services.ai_service import execute_ai_with_failover
from config.settings import config
from utils.i18n import get_text

router = Router()
logger = logging.getLogger(__name__)

# Всі варіанти тексту кнопки для 3 мов
IMAGE_BUTTON_TEXTS = ["🎨 Генерація фото", "🎨 Generate Image", "🎨 Генерация фото"]
CANCEL_WORDS = ["❌ Скасувати", "❌ Cancel", "❌ Отмена"]

# Скільки пікселів зрізати знизу щоб прибрати водяний знак Pollinations
WATERMARK_CROP_PX = 48


class ImageGenStates(StatesGroup):
    waiting_for_image_prompt = State()


def remove_watermark(image_bytes: bytes) -> bytes:
    """Обрізає нижній рядок зображення де Pollinations.ai ставить водяний знак."""
    try:
        img = Image.open(BytesIO(image_bytes)).convert("RGB")
        w, h = img.size
        # Зрізаємо WATERMARK_CROP_PX пікселів знизу
        cropped = img.crop((0, 0, w, h - WATERMARK_CROP_PX))
        out = BytesIO()
        cropped.save(out, format="JPEG", quality=95)
        return out.getvalue()
    except Exception as e:
        logger.warning(f"Watermark removal failed, sending original: {e}")
        return image_bytes  # якщо PIL не спрацював — повертаємо оригінал


async def enhance_prompt_to_english(user_text: str) -> str:
    """AI покращує запит користувача до англійського промпту для кращих результатів FLUX."""
    try:
        result = await execute_ai_with_failover(
            [
                {
                    "role": "system",
                    "content": (
                        "Convert the user's description into a single concise English prompt "
                        "for an AI image generator (Stable Diffusion / FLUX). "
                        "Be descriptive, vivid, and artistic. "
                        "Output ONLY the prompt text, nothing else. No quotes, no explanations."
                    ),
                },
                {"role": "user", "content": user_text},
            ],
            temperature=0.5,
            max_tokens=120,
        )
        return result.strip()
    except Exception as e:
        logger.warning(f"Prompt enhancement failed, using raw text: {e}")
        return user_text  # fallback до оригіналу


async def fetch_image_bytes(english_prompt: str) -> bytes:
    """Завантажує згенероване зображення з Pollinations.ai FLUX API.
    Запитуємо 1024x1072 — після обрізки 48px знизу отримуємо 1024x1024 без знаку.
    """
    encoded = urllib.parse.quote(english_prompt)
    seed = abs(hash(english_prompt)) % 99999
    url = (
        f"https://image.pollinations.ai/prompt/{encoded}"
        f"?width=1024&height=1072&model=flux&nologo=true&nofeed=true&seed={seed}"
    )

    loop = asyncio.get_event_loop()

    def _fetch() -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=90) as resp:
            return resp.read()

    return await loop.run_in_executor(None, _fetch)


async def generate_and_send_image(
    message: types.Message,
    prompt_text: str,
    lang: str = "uk",
    is_admin: bool = False
):
    """Генерує фото за описом через Pollinations FLUX та надсилає користувачу."""
    await message.answer(
        get_text(lang, "image_generating"),
        parse_mode="Markdown",
    )
    await message.bot.send_chat_action(chat_id=message.chat.id, action="upload_photo")

    try:
        # Крок 1: покращуємо промпт через ШІ
        english_prompt = await enhance_prompt_to_english(prompt_text)
        logger.info(
            f"Image gen: user={message.from_user.id}, "
            f"original='{prompt_text}', enhanced='{english_prompt}'"
        )

        # Крок 2: скачуємо зображення 1024×1072 (з запасом для обрізки)
        raw_bytes = await fetch_image_bytes(english_prompt)

        # Крок 3: прибираємо водяний знак (PIL обрізає 48px знизу → 1024×1024)
        image_bytes = remove_watermark(raw_bytes)

        # Крок 4: відправляємо фото
        photo = types.BufferedInputFile(image_bytes, filename="generated.jpg")
        caption = get_text(lang, "image_caption", prompt=prompt_text[:200])

        await message.answer_photo(
            photo=photo,
            caption=caption,
            reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
            parse_mode="Markdown",
        )

    except Exception as e:
        logger.error(f"Image generation error for user {message.from_user.id}: {e}", exc_info=True)
        await message.answer(
            get_text(lang, "image_error"),
            reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
        )


@router.message(Command("image"))
@router.message(Command("img"))
@router.message(Command("draw"))
async def cmd_draw_image(message: types.Message, command: CommandObject, state: FSMContext):
    user_id = message.from_user.id
    lang = await get_user_language(user_id)
    is_admin = config.is_admin(user_id)

    if not await check_and_spend_limit(user_id):
        bot_info = await message.bot.get_me()
        ref_link = f"https://t.me/{bot_info.username}?start=ref_{user_id}"
        await message.answer(
            get_text(
                lang,
                "out_of_limits",
                bonus=config.referral_bonus,
                ref_link=ref_link,
                bank=config.payment_bank,
                card=config.payment_card,
                recipient=config.payment_recipient,
                tariffs=config.payment_tariffs,
            ),
            reply_markup=payment_options_inline(lang=lang),
            parse_mode="Markdown",
        )
        return

    if command.args and command.args.strip():
        await generate_and_send_image(message, command.args.strip(), lang=lang, is_admin=is_admin)
    else:
        await state.set_state(ImageGenStates.waiting_for_image_prompt)
        await message.answer(
            get_text(lang, "image_prompt_request"),
            reply_markup=cancel_keyboard(lang=lang),
            parse_mode="Markdown",
        )


@router.message(F.text.in_(IMAGE_BUTTON_TEXTS))
async def start_image_gen(message: types.Message, state: FSMContext):
    """Обробник натискання кнопки '🎨 Генерація фото'."""
    user_id = message.from_user.id
    lang = await get_user_language(user_id)

    # Перевіряємо ліміти (адміни пропускаються автоматично всередині функції)
    if not await check_and_spend_limit(user_id):
        bot_info = await message.bot.get_me()
        ref_link = f"https://t.me/{bot_info.username}?start=ref_{user_id}"
        await message.answer(
            get_text(
                lang,
                "out_of_limits",
                bonus=config.referral_bonus,
                ref_link=ref_link,
                bank=config.payment_bank,
                card=config.payment_card,
                recipient=config.payment_recipient,
                tariffs=config.payment_tariffs,
            ),
            reply_markup=payment_options_inline(lang=lang),
            parse_mode="Markdown",
        )
        return

    await state.set_state(ImageGenStates.waiting_for_image_prompt)
    await message.answer(
        get_text(lang, "image_prompt_request"),
        reply_markup=cancel_keyboard(lang=lang),
        parse_mode="Markdown",
    )


@router.message(ImageGenStates.waiting_for_image_prompt, F.text)
async def process_image_prompt(message: types.Message, state: FSMContext):
    """Отримує опис від користувача і генерує зображення."""
    user_id = message.from_user.id
    lang = await get_user_language(user_id)
    is_admin = config.is_admin(user_id)

    # Скасування
    if message.text in CANCEL_WORDS:
        await state.clear()
        await message.answer(
            get_text(lang, "action_cancelled"),
            reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
        )
        return

    await state.clear()
    await generate_and_send_image(message, message.text, lang=lang, is_admin=is_admin)
