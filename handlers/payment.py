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


# --- Оплата Telegram Stars (міжнародні платежі) ---

@router.callback_query(F.data.in_(["buy_stars_50", "buy_stars_150", "buy_stars_300"]))
async def process_buy_stars(callback: types.CallbackQuery):
    """Створення та надсилання рахунку на оплату через Telegram Stars."""
    lang = await get_user_language(callback.from_user.id)
    payload = callback.data

    packages = {
        "buy_stars_50": {
            "stars": 50,
            "title": {
                "uk": "⭐️ +50 AI Запитів",
                "en": "⭐️ +50 AI Requests",
                "ru": "⭐️ +50 AI Запросов"
            },
            "desc": {
                "uk": "Миттєве поповнення балансу бота на 50 запитів через Telegram Stars.",
                "en": "Instant bot top up for 50 requests using Telegram Stars.",
                "ru": "Мгновенное пополнение баланса бота на 50 запросов через Telegram Stars."
            }
        },
        "buy_stars_150": {
            "stars": 150,
            "title": {
                "uk": "⭐️ +200 AI Запитів (Вигідно)",
                "en": "⭐️ +200 AI Requests (Best Value)",
                "ru": "⭐️ +200 AI Запросов (Выгодно)"
            },
            "desc": {
                "uk": "Поповнення на 200 запитів з бонусом через Telegram Stars.",
                "en": "Top up for 200 requests with bonus via Telegram Stars.",
                "ru": "Пополнение на 200 запросов с бонусом через Telegram Stars."
            }
        },
        "buy_stars_300": {
            "stars": 300,
            "title": {
                "uk": "💎 Повний Безліміт",
                "en": "💎 Full Unlimited Access",
                "ru": "💎 Полный Безлимит"
            },
            "desc": {
                "uk": "Необмежений доступ до всіх функцій бота без жодних лімітів!",
                "en": "Unlimited access to all bot features without any limits!",
                "ru": "Неограниченный доступ ко всем функциям бота без каких-либо лимитов!"
            }
        }
    }

    pkg = packages.get(payload)
    if not pkg:
        await callback.answer("Пакет не знайдено", show_alert=True)
        return

    title = pkg["title"].get(lang, pkg["title"]["uk"])
    desc = pkg["desc"].get(lang, pkg["desc"]["uk"])

    try:
        await callback.bot.send_invoice(
            chat_id=callback.from_user.id,
            title=title,
            description=desc,
            payload=payload,
            currency="XTR",
            prices=[types.LabeledPrice(label=title, amount=pkg["stars"])],
            provider_token=None
        )
    except Exception as e:
        logger.error(f"Помилка створення Stars інвойсу: {e}")
        await callback.message.answer("❌ Не вдалося створити рахунок на оплату зірками. Спробуйте пізніше.")

    await callback.answer()


@router.pre_checkout_query()
async def process_pre_checkout_query(pre_checkout_query: types.PreCheckoutQuery):
    """Підтвердження готовності прийняти платіж Telegram Stars."""
    await pre_checkout_query.answer(ok=True)


@router.message(F.successful_payment)
async def process_successful_payment(message: types.Message):
    """Обробка успішної оплати Telegram Stars."""
    pm = message.successful_payment
    user_id = message.from_user.id
    payload = pm.invoice_payload
    stars_amount = pm.total_amount
    lang = await get_user_language(user_id)
    is_admin = config.is_admin(user_id)

    # Визначаємо нарахований бонус
    if payload == "buy_stars_50":
        bonus = 50
        is_infinite = False
    elif payload == "buy_stars_150":
        bonus = 200
        is_infinite = False
    elif payload == "buy_stars_300":
        bonus = 99999
        is_infinite = True
    else:
        bonus = stars_amount
        is_infinite = False

    await give_user_bonus(user_id, bonus)

    if is_infinite:
        success_text = {
            "uk": "💎 **Оплату успішно здійснено!**\nВам активовано **БЕЗЛІМІТНИЙ доступ** до всіх функцій бота! Дякуємо за підтримку!",
            "en": "💎 **Payment successful!**\nYou now have **UNLIMITED access** to all bot features! Thank you for your support!",
            "ru": "💎 **Оплата успешно завершена!**\nВам активирован **БЕЗЛИМИТНЫЙ доступ** ко всем функциям бота! Спасибо за поддержку!"
        }.get(lang, "💎 Оплату успішно здійснено! Безліміт активовано.")
    else:
        success_text = {
            "uk": f"🎉 **Оплату успішно здійснено!**\nВам нараховано **+{bonus} запитів**. Дякуємо за покупку!",
            "en": f"🎉 **Payment successful!**\nYou received **+{bonus} requests**. Thank you for your purchase!",
            "ru": f"🎉 **Оплата успешно завершена!**\nВам начислено **+{bonus} запросов**. Спасибо за покупку!"
        }.get(lang, f"🎉 Оплату успішно здійснено! Нараховано +{bonus} запитів.")

    await message.answer(
        success_text,
        reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
        parse_mode="Markdown"
    )

    # Сповіщення адміністраторам
    uname_safe = escape_md(message.from_user.username) if message.from_user.username else None
    username_str = f"@{uname_safe}" if uname_safe else escape_md(message.from_user.full_name or str(user_id))

    admin_notify = (
        "⭐️ **Нова автоматична оплата Telegram Stars!**\n"
        f"👤 Користувач: {username_str} (ID: `{user_id}`)\n"
        f"⭐️ Оплачено: **{stars_amount} Stars**\n"
        f"📦 Пакет: `{payload}` (+{bonus} запитів)\n"
        f"🆔 Charge ID: `{pm.telegram_payment_charge_id}`"
    )

    for admin_id in config.admin_id_list:
        try:
            await message.bot.send_message(
                chat_id=admin_id,
                text=admin_notify,
                parse_mode="Markdown"
            )
        except Exception as e:
            logger.error(f"Не вдалося сповістити адміна {admin_id} про Stars: {e}")


# --- Ручна оплата на картку з чеками ---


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
