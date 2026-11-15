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
    """Кнопки під інформацією про оплату: Telegram Stars + Чек на картку."""
    stars_50_text = {
        "uk": "⭐️ 50 Stars (+50)",
        "en": "⭐️ 50 Stars (+50)",
        "ru": "⭐️ 50 Stars (+50)"
    }.get(lang, "⭐️ 50 Stars (+50)")

    stars_150_text = {
        "uk": "⭐️ 150 Stars (+200)",
        "en": "⭐️ 150 Stars (+200)",
        "ru": "⭐️ 150 Stars (+200)"
    }.get(lang, "⭐️ 150 Stars (+200)")

    stars_300_text = {
        "uk": "⭐️ 300 Stars (💎 Безліміт)",
        "en": "⭐️ 300 Stars (💎 Unlimited)",
        "ru": "⭐️ 300 Stars (💎 Безлимит)"
    }.get(lang, "⭐️ 300 Stars (💎 Unlimited)")

    btn_text = get_text(lang, "btn_send_receipt")
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=stars_50_text, callback_data="buy_stars_50"),
                InlineKeyboardButton(text=stars_150_text, callback_data="buy_stars_150")
            ],
            [
                InlineKeyboardButton(text=stars_300_text, callback_data="buy_stars_300")
            ],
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


def media_studio_inline_keyboard(lang: str = "uk") -> InlineKeyboardMarkup:
    """Інлайн-меню вибору: AI Відео або Ultra HD Фото."""
    btn_video = {
        "uk": "🎬 Згенерувати AI Відео",
        "en": "🎬 Generate AI Video",
        "ru": "🎬 Сгенерировать AI Видео"
    }.get(lang, "🎬 Generate AI Video")

    btn_photo = {
        "uk": "🎨 Ultra HD Фото (Без водяного знака)",
        "en": "🎨 Ultra HD Photo (No Watermark)",
        "ru": "🎨 Ultra HD Фото (Без водяного знака)"
    }.get(lang, "🎨 Ultra HD Photo (No Watermark)")

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=btn_video, callback_data="media_mode_video")],
            [InlineKeyboardButton(text=btn_photo, callback_data="media_mode_photo")]
        ]
    )
