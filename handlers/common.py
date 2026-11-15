import logging
from aiogram import Router, F, types
from aiogram.filters import CommandStart, Command, CommandObject
from aiogram.fsm.context import FSMContext
from config.settings import config
from database.db import (
    get_or_create_user,
    get_referral_stats,
    clear_chat_history,
    check_and_spend_limit,
    get_user_language,
    set_user_language,
)
from services.ai_service import ask_ai
from keyboards.reply import main_menu_keyboard
from keyboards.inline import payment_options_inline, language_inline_keyboard, about_inline_keyboard
from utils.i18n import get_text
from utils.telegram_helpers import send_ai_response
from handlers.image_gen import generate_and_send_image, generate_and_send_video

logger = logging.getLogger(__name__)
router = Router()


@router.message(CommandStart())
async def cmd_start(message: types.Message, command: CommandObject, state: FSMContext):
    await state.clear()
    referrer_id = None
    args = command.args

    # Перевірка наявності реферального аргументу: /start 123456 або /start ref_123456
    if args:
        clean_arg = args.replace("ref_", "").replace("ref", "")
        if clean_arg.isdigit():
            referrer_id = int(clean_arg)

    user, is_new_referral = await get_or_create_user(
        user_id=message.from_user.id,
        username=message.from_user.username,
        referrer_id=referrer_id,
    )

    lang = await get_user_language(message.from_user.id)
    is_admin = config.is_admin(message.from_user.id)

    greeting = get_text(
        lang,
        "welcome",
        name=message.from_user.first_name,
        limit=config.daily_free_limit,
        bonus=config.referral_bonus,
    )

    if is_admin:
        greeting += get_text(lang, "admin_welcome_note")

    if is_new_referral and referrer_id:
        try:
            ref_lang = await get_user_language(referrer_id)
            await message.bot.send_message(
                chat_id=referrer_id,
                text=get_text(ref_lang, "new_referral_notify", bonus=config.referral_bonus),
                parse_mode="Markdown",
            )
        except Exception as e:
            logger.warning(f"Не вдалося повідомити реферера {referrer_id}: {e}")

    # Надсилаємо головне повідомлення з меню
    await message.answer(greeting, reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang), parse_mode="Markdown")

    # Пропонуємо вибір мови (інлайн-кнопки)
    await message.answer(get_text(lang, "choose_lang"), reply_markup=language_inline_keyboard(), parse_mode="Markdown")


@router.message(Command("lang"))
@router.message(Command("language"))
@router.message(F.text.in_(["🌐 Змінити мову", "🌐 Change Language", "🌐 Сменить язык"]))
async def cmd_select_language(message: types.Message):
    lang = await get_user_language(message.from_user.id)
    await message.answer(get_text(lang, "choose_lang"), reply_markup=language_inline_keyboard(), parse_mode="Markdown")


@router.callback_query(F.data.startswith("set_lang_"))
async def process_language_selection(callback: types.CallbackQuery):
    code = callback.data.replace("set_lang_", "")
    await set_user_language(callback.from_user.id, code)

    is_admin = config.is_admin(callback.from_user.id)
    confirmation_text = get_text(code, "lang_selected")

    await callback.answer(confirmation_text)
    await callback.message.edit_text(confirmation_text, parse_mode="Markdown")
    await callback.message.answer(
        get_text(code, "welcome", name=callback.from_user.first_name, limit=config.daily_free_limit, bonus=config.referral_bonus),
        reply_markup=main_menu_keyboard(is_admin=is_admin, lang=code),
        parse_mode="Markdown"
    )


