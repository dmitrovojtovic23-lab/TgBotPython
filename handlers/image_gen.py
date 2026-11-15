import asyncio
import logging
import os
import shutil
import subprocess
import tempfile
import urllib.request
import urllib.parse
from io import BytesIO

from PIL import Image

from aiogram import Router, F, types
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from keyboards.reply import main_menu_keyboard, cancel_keyboard
from keyboards.inline import payment_options_inline, media_studio_inline_keyboard
from database.db import check_and_spend_limit, get_user_language
from services.ai_service import execute_ai_with_failover
from config.settings import config
from utils.i18n import get_text

router = Router()
logger = logging.getLogger(__name__)

# Тексти кнопок для 3 мов
MEDIA_STUDIO_BUTTONS = [
    "🎬 AI Відео & HD Фото", "🎬 AI Video & HD Photo", "🎬 AI Видео & HD Фото",
    "🎨 Генерація фото", "🎨 Generate Image", "🎨 Генерация фото"
]
CANCEL_WORDS = ["❌ Скасувати", "❌ Cancel", "❌ Отмена"]

# Скільки пікселів зрізати знизу щоб прибрати водяний знак Pollinations
WATERMARK_CROP_PX = 50


class MediaStudioStates(StatesGroup):
    waiting_for_video_prompt = State()
    waiting_for_image_prompt = State()


# Залишаємо для зворотної сумісності зі старими FSM-сесіями
class ImageGenStates(StatesGroup):
    waiting_for_image_prompt = State()


def remove_watermark(image_bytes: bytes, crop_px: int = WATERMARK_CROP_PX) -> bytes:
    """Обрізає нижній рядок зображення, де Pollinations.ai ставить водяний знак."""
    try:
        img = Image.open(BytesIO(image_bytes)).convert("RGB")
        w, h = img.size
        cropped = img.crop((0, 0, w, h - crop_px))
        out = BytesIO()
        cropped.save(out, format="JPEG", quality=98, subsampling=0)
        return out.getvalue()
    except Exception as e:
        logger.warning(f"Watermark removal failed, sending original: {e}")
        return image_bytes


async def enhance_prompt_to_english(user_text: str, is_hd: bool = False) -> str:
    """AI покращує запит користувача до високоякісного англійського промпту для FLUX."""
    quality_modifiers = (
        "ultra realistic, 8k resolution, highly detailed, photorealistic, cinematic lighting, masterpiece."
        if is_hd else
        "vivid, beautiful, detailed."
    )
    try:
        result = await execute_ai_with_failover(
            [
                {
                    "role": "system",
                    "content": (
                        "Convert the user's description into a single concise English prompt "
                        "for an AI image generator (FLUX / Stable Diffusion). "
                        f"Add styling: {quality_modifiers} "
                        "Output ONLY the prompt text, nothing else. No quotes, no explanations."
                    ),
                },
                {"role": "user", "content": user_text},
            ],
            temperature=0.5,
            max_tokens=140,
        )
        return result.strip()
    except Exception as e:
        logger.warning(f"Prompt enhancement failed, using raw text: {e}")
        return user_text


async def enhance_video_prompt_to_english(user_text: str) -> str:
    """AI формує кінематографічний промпт для генерації відео з описом руху камери."""
    try:
        result = await execute_ai_with_failover(
            [
                {
                    "role": "system",
                    "content": (
                        "You are an AI cinema director. Convert the user's idea into an English prompt "
                        "for an AI video generator. Describe smooth camera motion, dynamic action, "
                        "lighting and cinematic movement (e.g. slow motion, panning shot, 4k cinematic). "
                        "Output ONLY the prompt text in English, max 35 words. No quotes or explanations."
                    ),
                },
                {"role": "user", "content": user_text},
            ],
            temperature=0.6,
            max_tokens=90,
        )
        return result.strip()
    except Exception as e:
        logger.warning(f"Video prompt enhancement failed: {e}")
        return user_text


