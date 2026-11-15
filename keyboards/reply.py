from aiogram.types import ReplyKeyboardMarkup, KeyboardButton
from utils.i18n import get_text


def main_menu_keyboard(is_admin: bool = False, lang: str = "uk") -> ReplyKeyboardMarkup:
    """Головне меню бота з підтримкою мов."""
    rows = [
        [
            KeyboardButton(text=get_text(lang, "btn_chat")),
            KeyboardButton(text=get_text(lang, "btn_media"))
        ],
        [
            KeyboardButton(text=get_text(lang, "btn_code")),
            KeyboardButton(text=get_text(lang, "btn_radar"))
        ],
        [
            KeyboardButton(text=get_text(lang, "btn_viral")),
            KeyboardButton(text=get_text(lang, "btn_lead_magnet"))
        ],
        [
            KeyboardButton(text=get_text(lang, "btn_referral")),
            KeyboardButton(text=get_text(lang, "btn_payment"))
        ],
        [
            KeyboardButton(text=get_text(lang, "btn_clear")),
            KeyboardButton(text=get_text(lang, "btn_lang"))
        ]
    ]

    if is_admin:
        rows.append([
            KeyboardButton(text=get_text(lang, "btn_about")),
            KeyboardButton(text=get_text(lang, "btn_admin"))
        ])
    else:
        rows.append([
            KeyboardButton(text=get_text(lang, "btn_about"))
        ])

    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        input_field_placeholder="Оберіть дію або запитайте що завгодно..."
    )


def cancel_keyboard(lang: str = "uk") -> ReplyKeyboardMarkup:
    """Клавіатура скасування дії."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_text(lang, "btn_cancel"))]
        ],
        resize_keyboard=True
    )
