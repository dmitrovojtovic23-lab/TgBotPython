import logging
from typing import List, Dict, Tuple
from openai import AsyncOpenAI
from config.settings import config
from database.db import get_recent_history, add_chat_history
from utils.i18n import (
    get_text,
    get_system_prompt_chat,
    get_system_prompt_viral,
    get_system_prompt_lead_magnet,
    get_system_prompt_radar,
    get_system_prompt_coder
)

logger = logging.getLogger(__name__)


def get_ai_targets() -> List[Tuple[str, AsyncOpenAI, str]]:
    """Повертає список ШІ-цілей у порядку пріоритету: (назва, клієнт, назва_моделі).
    Якщо основна модель перевантажена чи лімітована, каскад переходить до наступної.
    """
    targets = []

    # 1. Основна модель Groq / первинний провайдер
    main_client = AsyncOpenAI(
        api_key=config.ai_api_key,
        base_url=config.ai_base_url,
    )
    targets.append((f"Primary ({config.ai_model})", main_client, config.ai_model))

    # 2. Резервні моделі того ж провайдера (Groq)
    if config.fallback_models:
        for f_model in config.fallback_models.split(","):
            f_model = f_model.strip()
            if f_model and f_model != config.ai_model:
                targets.append((f"Fallback ({f_model})", main_client, f_model))

    # 3. Додатковий незалежний резервний провайдер (наприклад OpenAI GPT-4o-mini або OpenRouter)
    if config.backup_ai_api_key and config.backup_ai_api_key.strip():
        backup_client = AsyncOpenAI(
            api_key=config.backup_ai_api_key.strip(),
            base_url=config.backup_ai_base_url.strip(),
        )
        targets.append(
            (f"Backup Provider ({config.backup_ai_model})", backup_client, config.backup_ai_model.strip())
        )

    return targets


async def execute_ai_with_failover(messages: List[Dict[str, str]], temperature: float = 0.7, max_tokens: int = 1500) -> str:
    """Виконує запит до ШІ з автоматичним перемиканням на резервні моделі у разі помилки."""
    targets = get_ai_targets()
    last_exception = None

    for name, client, model in targets:
        try:
            logger.info(f"Спроба генерації через {name}...")
            response = await client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            content = response.choices[0].message.content
            if content:
                logger.info(f"Успішна відповідь від {name} ({len(content)} символів).")
                return content.strip()
        except Exception as e:
            last_exception = e
            logger.warning(f"⚠️ {name} повернув помилку: {e}. Перемикаємось на наступний ШІ в списку...")
            continue

    logger.critical(f"Всі моделі ШІ у списку повернули помилку! Остання помилка: {last_exception}", exc_info=True)
    raise last_exception or RuntimeError("All AI models failed.")


async def ask_ai(user_id: int, user_message: str, lang: str = "uk") -> str:
    """Генерація відповіді на запитання користувача з урахуванням історії та мови."""
    try:
        # Отримуємо попередній контекст із бази даних (до 20 повідомлень)
        history = await get_recent_history(user_id, limit=20)

        system_prompt = get_system_prompt_chat(lang)
        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history)
        messages.append({"role": "user", "content": user_message})

        ai_reply = await execute_ai_with_failover(messages, temperature=0.7, max_tokens=1500)

        # Зберігаємо в історію
        await add_chat_history(user_id, "user", user_message)
        await add_chat_history(user_id, "assistant", ai_reply)

        return ai_reply
    except Exception as e:
        logger.error(f"Помилка при зверненні до AI з фолбеком: {e}")
        return get_text(lang, "ai_error")


async def generate_viral_script(topic: str, user_id: int = None, lang: str = "uk") -> str:
    """Генерація сценарію для Reels/TikTok/Shorts з резервуванням моделей."""
    try:
        system_prompt = get_system_prompt_viral(lang)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Topic: {topic}"},
        ]
        script = await execute_ai_with_failover(messages, temperature=0.8, max_tokens=1500)

        if user_id:
            await add_chat_history(user_id, "user", f"[Сценарій / Script]: {topic}")
            await add_chat_history(user_id, "assistant", script)

        return script
    except Exception as e:
        logger.error(f"Помилка генерації сценарію: {e}")
        return get_text(lang, "ai_error")


async def generate_lead_magnet(topic: str, user_id: int = None, lang: str = "uk") -> str:
    """Генерація структурованого лід-магніту з резервуванням моделей."""
    try:
        system_prompt = get_system_prompt_lead_magnet(lang)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Topic: {topic}"},
        ]
        lead_magnet = await execute_ai_with_failover(messages, temperature=0.7, max_tokens=1500)

        if user_id:
            await add_chat_history(user_id, "user", f"[Лід-магніт / Lead Magnet]: {topic}")
            await add_chat_history(user_id, "assistant", lead_magnet)

        return lead_magnet
    except Exception as e:
        logger.error(f"Помилка генерації лід-магніту: {e}")
        return get_text(lang, "ai_error")


async def analyze_red_flags(text_to_analyze: str, user_id: int = None, lang: str = "uk") -> str:
    """Психологічний аналіз листування на маніпуляції та Red Flags."""
    try:
        system_prompt = get_system_prompt_radar(lang)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Аналізуй це повідомлення:\n\"\"\"\n{text_to_analyze}\n\"\"\""},
        ]
        analysis = await execute_ai_with_failover(messages, temperature=0.7, max_tokens=1500)

        if user_id:
            await add_chat_history(user_id, "user", f"[Red Flag Radar]: {text_to_analyze[:100]}")
            await add_chat_history(user_id, "assistant", analysis)

        return analysis
    except Exception as e:
        logger.error(f"Помилка аналізу Red Flags: {e}")
        return get_text(lang, "ai_error")


async def generate_code(task: str, user_id: int = None, lang: str = "uk") -> str:
    """Генерація, налагодження та пояснення коду від AI Програміста."""
    try:
        system_prompt = get_system_prompt_coder(lang)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Coding task / code request:\n\"\"\"\n{task}\n\"\"\""},
        ]
        code_result = await execute_ai_with_failover(messages, temperature=0.3, max_tokens=2500)

        if user_id:
            await add_chat_history(user_id, "user", f"[AI Програміст]: {task[:100]}")
            await add_chat_history(user_id, "assistant", code_result)

        return code_result
    except Exception as e:
        logger.error(f"Помилка генерації коду: {e}")
        return get_text(lang, "ai_error")
