import logging
from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from config.settings import config
from database.db import give_user_bonus, get_user_language
from keyboards.inline import payment_options_inline, admin_approval_inline
from keyboards.reply import cancel_keyboard, main_menu_keyboard
from utils.i18n import get_text
from utils.telegram_helpers import escape_md

logger = logging.getLogger(__name__)
router = Router()


class PaymentStates(StatesGroup):
    waiting_for_receipt = State()


CANCEL_WORDS = ["❌ Скасувати", "❌ Cancel", "❌ Отмена"]


@router.message(F.text.in_(["💳 Поповнити / Донат", "💳 Top Up / Donate", "💳 Пополнить / Донат"]))
async def show_payment_menu(message: types.Message):
    """Показ реквізитів для оплати."""
    lang = await get_user_language(message.from_user.id)
    text = get_text(
        lang,
        "payment_info",
        bank=config.payment_bank,
        card=config.payment_card,
        recipient=config.payment_recipient,
        tariffs=config.payment_tariffs
    )
    await message.answer(
        text,
        reply_markup=payment_options_inline(lang=lang),
        parse_mode="Markdown"
    )


@router.callback_query(F.data == "send_receipt")
async def ask_for_receipt(callback: types.CallbackQuery, state: FSMContext):
    """Запит на надання квитанції про оплату."""
    lang = await get_user_language(callback.from_user.id)
    await state.set_state(PaymentStates.waiting_for_receipt)
    await callback.message.answer(
        get_text(lang, "receipt_request"),
        reply_markup=cancel_keyboard(lang=lang),
        parse_mode="Markdown"
    )
    await callback.answer()


@router.message(PaymentStates.waiting_for_receipt, F.photo)
async def process_receipt_photo(message: types.Message, state: FSMContext):
    """Обробка надісланого фото чека."""
    await state.clear()
    user = message.from_user
    # Екрануємо username щоб уникнути помилки Markdown парсера
    uname_safe = escape_md(user.username) if user.username else None
    username = f"@{uname_safe}" if uname_safe else escape_md(user.full_name or str(user.id))
    lang = await get_user_language(user.id)

    photo_id = message.photo[-1].file_id
    caption = escape_md(message.caption or "Без опису")

    admin_text = (
        "🔔 **Новий чек про оплату!**\n"
        f"👤 Користувач: {username} (ID: `{user.id}`)\n"
        f"📝 Коментар: {caption}"
    )

    # Відправляємо кожному адміністратору
    for admin_id in config.admin_id_list:
        try:
            await message.bot.send_photo(
                chat_id=admin_id,
                photo=photo_id,
                caption=admin_text,
                reply_markup=admin_approval_inline(user.id),
                parse_mode="Markdown"
            )
        except Exception as e:
            logger.error(f"Не вдалося надіслати чек адміну {admin_id}: {e}")

    is_admin = config.is_admin(user.id)
    await message.answer(
        get_text(lang, "receipt_received"),
        reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
        parse_mode="Markdown"
    )


@router.message(PaymentStates.waiting_for_receipt, F.text)
async def process_receipt_text(message: types.Message, state: FSMContext):
    """Обробка текстового підтвердження оплати."""
    lang = await get_user_language(message.from_user.id)
    is_admin = config.is_admin(message.from_user.id)

    if message.text in CANCEL_WORDS:
        await state.clear()
        await message.answer(get_text(lang, "action_cancelled"), reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang))
        return

    await state.clear()
    user = message.from_user
    uname_safe = escape_md(user.username) if user.username else None
    username = f"@{uname_safe}" if uname_safe else escape_md(user.full_name or str(user.id))
    msg_safe = escape_md(message.text or "")

    admin_text = (
        "🔔 **Нове текстове повідомлення про оплату!**\n"
        f"👤 Користувач: {username} (ID: `{user.id}`)\n"
        f"💬 Текст: {msg_safe}"
    )

    for admin_id in config.admin_id_list:
        try:
            await message.bot.send_message(
                chat_id=admin_id,
                text=admin_text,
                reply_markup=admin_approval_inline(user.id),
                parse_mode="Markdown"
            )
        except Exception as e:
            logger.error(f"Не вдалося надіслати повідомлення адміну {admin_id}: {e}")

    await message.answer(
        get_text(lang, "receipt_received"),
        reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
        parse_mode="Markdown"
    )


