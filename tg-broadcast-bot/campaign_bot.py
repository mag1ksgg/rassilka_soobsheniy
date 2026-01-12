# campaign_bot.py — PTB (бот-интерфейс) + Pyrogram (отправка от лица аккаунта)
# Адаптирован под Python 3.14. Жёсткая загрузка .env и работа только из USER_SESSION_STRING.

import os
import re
import asyncio
from dataclasses import dataclass, field
from typing import Dict, Optional, List, Tuple

# === Фикс Python 3.14 для Pyrogram ===
asyncio.set_event_loop(asyncio.new_event_loop())

# --- ЖЁСТКАЯ загрузка .env из текущей папки с override ---
from dotenv import load_dotenv, find_dotenv
env_path = find_dotenv(filename=".env", raise_error_if_not_found=True)
load_dotenv(env_path, override=True)

def tail(s, n=6):
    return s[-n:] if isinstance(s, str) else s

print(
    "ENV LOADED:",
    f"API_ID={os.getenv('API_ID')}",
    f"ADMIN_ID={os.getenv('ADMIN_ID')}",
    f"BOT_TOKEN..{tail(os.getenv('BOT_TOKEN'), 6)}",
    f"SESSION..{tail(os.getenv('USER_SESSION_STRING'), 6)}",
)

from pyrogram import Client as PgClient, enums as pg_enums
from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, ContextTypes, filters
)

API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "")
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
USER_SESSION_STRING = os.getenv("USER_SESSION_STRING", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

def env_ready() -> bool:
    return all([API_ID, API_HASH, BOT_TOKEN, USER_SESSION_STRING, ADMIN_ID])

# Pyrogram-клиент для ЛИЧНОГО аккаунта (который будет слать сообщения)
pg_user: Optional[PgClient] = None

async def init_pg_user():
    """Явно запускаем Pyrogram-пользователя и печатаем статус"""
    global pg_user
    missing = []
    if not API_ID: missing.append("API_ID")
    if not API_HASH: missing.append("API_HASH")
    if not BOT_TOKEN: missing.append("BOT_TOKEN")
    if not USER_SESSION_STRING: missing.append("USER_SESSION_STRING")
    if not ADMIN_ID: missing.append("ADMIN_ID")
    if missing:
        print("⚠️ В .env отсутствуют значения:", ", ".join(missing))
        raise RuntimeError("Заполни .env и перезапусти")

    # Критично: никакой файловой сессии — только строка из .env
    pg_user = PgClient(
        name=":memory:",                # не создаём файл .session
        api_id=API_ID,
        api_hash=API_HASH,
        session_string=USER_SESSION_STRING,
        no_updates=True,
        in_memory=True                  # используем только память
    )
    try:
        await pg_user.start()
        me = await pg_user.get_me()
        print(f"🟢 Pyrogram user готов: @{me.username or me.id} (id={me.id})")
    except Exception as e:
        print(f"❌ Не удалось запустить Pyrogram user: {e}")
        raise

# ====== Состояния мастера ======
class Step:
    IDLE = "IDLE"
    SET_INTERVAL = "SET_INTERVAL"
    SET_COUNT = "SET_COUNT"
    SET_TEXT = "SET_TEXT"

@dataclass
class Draft:
    chat_id: Optional[int] = None
    chat_title: Optional[str] = None
    interval_seconds: Optional[int] = None
    count: Optional[int] = None
    text: Optional[str] = None

@dataclass
class SessionState:
    step: str = Step.IDLE
    draft: Draft = field(default_factory=Draft)

# Память на админа (один админ — один стейт)
states: Dict[int, SessionState] = {}
# Кэш списка групп (id -> [(chat_id, title), ...])
chat_pages: Dict[int, List[Tuple[int, str]]] = {}
# Запущенные задачи рассылки
running_tasks: List[asyncio.Task] = []

# ====== Утилиты ======
def only_admin(update: Update) -> bool:
    u = update.effective_user
    return bool(u and u.id == ADMIN_ID)

def parse_interval(s: str) -> Optional[int]:
    s = (s or "").strip().lower()
    if re.fullmatch(r"\d+", s):
        return int(s)
    m = re.fullmatch(r"(\d+)\s*([smh])", s)
    if not m:
        return None
    val, unit = int(m.group(1)), m.group(2)
    return val if unit == "s" else val * 60 if unit == "m" else val * 3600 if unit == "h" else None

async def get_groups_list(limit: int = 200) -> List[Tuple[int, str]]:
    """Берём список групп твоего аккаунта через Pyrogram"""
    assert pg_user is not None
    dialogs = []
    async for d in pg_user.get_dialogs(limit=limit):
        chat = d.chat
        if chat.type in (pg_enums.ChatType.SUPERGROUP, pg_enums.ChatType.GROUP):
            dialogs.append((chat.id, chat.title or "(без названия)"))
    dialogs.sort(key=lambda x: (x[1] or "").lower())
    return dialogs

def paginate(items: List[Tuple[int, str]], page: int, page_size: int = 10):
    total = len(items)
    start = page * page_size
    end = min(start + page_size, total)
    return items[start:end], total, start, end

def summary(d: Draft) -> str:
    return (
        f"Группа: *{d.chat_title}* (`{d.chat_id}`)\n"
        f"Интервал: *{d.interval_seconds}s*\n"
        f"Повторов: *{d.count}*\n"
        f"Текст:\n```\n{d.text}\n```"
    )

# ====== Хендлеры ======
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not only_admin(update):
        await update.effective_message.reply_text("⛔ Доступ запрещён.")
        return

    states[ADMIN_ID] = SessionState(step=Step.IDLE, draft=Draft())
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("Выбрать группу", callback_data="pick_chat:0")],
        [InlineKeyboardButton("Отмена/сброс", callback_data="reset")]
    ])
    await update.effective_message.reply_text(
        "✅ Бот работает. Нажми «Выбрать группу», затем зададим интервал, количество и текст.",
        reply_markup=kb
    )