@router.message(F.text.in_(["🚀 Партнерка & Ліміти", "🚀 Referrals & Limits", "🚀 Партнерка и Лимиты"]))
@router.message(Command("ref"))
async def cmd_referral(message: types.Message):
    user_id = message.from_user.id
    lang = await get_user_language(user_id)
    bot_info = await message.bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start=ref_{user_id}"

    refs_count, bonus, left_today = await get_referral_stats(user_id)
    is_admin = config.is_admin(user_id)

    limits_str = "♾️ Безлімітно (Адміністратор)" if is_admin else f"{left_today} із {config.daily_free_limit}"

    text = get_text(
        lang,
        "ref_stats",
        left=limits_str,
        bonus=bonus,
        refs=refs_count,
        bonus_per_ref=config.referral_bonus,
        ref_link=ref_link,
    )

    await message.answer(text, parse_mode="Markdown")


@router.message(F.text.in_(["🧹 Очистити діалог", "🧹 Clear Chat", "🧹 Очистить диалог"]))
async def cmd_clear(message: types.Message, state: FSMContext):
    await state.clear()
    lang = await get_user_language(message.from_user.id)
    await clear_chat_history(message.from_user.id)
    await message.answer(get_text(lang, "history_cleared"), parse_mode="Markdown")


@router.message(F.text.in_(["ℹ️ Допомога", "ℹ️ Help", "ℹ️ Помощь"]))
@router.message(Command("help"))
async def cmd_help(message: types.Message):
    lang = await get_user_language(message.from_user.id)
    await message.answer(get_text(lang, "help_text"), parse_mode="Markdown")


@router.message(F.text.in_(["👨‍💻 Про бота", "👨‍💻 About Bot", "👨‍💻 О боте"]))
@router.message(Command("about"))
@router.message(Command("developer"))
@router.message(Command("dev"))
async def cmd_about(message: types.Message):
    """Інформація про бота, автора та стек технологій."""
    lang = await get_user_language(message.from_user.id)
    bot_info = await message.bot.get_me()
    text = get_text(lang, "about_text")
    kb = about_inline_keyboard(lang=lang, bot_username=bot_info.username or "")
    await message.answer(
        text,
        reply_markup=kb,
        parse_mode="Markdown",
        disable_web_page_preview=True
    )


def detect_video_request(text: str) -> tuple[bool, str]:
    """Визначає, чи є текстовий запит проханням згенерувати відео, та витягує опис."""
    t = text.strip()
    low = t.lower()

    triggers = [
        # uk
        "згенери мені відео", "згенери відео", "згенеруй відео", "зроби відео", "створи відео",
        "відео про", "відео як", "відео з",
        # en
        "generate video", "make video", "create video", "video of", "video about",
        # ru
        "сгенерируй мне видео", "сгенерируй видео", "сделай видео", "создай видео",
        "видео про", "видео как"
    ]

    for trig in triggers:
        if low.startswith(trig):
            prompt = t[len(trig):].strip(" :,.-")
            return True, prompt if prompt else t

    return False, t


def detect_image_request(text: str) -> tuple[bool, str]:
    """Визначає, чи є текстовий запит проханням створити фото/малюнок, та витягує чистий опис."""
    t = text.strip()
    low = t.lower()

    triggers = [
        # uk
        "намалюй мені", "намалюй", "згенери мені фото", "згенери фото", "згенеруй фото",
        "згенери картинку", "згенеруй картинку", "згенеруй зображення", "зроби фото",
        "зроби картинку", "створи фото", "створи картинку", "створи зображення",
        # en
        "draw me", "draw", "generate image", "generate photo", "create image", "create photo", "paint",
        # ru
        "нарисуй мне", "нарисуй", "сгенерируй фото", "сгенерируй картинку", "сделай фото",
        "сделай картинку", "создай фото", "создай картинку"
    ]

    for trig in triggers:
        if low.startswith(trig):
            prompt = t[len(trig):].strip(" :,.-")
            return True, prompt if prompt else t

    return False, t


@router.message(F.text.in_([
    "💬 AI Чат", "💬 AI Chat", "💬 AI Чат & Фото", "💬 AI Chat & Photo",
    "💬 Запитати ШІ", "💬 Ask AI", "💬 Спросить ИИ"
]))
async def cmd_ask_prompt(message: types.Message):
    lang = await get_user_language(message.from_user.id)
    await message.answer(get_text(lang, "ask_prompt"), parse_mode="Markdown")