async def fetch_image_bytes(english_prompt: str, width: int = 1024, height: int = 1074, retries: int = 3) -> bytes:
    """Завантажує згенероване зображення з Pollinations.ai FLUX API з автоповтором при збоях 503/502."""
    encoded = urllib.parse.quote(english_prompt)
    loop = asyncio.get_event_loop()

    last_error = None
    for attempt in range(1, retries + 1):
        seed = (abs(hash(english_prompt)) + attempt * 12345) % 999999
        url = (
            f"https://image.pollinations.ai/prompt/{encoded}"
            f"?width={width}&height={height}&model=flux&nologo=true&nofeed=true&seed={seed}"
        )

        def _fetch() -> bytes:
            headers = {"User-Agent": "Mozilla/5.0"}
            if config.pollinations_api_key:
                headers["Authorization"] = f"Bearer {config.pollinations_api_key}"
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=45) as resp:
                return resp.read()

        try:
            return await loop.run_in_executor(None, _fetch)
        except urllib.error.HTTPError as e:
            last_error = e
            if e.code in (500, 502, 503, 504) and attempt < retries:
                logger.warning(f"Pollinations HTTP {e.code} on attempt {attempt}/{retries}. Retrying in {attempt * 2}s...")
                await asyncio.sleep(attempt * 2)
                continue
            raise
        except Exception as e:
            last_error = e
            if attempt < retries:
                logger.warning(f"Fetch image error on attempt {attempt}/{retries}: {e}. Retrying in {attempt * 2}s...")
                await asyncio.sleep(attempt * 2)
                continue
            raise

    if last_error:
        raise last_error