# --- Обробка кнопок адміністратора (Схвалення / Відхилення) ---

@router.callback_query(F.data.startswith("pay_appr_50_"))
async def approve_payment_50(callback: types.CallbackQuery):
    if not config.is_admin(callback.from_user.id):
        await callback.answer("⛔️ Лише для адміністратора", show_alert=True)
        return

    target_user_id = int(callback.data.replace("pay_appr_50_", ""))
    await give_user_bonus(target_user_id, 50)

    try:
        user_lang = await get_user_language(target_user_id)
        msg = {
            "uk": "🎉 **Оплату підтверджено!**\nВам нараховано **+50 запитів**. Дякуємо за підтримку!",
            "en": "🎉 **Payment approved!**\nYou received **+50 requests**. Thank you for your support!",
            "ru": "🎉 **Оплата подтверждена!**\nВам начислено **+50 запросов**. Спасибо за поддержку!"
        }.get(user_lang, "🎉 Оплату підтверджено! +50 запитів.")
        await callback.bot.send_message(chat_id=target_user_id, text=msg, parse_mode="Markdown")
    except Exception as e:
        logger.warning(f"Не вдалося надіслати сповіщення користувачу {target_user_id}: {e}")

    admin_name = callback.from_user.username or callback.from_user.first_name
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.reply(f"✅ Оплату підтверджено: нараховано +50 запитів для `{target_user_id}` (адмін: @{admin_name})", parse_mode="Markdown")
    await callback.answer("Успішно нараховано +50 запитів!")


@router.callback_query(F.data.startswith("pay_appr_inf_"))
async def approve_payment_infinite(callback: types.CallbackQuery):
    if not config.is_admin(callback.from_user.id):
        await callback.answer("⛔️ Лише для адміністратора", show_alert=True)
        return

    target_user_id = int(callback.data.replace("pay_appr_inf_", ""))
    await give_user_bonus(target_user_id, 99999)

    try:
        user_lang = await get_user_language(target_user_id)
        msg = {
            "uk": "💎 **Оплату підтверджено!**\nВам активовано **БЕЗЛІМІТНИЙ доступ** до всіх функцій бота! Дякуємо!",
            "en": "💎 **Payment approved!**\nYou now have **UNLIMITED access** to all bot features! Thank you!",
            "ru": "💎 **Оплата подтверждена!**\nВам активирован **БЕЗЛИМИТНЫЙ доступ** ко всем функциям бота! Спасибо!"
        }.get(user_lang, "💎 Оплату підтверджено! Безліміт активовано.")
        await callback.bot.send_message(chat_id=target_user_id, text=msg, parse_mode="Markdown")
    except Exception as e:
        logger.warning(f"Не вдалося надіслати сповіщення користувачу {target_user_id}: {e}")

    admin_name = callback.from_user.username or callback.from_user.first_name
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.reply(f"💎 Оплату підтверджено: активовано БЕЗЛІМІТ для `{target_user_id}` (адмін: @{admin_name})", parse_mode="Markdown")
    await callback.answer("Успішно активовано безліміт!")


@router.callback_query(F.data.startswith("pay_reject_"))
async def reject_payment(callback: types.CallbackQuery):
    if not config.is_admin(callback.from_user.id):
        await callback.answer("⛔️ Лише для адміністратора", show_alert=True)
        return

    target_user_id = int(callback.data.replace("pay_reject_", ""))

    try:
        user_lang = await get_user_language(target_user_id)
        msg = {
            "uk": "❌ **На жаль, оплату не вдалося підтвердити.**\nПеревірте коректність платежу або зверніться до адміністратора.",
            "en": "❌ **Payment could not be verified.**\nPlease check your transaction details or contact support.",
            "ru": "❌ **К сожалению, оплату не удалось подтвердить.**\nПроверьте реквизиты платежа или свяжитесь с поддержкой."
        }.get(user_lang, "❌ Оплату не підтверджено.")
        await callback.bot.send_message(chat_id=target_user_id, text=msg, parse_mode="Markdown")
    except Exception as e:
        logger.warning(f"Не вдалося повідомити користувача {target_user_id}: {e}")

    admin_name = callback.from_user.username or callback.from_user.first_name
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.reply(f"❌ Запит відхилено для `{target_user_id}` (адмін: @{admin_name})", parse_mode="Markdown")
    await callback.answer("Запит відхилено.")
