# test_bot.py — минимальный тест бота без сохранения сессии
import asyncio
asyncio.set_event_loop(asyncio.new_event_loop())

from pyrogram import Client, filters

API_ID = int(input("API_ID: "))
API_HASH = input("API_HASH: ")
BOT_TOKEN = input("BOT_TOKEN: ")

# in_memory=True — не писать сессию на диск (чтобы не залипала)
bot = Client(
    name=":memory:",  # специальное имя, чтобы не создавать файл session
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    in_memory=True
)

@bot.on_message(filters.command("start"))
async def start_handler(_, m):
    print(f"✅ Получено: {m.text!r} от id={m.from_user.id}")
    await m.reply_text("Бот получил /start — токен жив!")

async def main():
    async with bot:
        me = await bot.get_me()
        print(f"🟢 Запущен как @{me.username}. Отправь этому боту /start в Telegram.")
        await asyncio.Event().wait()

asyncio.run(main())