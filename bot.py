import asyncio
import logging
import os
import re
import sqlite3
from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

# ─────────────────────────────────────────────
#  CONFIG
# ─────────────────────────────────────────────
BOT_TOKEN: str = os.getenv("BOT_TOKEN", "8185440589:AAF2zWU6gG-LWKCX3kUdnFrSGcCCRG_59OU")
ADMIN_ID: int = int(os.getenv("ADMIN_ID", "8692969555"))
PORT: int = int(os.environ.get("PORT", 8080))
DB_PATH: str = "users.db"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
#  DATABASE
# ─────────────────────────────────────────────

def db_init() -> None:
    with sqlite3.connect(DB_PATH) as con:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id   INTEGER PRIMARY KEY,
                username  TEXT,
                lang      TEXT DEFAULT 'ru',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        con.commit()


def db_set_lang(user_id: int, username: str | None, lang: str) -> None:
    with sqlite3.connect(DB_PATH) as con:
        con.execute(
            """
            INSERT INTO users (user_id, username, lang)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, lang=excluded.lang
            """,
            (user_id, username or "", lang),
        )
        con.commit()


def db_get_lang(user_id: int) -> str:
    with sqlite3.connect(DB_PATH) as con:
        row = con.execute("SELECT lang FROM users WHERE user_id=?", (user_id,)).fetchone()
    return row[0] if row else "ru"


# ─────────────────────────────────────────────
#  LOCALIZATION
# ─────────────────────────────────────────────

TEXTS: dict[str, dict] = {
    "ru": {
        "choose_lang":    "🌐 Выберите язык / Tilni tanlang:",
        "main_menu":      "👋 <b>Shokirjon's Assistant</b>\n\nВыберите услугу:",
        "btn_courses":    "📚 Курсовые работы",
        "btn_selftasks":  "📝 Самостоятельные / ИДЗ",
        "btn_dev":        "💻 Разработка (Bots/Web)",
        "btn_other":      "💬 Другое / Личный вопрос",
        "btn_back":       "⬅️ Назад в меню",
        "btn_cancel":     "❌ Отмена",
        "request_sent":   "📨 <b>Ваш запрос отправлен!</b>\nШокиржон ответит вам скоро. ⏳",
        "ask_text":       "📝 Напишите ваше сообщение или проблему:",
        "msg_sent":       "✅ <b>Ваше сообщение отправлено!</b>\nШокиржон ответит вам скоро. ⏳",
        "cancelled":      "↩️ Действие отменено. Возврат в меню.",
        "reply_from":     "✉️ <b>Ответ от Шокиржона:</b>\n\n",
        "order_ready_doc":"✅ <b>Ваш заказ готов!</b>",
        "order_ready_photo": "✅ <b>Файл прикреплён!</b>",
        "service_courses":   "Курсовые работы",
        "service_selftasks": "Самостоятельные / ИДЗ",
        "service_dev":       "Разработка (Bots/Web)",
    },
    "uz": {
        "choose_lang":    "🌐 Выберите язык / Tilni tanlang:",
        "main_menu":      "👋 <b>Shokirjon's Assistant</b>\n\nXizmatni tanlang:",
        "btn_courses":    "📚 Kurs ishlari",
        "btn_selftasks":  "📝 Mustaqil ishlar / IDZ",
        "btn_dev":        "💻 Dasturlash (Bot/Web)",
        "btn_other":      "💬 Boshqa savollar",
        "btn_back":       "⬅️ Orqaga (Menyu)",
        "btn_cancel":     "❌ Bekor qilish",
        "request_sent":   "📨 <b>So'rovingiz yuborildi!</b>\nShokirjon tez orada javob beradi. ⏳",
        "ask_text":       "📝 Xabaringizni yoki muammoingizni yozing:",
        "msg_sent":       "✅ <b>Xabaringiz yuborildi!</b>\nShokirjon tez orada javob beradi. ⏳",
        "cancelled":      "↩️ Amal bekor qilindi. Menyuga qaytish.",
        "reply_from":     "✉️ <b>Shokirjondan javob:</b>\n\n",
        "order_ready_doc":"✅ <b>Buyurtmangiz tayyor!</b>",
        "order_ready_photo": "✅ <b>Fayl biriktirildi!</b>",
        "service_courses":   "Kurs ishlari",
        "service_selftasks": "Mustaqil ishlar / IDZ",
        "service_dev":       "Dasturlash (Bot/Web)",
    },
}


