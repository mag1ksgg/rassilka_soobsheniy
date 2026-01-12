# fix_webhook.py — удаляем вебхук, чтобы polling начал получать апдейты
import asyncio
asyncio.set_event_loop(asyncio.new_event_loop())

from pyrogram import Client

API_ID = int(input("API_ID: "))
API_HASH = input("API_HASH: ")
BOT_TOKEN = input("BOT_TOKEN: ")

app = Client("fix_webhook", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

async def main():
    async with app:
        await app.delete_webhook(drop_pending_updates=True)
        me = await app.get_me()
        print(f"✅ Webhook удалён. Бот: @{me.username}. Теперь перезапусти polling-скрипт и отправь /start.")

asyncio.run(main())