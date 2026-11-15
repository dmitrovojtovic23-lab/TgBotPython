import logging
from aiogram import Router, F, types
from aiogram.filters import Command
from aiogram.exceptions import TelegramBadRequest
from config.settings import config
from database.db import get_admin_stats, give_user_bonus
from utils.telegram_helpers import escape_md

logger = logging.getLogger(__name__)
router = Router()


@router.message(Command("myid"))
@router.message(Command("id"))
async def cmd_myid(message: types.Message):
    """Швидкий перегляд свого Telegram ID та статусу."""
    user_id = message.from_user.id
    is_admin = config.is_admin(user_id)
    status = "👑 **Адміністратор (повний безліміт)**" if is_admin else "👤 Користувач"
    uname_raw = message.from_user.username
    uname_str = f"@{escape_md(uname_raw)}" if uname_raw else "не встановлено"

    text = (
        f"🆔 **Ваш Telegram ID:** `{user_id}`\n"
        f"🏷 **Username:** {uname_str}\n"
        f"🔰 **Статус:** {status}"
    )
    try:
        await message.answer(text, parse_mode="Markdown")
    except TelegramBadRequest:
        await message.answer(text, parse_mode=None)


@router.message(F.text.in_(["👑 Адмін-панель", "👑 Admin Panel", "👑 Админ-панель"]))
@router.message(Command("admin"))
async def cmd_admin_panel(message: types.Message):
    """Головне меню адмін-панелі."""
    user_id = message.from_user.id
    if not config.is_admin(user_id):
        await message.answer("⛔️ У вас немає прав доступу до цієї панелі.")
        return

    stats = await get_admin_stats()
    admin_list = ", ".join([f"`{aid}`" for aid in config.admin_id_list])

    recent_text = ""
    for r in stats["recent_users"]:
        raw_u = r["username"]  # sqlite3.Row не підтримує .get(), тільки []
        uname = f"@{escape_md(raw_u)}" if raw_u else "без юзернейму"
        recent_text += f"• `{r['user_id']}` ({uname}) — {r['created_at'][:16]}\n"

    text = (
        "👑 **Адміністративна панель керування**\n\n"
        "📊 **Загальна статистика бота:**\n"
        f"• Всього зареєстровано: **{stats['total_users']} користувачів**\n"
        f"• Активних сьогодні: **{stats['active_today']}**\n"
        f"• Залучено за рефералками: **{stats['total_refs']}**\n"
        f"• Всього реплік у базі: **{stats['total_msgs']}**\n\n"
        f"👥 **Список адміністраторів:**\n{admin_list}\n\n"
        f"🆕 **Останні користувачі:**\n{recent_text or 'Немає записів'}\n"
        "⚙️ **Корисні адмін-команди:**\n"
        "• `/give <ID> <кількість>` — нарахувати бонусні запити користувачу\n"
        "• `/billing` — інструкція з підключення картки до AI-провайдерів"
    )
    try:
        await message.answer(text, parse_mode="Markdown")
    except TelegramBadRequest as e:
        logger.warning(f"Помилка форматування розмітки в адмін-панелі: {e}. Відправляю чистим текстом...")
        await message.answer(text, parse_mode=None)


@router.message(Command("give"))
async def cmd_give(message: types.Message):
    """Команда для нарахування бонусів: /give 123456789 20"""
    user_id = message.from_user.id
    if not config.is_admin(user_id):
        return

    parts = message.text.strip().split()
    if len(parts) != 3:
        await message.answer(
            "Формат команди:\n`/give <user_id> <кількість>`\nПриклад: `/give 7509138519 50`",
            parse_mode="Markdown"
        )
        return

    try:
        target_id = int(parts[1])
        amount = int(parts[2])
    except ValueError:
        await message.answer("❌ ID та кількість мають бути цілими числами.")
        return

    success = await give_user_bonus(target_id, amount)
    if success:
        await message.answer(f"✅ Успішно нараховано **+{amount} запитів** для користувача `{target_id}`!", parse_mode="Markdown")
        try:
            await message.bot.send_message(
                chat_id=target_id,
                text=f"🎁 **Вам нараховано +{amount} бонусних запитів від адміністратора!**",
                parse_mode="Markdown"
            )
        except Exception:
            pass
    else:
        await message.answer(f"❌ Користувача з ID `{target_id}` не знайдено в базі даних бота.")


@router.message(Command("billing"))
async def cmd_billing(message: types.Message):
    """Інформація про підключення банківської картки."""
    if not config.is_admin(message.from_user.id):
        return

    text = (
        "💳 **Підключення банківської картки ($2) до ШІ-провайдерів:**\n\n"
        "**1. Варіант Groq (Поточний провайдер — швидкий і дуже дешевий):**\n"
        "• Перейдіть у [console.groq.com/settings/billing](https://console.groq.com/settings/billing)\n"
        "• Натисніть **Add Payment Method** та прив'яжіть картку (Visa/Mastercard будь-якого українського банку).\n"
        "• За $2 ви отримаєте сотні тисяч запитів без жорстких лімітів швидкості!\n\n"
        "**2. Варіант OpenRouter (Всі моделі світу в одному місці):**\n"
        "• Сайт: [openrouter.ai/settings/credits](https://openrouter.ai/settings/credits)\n"
        "• Поповнюєте баланс на $2-$5 карткою або криптою.\n"
        "• Замінюєте в `.env`:\n"
        "  `AI_BASE_URL=https://openrouter.ai/api/v1`\n"
        "  `AI_API_KEY=sk-or-v1-...`\n"
        "  `AI_MODEL=deepseek/deepseek-chat` (або `openai/gpt-4o-mini`, `anthropic/claude-3.5-haiku`)\n\n"
        "**3. Варіант OpenAI:**\n"
        "• [platform.openai.com/settings/organization/billing](https://platform.openai.com/settings/organization/billing) (мінімум $5)."
    )
    await message.answer(text, parse_mode="Markdown")
