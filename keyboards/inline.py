import urllib.parse
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from utils.i18n import get_text, SUPPORTED_LANGUAGES


def language_inline_keyboard() -> InlineKeyboardMarkup:
    """Кнопки вибору мови інтерфейсу."""
    buttons = [
        [InlineKeyboardButton(text=name, callback_data=f"set_lang_{code}")]
        for code, name in SUPPORTED_LANGUAGES.items()
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def payment_options_inline(lang: str = "uk") -> InlineKeyboardMarkup:
    """Кнопки під інформацією про оплату."""
    btn_text = get_text(lang, "btn_send_receipt")
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=btn_text, callback_data="send_receipt")
            ]
        ]
    )


def admin_approval_inline(user_id: int) -> InlineKeyboardMarkup:
    """Кнопки схвалення платежу для адміністратора."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Схвалити (+50)", callback_data=f"pay_appr_50_{user_id}"),
                InlineKeyboardButton(text="💎 Безліміт (+9999)", callback_data=f"pay_appr_inf_{user_id}")
            ],
            [
                InlineKeyboardButton(text="❌ Відхилити", callback_data=f"pay_reject_{user_id}")
            ]
        ]
    )


def about_inline_keyboard(lang: str = "uk", bot_username: str = "") -> InlineKeyboardMarkup:
    """Інлайн-кнопки для розділу 'Про бота'."""
    share_text = get_text(lang, "share_text")
    share_url = (
        f"https://t.me/share/url?url=https://t.me/{bot_username}&text={urllib.parse.quote(share_text)}"
        if bot_username
        else "https://t.me"
    )

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=get_text(lang, "btn_contact_dev"), url="https://t.me/dimqqka"),
                InlineKeyboardButton(text=get_text(lang, "btn_contact_co_dev"), url="https://t.me/arsenq0")
            ],
            [
                InlineKeyboardButton(text=get_text(lang, "btn_share_bot"), url=share_url)
            ]
        ]
    )
