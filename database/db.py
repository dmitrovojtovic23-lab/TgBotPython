import aiosqlite
from datetime import date
from config.settings import config


async def init_db():
    """Ініціалізація таблиць SQLite."""
    async with aiosqlite.connect(config.resolved_db_path) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                referrer_id INTEGER,
                bonus_requests INTEGER DEFAULT 0,
                used_today INTEGER DEFAULT 0,
                last_active DATE,
                language TEXT DEFAULT 'uk',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Автоматична міграція для існуючих БД: перевірка наявності поля language
        async with db.execute("PRAGMA table_info(users)") as cur:
            columns = [row[1] for row in await cur.fetchall()]
            if "language" not in columns:
                await db.execute("ALTER TABLE users ADD COLUMN language TEXT DEFAULT 'uk'")

        await db.execute("""
            CREATE TABLE IF NOT EXISTS messages_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                role TEXT,
                content TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()


async def get_or_create_user(user_id: int, username: str = None, referrer_id: int = None):
    """Створює або отримує користувача з обробкою реферальної програми та оновлення лімітів."""
    today = date.today().isoformat()
    async with aiosqlite.connect(config.resolved_db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cursor:
            user = await cursor.fetchone()

        if not user:
            valid_referrer = None
            if referrer_id and referrer_id != user_id:
                async with db.execute("SELECT user_id FROM users WHERE user_id = ?", (referrer_id,)) as cur:
                    if await cur.fetchone():
                        valid_referrer = referrer_id

            await db.execute(
                """INSERT INTO users (user_id, username, referrer_id, bonus_requests, used_today, last_active, language)
                   VALUES (?, ?, ?, 0, 0, ?, 'uk')""",
                (user_id, username, valid_referrer, today),
            )

            # Нарахування бонусів рефереру
            if valid_referrer:
                await db.execute(
                    "UPDATE users SET bonus_requests = bonus_requests + ? WHERE user_id = ?",
                    (config.referral_bonus, valid_referrer),
                )
            await db.commit()

            async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cursor:
                return await cursor.fetchone(), (valid_referrer is not None)

        # Оновлення щоденного ліміту при новому дні
        if user["last_active"] != today:
            await db.execute(
                "UPDATE users SET used_today = 0, last_active = ? WHERE user_id = ?",
                (today, user_id),
            )
            await db.commit()
            async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cursor:
                user = await cursor.fetchone()

        return user, False


async def check_and_spend_limit(user_id: int) -> bool:
    """Перевіряє, чи є в користувача доступні запити, і списує 1 запит.
    Адміністратори мають повний безліміт і запити не списуються."""
    if config.is_admin(user_id):
        return True

    async with aiosqlite.connect(config.resolved_db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cur:
            user = await cur.fetchone()
            if not user:
                return False

            if user["used_today"] < config.daily_free_limit:
                await db.execute("UPDATE users SET used_today = used_today + 1 WHERE user_id = ?", (user_id,))
                await db.commit()
                return True
            elif user["bonus_requests"] > 0:
                await db.execute("UPDATE users SET bonus_requests = bonus_requests - 1 WHERE user_id = ?", (user_id,))
                await db.commit()
                return True
            return False


async def add_chat_history(user_id: int, role: str, content: str):
    """Збереження репліки в історію."""
    async with aiosqlite.connect(config.resolved_db_path) as db:
        await db.execute(
            "INSERT INTO messages_history (user_id, role, content) VALUES (?, ?, ?)",
            (user_id, role, content),
        )
        await db.commit()


async def get_recent_history(user_id: int, limit: int = 20):
    """Отримання останніх повідомлень для контексту ШІ."""
    async with aiosqlite.connect(config.resolved_db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT role, content FROM (
                   SELECT role, content, id FROM messages_history
                   WHERE user_id = ? ORDER BY id DESC LIMIT ?
               ) ORDER BY id ASC""",
            (user_id, limit),
        ) as cur:
            rows = await cur.fetchall()
            return [{"role": r["role"], "content": r["content"]} for r in rows]


async def clear_chat_history(user_id: int):
    """Очищення історії діалогу."""
    async with aiosqlite.connect(config.resolved_db_path) as db:
        await db.execute("DELETE FROM messages_history WHERE user_id = ?", (user_id,))
        await db.commit()


async def get_referral_stats(user_id: int):
    """Отримання статистики користувача: запрошено друзів, залишок лімітів."""
    async with aiosqlite.connect(config.resolved_db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT COUNT(*) as count FROM users WHERE referrer_id = ?", (user_id,)) as cur:
            res = await cur.fetchone()
            refs_count = res["count"] if res else 0

        async with db.execute("SELECT bonus_requests, used_today FROM users WHERE user_id = ?", (user_id,)) as cur:
            u = await cur.fetchone()
            bonus = u["bonus_requests"] if u else 0
            used = u["used_today"] if u else 0

        left_today = max(0, config.daily_free_limit - used)
        return refs_count, bonus, left_today


async def get_admin_stats():
    """Отримання розширеної статистики для адмін-панелі."""
    today = date.today().isoformat()
    async with aiosqlite.connect(config.resolved_db_path) as db:
        db.row_factory = aiosqlite.Row

        # Загальна кількість користувачів
        async with db.execute("SELECT COUNT(*) as total FROM users") as cur:
            res = await cur.fetchone()
            total_users = res["total"] if res else 0

        # Активні користувачі сьогодні
        async with db.execute("SELECT COUNT(*) as active FROM users WHERE last_active = ?", (today,)) as cur:
            res = await cur.fetchone()
            active_today = res["active"] if res else 0

        # Кількість реферальних запрошень
        async with db.execute("SELECT COUNT(*) as refs FROM users WHERE referrer_id IS NOT NULL") as cur:
            res = await cur.fetchone()
            total_refs = res["refs"] if res else 0

        # Загальна кількість повідомлень в історії
        async with db.execute("SELECT COUNT(*) as msgs FROM messages_history") as cur:
            res = await cur.fetchone()
            total_msgs = res["msgs"] if res else 0

        # Останні зареєстровані користувачі
        async with db.execute(
            "SELECT user_id, username, created_at FROM users ORDER BY created_at DESC LIMIT 5"
        ) as cur:
            recent_rows = await cur.fetchall()
            recent_users = [
                {
                    "user_id": r["user_id"],
                    "username": r["username"],
                    "created_at": r["created_at"],
                }
                for r in recent_rows
            ]

        return {
            "total_users": total_users,
            "active_today": active_today,
            "total_refs": total_refs,
            "total_msgs": total_msgs,
            "recent_users": recent_users,
        }


async def give_user_bonus(target_user_id: int, amount: int) -> bool:
    """Нарахування бонусних запитів користувачу."""
    async with aiosqlite.connect(config.resolved_db_path) as db:
        async with db.execute("SELECT user_id FROM users WHERE user_id = ?", (target_user_id,)) as cur:
            if not await cur.fetchone():
                return False
        await db.execute(
            "UPDATE users SET bonus_requests = bonus_requests + ? WHERE user_id = ?",
            (amount, target_user_id),
        )
        await db.commit()
        return True


async def get_user_language(user_id: int) -> str:
    """Отримання мови користувача (за замовчуванням 'uk')."""
    async with aiosqlite.connect(config.resolved_db_path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT language FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            if row and row["language"]:
                return row["language"]
    return "uk"


async def set_user_language(user_id: int, lang: str):
    """Збереження вибраної мови користувача."""
    async with aiosqlite.connect(config.resolved_db_path) as db:
        await db.execute("UPDATE users SET language = ? WHERE user_id = ?", (lang, user_id))
        await db.commit()