def t(lang: str, key: str) -> str:
    return TEXTS.get(lang, TEXTS["ru"]).get(key, key)


# ─────────────────────────────────────────────
#  KEYBOARDS
# ─────────────────────────────────────────────

def kb_lang() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Русский 🇷🇺", callback_data="lang:ru"),
            InlineKeyboardButton(text="O'zbekcha 🇺🇿", callback_data="lang:uz"),
        ]
    ])


def kb_main(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(lang, "btn_courses"),   callback_data="svc:courses")],
        [InlineKeyboardButton(text=t(lang, "btn_selftasks"), callback_data="svc:selftasks")],
        [InlineKeyboardButton(text=t(lang, "btn_dev"),       callback_data="svc:dev")],
        [InlineKeyboardButton(text=t(lang, "btn_other"),     callback_data="svc:other")],
    ])


def kb_back(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(lang, "btn_back"), callback_data="go:menu")]
    ])


def kb_cancel(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(lang, "btn_cancel"), callback_data="go:cancel")]
    ])


# ─────────────────────────────────────────────
#  FSM STATES
# ─────────────────────────────────────────────

class UserState(StatesGroup):
    waiting_for_text = State()


# ─────────────────────────────────────────────
#  ROUTER & HANDLERS
# ─────────────────────────────────────────────

router = Router()


# ── /start ────────────────────────────────────
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        t("ru", "choose_lang"),
        reply_markup=kb_lang(),
    )


# ── /start alias for deep links ───────────────
@router.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    lang = db_get_lang(message.from_user.id)
    await message.answer(
        t(lang, "main_menu"),
        reply_markup=kb_main(lang),
    )


# ── Language selection ────────────────────────
@router.callback_query(F.data.startswith("lang:"))
async def cb_lang(call: CallbackQuery, state: FSMContext) -> None:
    lang = call.data.split(":")[1]
    user = call.from_user
    db_set_lang(user.id, user.username, lang)

    await call.message.edit_text(
        t(lang, "main_menu"),
        reply_markup=kb_main(lang),
    )
    await call.answer()