# Всі тексти кнопок меню — щоб catch-all не перехоплював їх
_MENU_BUTTONS = [
    # uk
    "💬 AI Чат", "💬 AI Чат & Фото", "💬 Запитати ШІ", "🎬 AI Відео & HD Фото",
    "💻 AI Програміст / Код", "🎨 Генерація фото",
    "🚩 Детектив листувань & Red Flags", "🎬 Сценарій TikTok/Reels", "🎁 Лід-магніт / Гайд",
    "🚀 Партнерка & Ліміти", "💳 Поповнити / Донат", "🧹 Очистити діалог", "🌐 Змінити мову",
    "ℹ️ Допомога", "👨‍💻 Про бота", "👑 Адмін-панель", "❌ Скасувати",
    # en
    "💬 AI Chat", "💬 AI Chat & Photo", "💬 Ask AI", "🎬 AI Video & HD Photo",
    "💻 AI Developer / Code", "🎨 Generate Image",
    "🚩 Message Detective & Red Flags", "🎬 TikTok/Reels Script", "🎁 Lead Magnet / Guide",
    "🚀 Referrals & Limits", "💳 Top Up / Donate", "🧹 Clear Chat", "🌐 Change Language",
    "ℹ️ Help", "👨‍💻 About Bot", "👑 Admin Panel", "❌ Cancel",
    # ru
    "💬 AI Чат", "💬 AI Чат & Фото", "💬 Спросить ИИ", "🎬 AI Видео & HD Фото",
    "💻 AI Программист / Код", "🎨 Генерация фото",
    "🚩 Детектив переписок & Red Flags", "🎬 Сценарий TikTok/Reels", "🎁 Лид-магнит / Гайд",
    "🚀 Партнерка и Лимиты", "💳 Пополнить / Донат", "🧹 Очистить диалог", "🌐 Сменить язык",
    "ℹ️ Помощь", "👨‍💻 О боте", "👑 Админ-панель", "❌ Отмена",
]

@router.message(F.text & ~F.text.startswith("/") & ~F.text.in_(_MENU_BUTTONS))
async def handle_chat_message(message: types.Message):
    """Обробник звичайних текстових запитів до ШІ (чат + автогенерація фото та відео)."""
    user_id = message.from_user.id
    lang = await get_user_language(user_id)

    # Перевірка лімітів
    has_limit = await check_and_spend_limit(user_id)
    if not has_limit:
        bot_info = await message.bot.get_me()
        ref_link = f"https://t.me/{bot_info.username}?start=ref_{user_id}"

        out_of_limit_text = get_text(
            lang,
            "out_of_limits",
            bonus=config.referral_bonus,
            ref_link=ref_link,
            bank=config.payment_bank,
            card=config.payment_card,
            recipient=config.payment_recipient,
            tariffs=config.payment_tariffs,
        )

        await message.answer(
            out_of_limit_text,
            reply_markup=payment_options_inline(lang=lang),
            parse_mode="Markdown",
        )
        return

    is_admin = config.is_admin(user_id)

    # Автоматичне розпізнавання запиту на створення відео
    is_vid, vid_prompt = detect_video_request(message.text)
    if is_vid:
        await generate_and_send_video(message, vid_prompt, lang=lang, is_admin=is_admin)
        return

    # Автоматичне розпізнавання запиту на створення зображення (наприклад, "Намалюй кота")
    is_img, img_prompt = detect_image_request(message.text)
    if is_img:
        await generate_and_send_image(message, img_prompt, lang=lang, is_admin=is_admin, is_hd=True)
        return

    # Звичайний текстовий запит до ШІ з пам'яттю діалогу
    await message.bot.send_chat_action(chat_id=message.chat.id, action="typing")
    reply = await ask_ai(user_id, message.text, lang=lang)
    await send_ai_response(message, reply)
