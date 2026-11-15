from aiogram import Router, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from keyboards.reply import main_menu_keyboard, cancel_keyboard
from keyboards.inline import payment_options_inline
from services.ai_service import generate_viral_script, generate_lead_magnet, analyze_red_flags, generate_code
from database.db import check_and_spend_limit, get_user_language
from config.settings import config
from utils.i18n import get_text
from utils.telegram_helpers import send_ai_response

router = Router()


class ContentGenStates(StatesGroup):
    waiting_for_script_topic = State()
    waiting_for_leadmagnet_topic = State()
    waiting_for_radar_message = State()
    waiting_for_code_task = State()


CANCEL_WORDS = ["❌ Скасувати", "❌ Cancel", "❌ Отмена"]


@router.message(F.text.in_(CANCEL_WORDS))
async def process_cancel(message: types.Message, state: FSMContext):
    await state.clear()
    lang = await get_user_language(message.from_user.id)
    is_admin = config.is_admin(message.from_user.id)
    await message.answer(get_text(lang, "action_cancelled"), reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang))


@router.message(F.text.in_(["🎬 Сценарій TikTok/Reels", "🎬 TikTok/Reels Script", "🎬 Сценарий TikTok/Reels"]))
async def start_viral_script(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lang = await get_user_language(user_id)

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
            parse_mode="Markdown"
        )
        return

    await state.set_state(ContentGenStates.waiting_for_script_topic)
    await message.answer(
        get_text(lang, "viral_input_prompt"),
        reply_markup=cancel_keyboard(lang=lang),
        parse_mode="Markdown"
    )


@router.message(ContentGenStates.waiting_for_script_topic)
async def process_viral_topic(message: types.Message, state: FSMContext):
    lang = await get_user_language(message.from_user.id)
    if message.text in CANCEL_WORDS:
        await process_cancel(message, state)
        return

    await state.clear()
    await message.answer(get_text(lang, "generating_wait"))
    await message.bot.send_chat_action(chat_id=message.chat.id, action="typing")

    script = await generate_viral_script(message.text, user_id=message.from_user.id, lang=lang)
    is_admin = config.is_admin(message.from_user.id)
    await send_ai_response(message, script, reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang))


@router.message(F.text.in_(["🎁 Лід-магніт / Гайд", "🎁 Lead Magnet / Guide", "🎁 Лид-магнит / Гайд"]))
async def start_lead_magnet(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lang = await get_user_language(user_id)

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
            parse_mode="Markdown"
        )
        return

    await state.set_state(ContentGenStates.waiting_for_leadmagnet_topic)
    await message.answer(
        get_text(lang, "lead_magnet_input_prompt"),
        reply_markup=cancel_keyboard(lang=lang),
        parse_mode="Markdown"
    )


@router.message(ContentGenStates.waiting_for_leadmagnet_topic)
async def process_lead_magnet_topic(message: types.Message, state: FSMContext):
    lang = await get_user_language(message.from_user.id)
    if message.text in CANCEL_WORDS:
        await process_cancel(message, state)
        return

    await state.clear()
    await message.answer(get_text(lang, "generating_wait"))
    await message.bot.send_chat_action(chat_id=message.chat.id, action="typing")

    lead_magnet = await generate_lead_magnet(message.text, user_id=message.from_user.id, lang=lang)
    is_admin = config.is_admin(message.from_user.id)
    await send_ai_response(message, lead_magnet, reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang))


@router.message(F.text.in_(["🚩 Детектив листувань & Red Flags", "🚩 Message Detective & Red Flags", "🚩 Детектив переписок & Red Flags"]))
@router.message(Command("radar"))
@router.message(Command("redflags"))
async def start_radar_analysis(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lang = await get_user_language(user_id)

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
            parse_mode="Markdown"
        )
        return

    await state.set_state(ContentGenStates.waiting_for_radar_message)
    await message.answer(
        get_text(lang, "radar_input_prompt"),
        reply_markup=cancel_keyboard(lang=lang),
        parse_mode="Markdown"
    )


@router.message(ContentGenStates.waiting_for_radar_message)
async def process_radar_message(message: types.Message, state: FSMContext):
    lang = await get_user_language(message.from_user.id)
    if message.text in CANCEL_WORDS:
        await process_cancel(message, state)
        return

    await state.clear()
    await message.answer(get_text(lang, "radar_wait"), parse_mode="Markdown")
    await message.bot.send_chat_action(chat_id=message.chat.id, action="typing")

    analysis = await analyze_red_flags(message.text, user_id=message.from_user.id, lang=lang)
    is_admin = config.is_admin(message.from_user.id)
    await send_ai_response(message, analysis, reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang))


@router.message(F.text.in_(["💻 AI Програміст / Код", "💻 AI Developer / Code", "💻 AI Программист / Код"]))
@router.message(Command("code"))
@router.message(Command("coder"))
@router.message(Command("devcode"))
async def start_code_task(message: types.Message, state: FSMContext):
    """Обробник виклику режиму AI Програміста."""
    user_id = message.from_user.id
    lang = await get_user_language(user_id)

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
            parse_mode="Markdown"
        )
        return

    await state.set_state(ContentGenStates.waiting_for_code_task)
    await message.answer(
        get_text(lang, "code_input_prompt"),
        reply_markup=cancel_keyboard(lang=lang),
        parse_mode="Markdown"
    )


@router.message(ContentGenStates.waiting_for_code_task)
async def process_code_task(message: types.Message, state: FSMContext):
    """Обробка запиту до AI Програміста."""
    lang = await get_user_language(message.from_user.id)
    if message.text in CANCEL_WORDS:
        await process_cancel(message, state)
        return

    await state.clear()
    await message.answer(get_text(lang, "code_generating_wait"), parse_mode="Markdown")
    await message.bot.send_chat_action(chat_id=message.chat.id, action="typing")

    code_res = await generate_code(message.text, user_id=message.from_user.id, lang=lang)
    is_admin = config.is_admin(message.from_user.id)
    await send_ai_response(message, code_res, reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang))