def convert_gif_to_mp4(gif_bytes: bytes) -> bytes | None:
    """Конвертує анімацію у справжнє MP4-відео через системний ffmpeg або imageio-ffmpeg."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        try:
            import imageio_ffmpeg
            ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            ffmpeg_bin = None

    if not ffmpeg_bin:
        return None

    in_path = None
    out_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".gif", delete=False) as f_in:
            f_in.write(gif_bytes)
            in_path = f_in.name

        out_path = in_path.replace(".gif", ".mp4")

        proc = subprocess.run(
            [
                ffmpeg_bin, "-y", "-i", in_path,
                "-movflags", "+faststart", "-pix_fmt", "yuv420p",
                "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                out_path
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=20,
        )

        if proc.returncode == 0 and os.path.exists(out_path):
            with open(out_path, "rb") as f_out:
                mp4_data = f_out.read()
            if len(mp4_data) > 1000:
                return mp4_data
    except Exception as e:
        logger.warning(f"FFmpeg conversion to MP4 failed: {e}")
    finally:
        if in_path and os.path.exists(in_path):
            try:
                os.remove(in_path)
            except Exception:
                pass
        if out_path and os.path.exists(out_path):
            try:
                os.remove(out_path)
            except Exception:
                pass
    return None


async def fetch_video_or_animation_bytes(english_prompt: str) -> tuple[bytes, str]:
    """Генерує відео або динамічний кінематографічний відеоряд високої чіткості без водяних знаків.
    Працює на базі 1 надчіткого кадру FLUX + плавного ефекту руху камери (Ken Burns Motion),
    що усуває ризик перевищення ліміту частоти запитів (1 запит на 45 сек).
    Повертає кортеж (дані, тип_медіа: 'video' або 'animation').
    """
    loop = asyncio.get_event_loop()
    encoded = urllib.parse.quote(english_prompt)

    # 1. Якщо задано API-ключ, пробуємо прямий Pollinations Video API (Google Veo)
    if config.pollinations_api_key:
        try:
            def _fetch_video() -> bytes | None:
                video_url = f"https://gen.pollinations.ai/video/{encoded}?model=google/veo-3.1-fast&duration=4"
                headers = {
                    "User-Agent": "Mozilla/5.0",
                    "Authorization": f"Bearer {config.pollinations_api_key}"
                }
                req = urllib.request.Request(video_url, headers=headers)
                with urllib.request.urlopen(req, timeout=35) as resp:
                    data = resp.read()
                    if len(data) > 20480:
                        return data
                return None

            direct_video = await loop.run_in_executor(None, _fetch_video)
            if direct_video:
                return direct_video, "video"
        except Exception as e:
            logger.info(f"Direct video API unavailable, falling back to Ken Burns cinematic animation: {e}")

    # 2. Кінематографічна динамічна анімація руху камери (Ken Burns Effect)
    # Завантажуємо 1 кадр найвищої чіткості
    raw = await fetch_image_bytes(english_prompt, width=1024, height=1074)
    clean_bytes = remove_watermark(raw, crop_px=50)

    def _assemble_motion() -> bytes:
        base_img = Image.open(BytesIO(clean_bytes)).convert("RGB")
        w, h = base_img.size
        num_frames = 8
        frames = []

        for i in range(num_frames):
            # Плавне наближення камери від 1.0 до 1.15
            progress = i / (num_frames - 1)
            zoom = 1.0 + (0.15 * progress)
            cw = int(w / zoom)
            ch = int(h / zoom)

            # Плавний рух камери по діагоналі (динамічний ракурс)
            dx = int((w - cw) * progress * 0.7)
            dy = int((h - ch) * progress * 0.5)

            cropped = base_img.crop((dx, dy, dx + cw, dy + ch))
            resized = cropped.resize((640, 640), Image.Resampling.LANCZOS)
            frames.append(resized)

        # Безшовний циклічний хід (ping-pong sequence)
        full_loop = frames + frames[-2:0:-1]
        out = BytesIO()
        full_loop[0].save(
            out,
            format="GIF",
            save_all=True,
            append_images=full_loop[1:],
            duration=120,
            loop=0,
            optimize=True,
        )
        return out.getvalue()

    anim_bytes = await loop.run_in_executor(None, _assemble_motion)

    # Якщо встановлено ffmpeg, автоматично конвертуємо в MP4 відео
    mp4_bytes = await loop.run_in_executor(None, convert_gif_to_mp4, anim_bytes)
    if mp4_bytes:
        return mp4_bytes, "video"

    return anim_bytes, "animation"


async def generate_and_send_image(
    message: types.Message,
    prompt_text: str,
    lang: str = "uk",
    is_admin: bool = False,
    is_hd: bool = False,
):
    """Генерує зображення FLUX без водяного знака та надсилає користувачу."""
    await message.answer(
        get_text(lang, "image_generating"),
        parse_mode="Markdown",
    )
    await message.bot.send_chat_action(chat_id=message.chat.id, action="upload_photo")

    try:
        # Покращуємо промпт
        english_prompt = await enhance_prompt_to_english(prompt_text, is_hd=is_hd)
        logger.info(f"Image gen: user={message.from_user.id}, prompt='{english_prompt}', HD={is_hd}")

        # Для Ultra HD використовуємо вищу роздільну здатність 1280x1330
        w, h = (1280, 1330) if is_hd else (1024, 1074)
        raw_bytes = await fetch_image_bytes(english_prompt, width=w, height=h)

        # Зрізаємо 50px знизу → ідеальний квадрат без водяних знаків
        image_bytes = remove_watermark(raw_bytes, crop_px=50)

        photo = types.BufferedInputFile(image_bytes, filename="ai_artwork.jpg")
        caption = get_text(lang, "image_caption", prompt=prompt_text[:200])

        await message.answer_photo(
            photo=photo,
            caption=caption,
            reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
            parse_mode="Markdown",
        )

    except urllib.error.HTTPError as e:
        if e.code == 402:
            logger.warning(f"Pollinations rate limit hit (402) for user {message.from_user.id}")
            await message.answer(
                get_text(lang, "rate_limit_cooldown"),
                reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
                parse_mode="Markdown",
            )
            return
        elif e.code in (500, 502, 503, 504):
            logger.warning(f"Pollinations server busy ({e.code}) for user {message.from_user.id}")
            await message.answer(
                get_text(lang, "server_busy"),
                reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
                parse_mode="Markdown",
            )
            return
        logger.error(f"HTTPError in image generation: {e}", exc_info=True)
        await message.answer(
            get_text(lang, "image_error"),
            reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
        )
    except Exception as e:
        logger.error(f"Image generation error for user {message.from_user.id}: {e}", exc_info=True)
        await message.answer(
            get_text(lang, "image_error"),
            reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
        )


async def generate_and_send_video(
    message: types.Message,
    prompt_text: str,
    lang: str = "uk",
    is_admin: bool = False,
):
    """Генерує AI-відео або анімацію за текстовим описом."""
    await message.answer(
        get_text(lang, "video_generating"),
        parse_mode="Markdown",
    )
    await message.bot.send_chat_action(chat_id=message.chat.id, action="upload_video")

    try:
        english_prompt = await enhance_video_prompt_to_english(prompt_text)
        logger.info(f"Video gen: user={message.from_user.id}, prompt='{english_prompt}'")

        media_bytes, media_type = await fetch_video_or_animation_bytes(english_prompt)
        caption = get_text(lang, "video_caption", prompt=prompt_text[:200])

        if media_type == "video":
            video_file = types.BufferedInputFile(media_bytes, filename="ai_video.mp4")
            await message.answer_video(
                video=video_file,
                caption=caption,
                reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
                parse_mode="Markdown",
            )
        else:
            anim_file = types.BufferedInputFile(media_bytes, filename="ai_animation.gif")
            await message.answer_animation(
                animation=anim_file,
                caption=caption,
                reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
                parse_mode="Markdown",
            )

    except urllib.error.HTTPError as e:
        if e.code == 402:
            logger.warning(f"Pollinations rate limit hit (402) in video gen for user {message.from_user.id}")
            await message.answer(
                get_text(lang, "rate_limit_cooldown"),
                reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
                parse_mode="Markdown",
            )
            return
        elif e.code in (500, 502, 503, 504):
            logger.warning(f"Pollinations server busy ({e.code}) in video gen for user {message.from_user.id}")
            await message.answer(
                get_text(lang, "server_busy"),
                reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
                parse_mode="Markdown",
            )
            return
        logger.error(f"HTTPError in video generation: {e}", exc_info=True)
        await message.answer(
            get_text(lang, "video_error"),
            reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
        )
    except Exception as e:
        logger.error(f"Video generation error for user {message.from_user.id}: {e}", exc_info=True)
        await message.answer(
            get_text(lang, "video_error"),
            reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
        )


# ==========================
# ОБРОБНИКИ КОМАНД ТА КНОПОК
# ==========================

@router.message(F.text.in_(MEDIA_STUDIO_BUTTONS))
async def cmd_media_studio_menu(message: types.Message, state: FSMContext):
    """Головне меню Медіа Студії: вибір між Відео та Ultra HD Фото."""
    await state.clear()
    lang = await get_user_language(message.from_user.id)
    await message.answer(
        get_text(lang, "media_studio_text"),
        reply_markup=media_studio_inline_keyboard(lang=lang),
        parse_mode="Markdown",
    )


@router.callback_query(F.data == "media_mode_video")
async def cb_media_mode_video(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    lang = await get_user_language(user_id)

    if not await check_and_spend_limit(user_id):
        bot_info = await callback.bot.get_me()
        ref_link = f"https://t.me/{bot_info.username}?start=ref_{user_id}"
        await callback.message.answer(
            get_text(
                lang, "out_of_limits",
                bonus=config.referral_bonus, ref_link=ref_link,
                bank=config.payment_bank, card=config.payment_card,
                recipient=config.payment_recipient, tariffs=config.payment_tariffs
            ),
            reply_markup=payment_options_inline(lang=lang),
            parse_mode="Markdown",
        )
        await callback.answer()
        return

    await state.set_state(MediaStudioStates.waiting_for_video_prompt)
    await callback.answer()
    await callback.message.answer(
        get_text(lang, "video_prompt_request"),
        reply_markup=cancel_keyboard(lang=lang),
        parse_mode="Markdown",
    )


@router.callback_query(F.data == "media_mode_photo")
async def cb_media_mode_photo(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    lang = await get_user_language(user_id)

    if not await check_and_spend_limit(user_id):
        bot_info = await callback.bot.get_me()
        ref_link = f"https://t.me/{bot_info.username}?start=ref_{user_id}"
        await callback.message.answer(
            get_text(
                lang, "out_of_limits",
                bonus=config.referral_bonus, ref_link=ref_link,
                bank=config.payment_bank, card=config.payment_card,
                recipient=config.payment_recipient, tariffs=config.payment_tariffs
            ),
            reply_markup=payment_options_inline(lang=lang),
            parse_mode="Markdown",
        )
        await callback.answer()
        return

    await state.set_state(MediaStudioStates.waiting_for_image_prompt)
    await callback.answer()
    await callback.message.answer(
        get_text(lang, "hd_image_prompt_request"),
        reply_markup=cancel_keyboard(lang=lang),
        parse_mode="Markdown",
    )


@router.message(Command("video"))
@router.message(Command("vid"))
async def cmd_video_direct(message: types.Message, command: CommandObject, state: FSMContext):
    user_id = message.from_user.id
    lang = await get_user_language(user_id)
    is_admin = config.is_admin(user_id)

    if not await check_and_spend_limit(user_id):
        bot_info = await message.bot.get_me()
        ref_link = f"https://t.me/{bot_info.username}?start=ref_{user_id}"
        await message.answer(
            get_text(
                lang, "out_of_limits",
                bonus=config.referral_bonus, ref_link=ref_link,
                bank=config.payment_bank, card=config.payment_card,
                recipient=config.payment_recipient, tariffs=config.payment_tariffs
            ),
            reply_markup=payment_options_inline(lang=lang),
            parse_mode="Markdown",
        )
        return

    if command.args and command.args.strip():
        await generate_and_send_video(message, command.args.strip(), lang=lang, is_admin=is_admin)
    else:
        await state.set_state(MediaStudioStates.waiting_for_video_prompt)
        await message.answer(
            get_text(lang, "video_prompt_request"),
            reply_markup=cancel_keyboard(lang=lang),
            parse_mode="Markdown",
        )


@router.message(Command("image"))
@router.message(Command("img"))
@router.message(Command("draw"))
async def cmd_image_direct(message: types.Message, command: CommandObject, state: FSMContext):
    user_id = message.from_user.id
    lang = await get_user_language(user_id)
    is_admin = config.is_admin(user_id)

    if not await check_and_spend_limit(user_id):
        bot_info = await message.bot.get_me()
        ref_link = f"https://t.me/{bot_info.username}?start=ref_{user_id}"
        await message.answer(
            get_text(
                lang, "out_of_limits",
                bonus=config.referral_bonus, ref_link=ref_link,
                bank=config.payment_bank, card=config.payment_card,
                recipient=config.payment_recipient, tariffs=config.payment_tariffs
            ),
            reply_markup=payment_options_inline(lang=lang),
            parse_mode="Markdown",
        )
        return

    if command.args and command.args.strip():
        await generate_and_send_image(message, command.args.strip(), lang=lang, is_admin=is_admin, is_hd=True)
    else:
        await state.set_state(MediaStudioStates.waiting_for_image_prompt)
        await message.answer(
            get_text(lang, "hd_image_prompt_request"),
            reply_markup=cancel_keyboard(lang=lang),
            parse_mode="Markdown",
        )


@router.message(MediaStudioStates.waiting_for_video_prompt, F.text)
async def process_video_prompt(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lang = await get_user_language(user_id)
    is_admin = config.is_admin(user_id)

    if message.text in CANCEL_WORDS:
        await state.clear()
        await message.answer(
            get_text(lang, "action_cancelled"),
            reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
        )
        return

    await state.clear()
    await generate_and_send_video(message, message.text, lang=lang, is_admin=is_admin)


@router.message(MediaStudioStates.waiting_for_image_prompt, F.text)
@router.message(ImageGenStates.waiting_for_image_prompt, F.text)
async def process_image_prompt(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    lang = await get_user_language(user_id)
    is_admin = config.is_admin(user_id)

    if message.text in CANCEL_WORDS:
        await state.clear()
        await message.answer(
            get_text(lang, "action_cancelled"),
            reply_markup=main_menu_keyboard(is_admin=is_admin, lang=lang),
        )
        return

    await state.clear()
    await generate_and_send_image(message, message.text, lang=lang, is_admin=is_admin, is_hd=True)