# ── Back to menu ──────────────────────────────
@router.callback_query(F.data == "go:menu")
async def cb_go_menu(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    lang = db_get_lang(call.from_user.id)
    await call.message.edit_text(
        t(lang, "main_menu"),
        reply_markup=kb_main(lang),
    )
    await call.answer()


# ── Cancel (from FSM) ─────────────────────────
@router.callback_query(F.data == "go:cancel")
async def cb_go_cancel(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    lang = db_get_lang(call.from_user.id)
    await call.message.edit_text(
        t(lang, "main_menu"),
        reply_markup=kb_main(lang),
    )
    await call.answer(t(lang, "cancelled"), show_alert=False)


# ── Standard services ─────────────────────────
SERVICE_MAP = {
    "svc:courses":   "service_courses",
    "svc:selftasks": "service_selftasks",
    "svc:dev":       "service_dev",
}


@router.callback_query(F.data.in_(SERVICE_MAP.keys()))
async def cb_service(call: CallbackQuery, bot: Bot) -> None:
    lang = db_get_lang(call.from_user.id)
    service_key = SERVICE_MAP[call.data]
    service_name = t(lang, service_key)
    user = call.from_user
    username_str = f"@{user.username}" if user.username else f"#{user.id}"

    # Reply to user
    await call.message.edit_text(
        t(lang, "request_sent"),
        reply_markup=kb_back(lang),
    )

    # Notify admin
    admin_text = (
        "🔔 <b>НОВЫЙ ЗАПРОС</b>\n"
        f"🌍 Язык: <b>{lang.upper()}</b>\n"
        f"🛠 Услуга: <b>{service_name}</b>\n"
        f"👤 Клиент: {username_str}\n"
        f"🆔 ID: <code>{user.id}</code>"
    )
    try:
        await bot.send_message(ADMIN_ID, admin_text, parse_mode=ParseMode.HTML)
    except Exception as e:
        logger.warning("Cannot notify admin: %s", e)

    await call.answer()


# ── "Other / Personal question" ───────────────
@router.callback_query(F.data == "svc:other")
async def cb_other(call: CallbackQuery, state: FSMContext) -> None:
    lang = db_get_lang(call.from_user.id)
    await state.set_state(UserState.waiting_for_text)
    await call.message.edit_text(
        t(lang, "ask_text"),
        reply_markup=kb_cancel(lang),
    )
    await call.answer()


# ── Receive free-text from user (FSM) ─────────
@router.message(UserState.waiting_for_text, F.text)
async def fsm_receive_text(message: Message, state: FSMContext, bot: Bot) -> None:
    await state.clear()
    lang = db_get_lang(message.from_user.id)
    user = message.from_user
    username_str = f"@{user.username}" if user.username else f"#{user.id}"

    # Notify admin
    admin_text = (
        "📩 <b>ЛИЧНОЕ СООБЩЕНИЕ</b>\n"
        f"👤 Клиент: {username_str}\n"
        f"🆔 ID: <code>{user.id}</code>\n"
        f"💬 Текст: {message.text}"
    )
    try:
        await bot.send_message(ADMIN_ID, admin_text, parse_mode=ParseMode.HTML)
    except Exception as e:
        logger.warning("Cannot notify admin: %s", e)

    await message.answer(
        t(lang, "msg_sent"),
        reply_markup=kb_back(lang),
    )


# ─────────────────────────────────────────────
#  ADMIN REPLY HANDLER
# ─────────────────────────────────────────────

def _extract_user_id(text: str | None) -> int | None:
    """Extract user ID from the notification message text."""
    if not text:
        return None
    match = re.search(r"ID:\s*(\d+)", text)
    return int(match.group(1)) if match else None


@router.message(F.reply_to_message, F.chat.id == ADMIN_ID)
async def admin_reply(message: Message, bot: Bot) -> None:
    replied = message.reply_to_message

    # Try to get user_id from text or caption of the replied message
    source_text = replied.text or replied.caption or ""
    user_id = _extract_user_id(source_text)

    if not user_id:
        await message.answer("❌ <b>ID не найден</b> в исходном сообщении.", parse_mode=ParseMode.HTML)
        return

    lang = db_get_lang(user_id)

    try:
        # ── Text reply ──────────────────────────────
        if message.text:
            await bot.send_message(
                user_id,
                f"{t(lang, 'reply_from')}{message.text}",
                parse_mode=ParseMode.HTML,
            )

        # ── Document reply ──────────────────────────
        elif message.document:
            await bot.send_document(
                user_id,
                document=message.document.file_id,
                caption=t(lang, "order_ready_doc"),
                parse_mode=ParseMode.HTML,
            )

        # ── Photo reply ─────────────────────────────
        elif message.photo:
            await bot.send_photo(
                user_id,
                photo=message.photo[-1].file_id,
                caption=t(lang, "order_ready_photo"),
                parse_mode=ParseMode.HTML,
            )

        # ── Video reply ─────────────────────────────
        elif message.video:
            await bot.send_video(
                user_id,
                video=message.video.file_id,
                caption=t(lang, "order_ready_doc"),
                parse_mode=ParseMode.HTML,
            )

        # ── Audio reply ─────────────────────────────
        elif message.audio:
            await bot.send_audio(
                user_id,
                audio=message.audio.file_id,
                caption=t(lang, "order_ready_doc"),
                parse_mode=ParseMode.HTML,
            )

        # ── Voice reply ─────────────────────────────
        elif message.voice:
            await bot.send_voice(
                user_id,
                voice=message.voice.file_id,
            )

        # ── Sticker ─────────────────────────────────
        elif message.sticker:
            await bot.send_sticker(user_id, sticker=message.sticker.file_id)

        else:
            await message.answer("⚠️ Неподдерживаемый тип сообщения для пересылки.")
            return

        await message.answer("🚀 <b>Отправлено!</b>", parse_mode=ParseMode.HTML)

    except Exception as e:
        logger.error("Failed to send message to user %s: %s", user_id, e)
        await message.answer(
            f"❌ <b>Ошибка отправки:</b> {e}",
            parse_mode=ParseMode.HTML,
        )


# ─────────────────────────────────────────────
#  AIOHTTP WEB-SERVER (for Render/Railway)
# ─────────────────────────────────────────────

async def health(request: web.Request) -> web.Response:
    return web.Response(text="OK")


async def build_web_app() -> web.Application:
    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    return app


# ─────────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────────

async def main() -> None:
    db_init()
    logger.info("Database initialized.")

    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)

    # Start web server
    web_app = await build_web_app()
    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    logger.info("Web server started on port %s", PORT)

    # Start polling
    logger.info("Bot started. Polling…")
    try:
        await dp.start_polling(bot, allowed_updates=["message", "callback_query"])
    finally:
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
