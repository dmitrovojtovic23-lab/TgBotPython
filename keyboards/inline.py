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