async def cb_reset(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not only_admin(update):
        await update.callback_query.answer("⛔", show_alert=True)
        return
    states[ADMIN_ID] = SessionState(step=Step.IDLE, draft=Draft())
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("Выбрать группу", callback_data="pick_chat:0")]])
    await update.callback_query.message.edit_text("Сбросил. Нажми «Выбрать группу».", reply_markup=kb)
    await update.callback_query.answer()

async def cb_pick_chat(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not only_admin(update):
        await update.callback_query.answer("⛔", show_alert=True); return
    if pg_user is None:
        await update.callback_query.answer("Аккаунт ещё подключается, попробуй через пару секунд.", show_alert=True)
        return

    q = update.callback_query
    page = int(q.data.split(":")[1])

    if ADMIN_ID not in chat_pages:
        groups = await get_groups_list(limit=200)
        if not groups:
            await q.answer("Не вижу групп у аккаунта. Вступи в пару групп и повтори.", show_alert=True)
            return
        chat_pages[ADMIN_ID] = groups

    groups = chat_pages[ADMIN_ID]
    page_items, total, start, end = paginate(groups, page, 10)
    buttons = [[InlineKeyboardButton(title[:48], callback_data=f"choose_chat:{cid}")]
               for cid, title in page_items]

    nav = []
    if start > 0:
        nav.append(InlineKeyboardButton("⬅️", callback_data=f"pick_chat:{page-1}"))
    nav.append(InlineKeyboardButton(f"{start+1}-{end}/{total}", callback_data="noop"))
    if end < total:
        nav.append(InlineKeyboardButton("➡️", callback_data=f"pick_chat:{page+1}"))
    if nav:
        buttons.append(nav)

    await q.message.edit_text("Выбери группу для рассылки:", reply_markup=InlineKeyboardMarkup(buttons))
    await q.answer()

async def cb_choose_chat(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not only_admin(update):
        await update.callback_query.answer("⛔", show_alert=True); return
    q = update.callback_query
    chat_id = int(q.data.split(":")[1])

    title = ""
    for cid, t in chat_pages.get(ADMIN_ID, []):
        if cid == chat_id:
            title = t or ""
            break
    if not title:
        title = str(chat_id)

    st = states.get(ADMIN_ID) or SessionState()
    st.step = Step.SET_INTERVAL
    st.draft.chat_id = chat_id
    st.draft.chat_title = title
    states[ADMIN_ID] = st

    kb = InlineKeyboardMarkup([[InlineKeyboardButton("Отмена", callback_data="reset")]])
    await q.message.edit_text(
        f"Группа выбрана: *{title}*.\n\nВведи интервал: `15m`, `2h`, `45s` или секунды числом.",
        reply_markup=kb,
        parse_mode="Markdown"
    )
    await q.answer()

async def on_private_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not only_admin(update):
        return
    msg = update.effective_message
    st = states.get(ADMIN_ID)
    if not st:
        states[ADMIN_ID] = SessionState()
        await msg.reply_text("Нажми /start для начала.")
        return

    if st.step == Step.SET_INTERVAL:
        sec = parse_interval(msg.text or "")
        if not sec or sec <= 0:
            await msg.reply_text("Не понял интервал. Пример: `15m` или `900`.")
            return
        st.draft.interval_seconds = sec
        st.step = Step.SET_COUNT
        await msg.reply_text("Сколько раз отправить сообщение? (число)")
        return

    if st.step == Step.SET_COUNT:
        try:
            cnt = int((msg.text or "").strip())
            if cnt <= 0:
                raise ValueError()
        except Exception:
            await msg.reply_text("Нужно положительное число. Пример: `5`.")
            return
        st.draft.count = cnt
        st.step = Step.SET_TEXT
        await msg.reply_text("Отправь текст сообщения, которое будем пересылать.")
        return

    if st.step == Step.SET_TEXT:
        text = msg.text or (msg.caption or "")
        if not text:
            await msg.reply_text("Нужен текст. Пришли текст сообщением.")
            return
        st.draft.text = text

        await msg.reply_text(
            "Запускаю рассылку:\n\n" + summary(st.draft),
            parse_mode="Markdown",
            disable_web_page_preview=True
        )

        task = asyncio.create_task(run_campaign(st.draft))
        running_tasks.append(task)

        states[ADMIN_ID] = SessionState(step=Step.IDLE, draft=Draft())
        return

    await msg.reply_text("Нажми /start, чтобы начать настройку заново.")

async def cb_noop(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.callback_query:
        await update.callback_query.answer()

# ====== Логика рассылки (через Pyrogram user) ======
async def run_campaign(d: Draft):
    if not (pg_user and d.chat_id and d.interval_seconds and d.count and d.text is not None):
        return
    MIN_INTERVAL = 10  # подними до 900 (15m) для безопасности
    interval = max(d.interval_seconds, MIN_INTERVAL)

    for i in range(1, d.count + 1):
        try:
            await pg_user.send_message(d.chat_id, d.text)
        except Exception as e:
            print(f"[ERROR] send_message: {e}")
            await asyncio.sleep(3)
        if i < d.count:
            await asyncio.sleep(interval)

# ====== Точка входа ======
async def main():
    if not env_ready():
        print("⚠️ Заполни .env: API_ID, API_HASH, BOT_TOKEN, USER_SESSION_STRING, ADMIN_ID")
        return

    # 1) Сначала поднимем Pyrogram-пользователя
    await init_pg_user()

    # 2) Затем соберём PTB-бота
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CallbackQueryHandler(cb_reset, pattern=r"^reset$"))
    app.add_handler(CallbackQueryHandler(cb_pick_chat, pattern=r"^pick_chat:\d+$"))
    app.add_handler(CallbackQueryHandler(cb_choose_chat, pattern=r"^choose_chat:-?\d+$"))
    app.add_handler(CallbackQueryHandler(cb_noop, pattern=r"^noop$"))
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT, on_private_text))

    print("✅ Бот (PTB) запущен. Напиши ему /start в Telegram.")
    await app.initialize()
    await app.start()
    try:
        await app.updater.start_polling()
        await asyncio.Event().wait()
    finally:
        await app.updater.stop()
        await app.stop()
        await app.shutdown()
        if pg_user:
            await pg_user.stop()
            print("🛑 Pyrogram user остановлен")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass