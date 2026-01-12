import os, asyncio
asyncio.set_event_loop(asyncio.new_event_loop())

from dotenv import load_dotenv
from pyrogram import Client
from pyrogram.errors import PeerIdInvalid

load_dotenv()
API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "")
USER_SESSION_STRING = os.getenv("USER_SESSION_STRING", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

async def main():
    async with Client(":memory:", api_id=API_ID, api_hash=API_HASH,
                      session_string=USER_SESSION_STRING, no_updates=True, in_memory=True) as app:
        me = await app.get_me()
        print(f"🟢 Вошли как @{me.username or me.id} (id={me.id})")

        # 0) Пишем СЕБЕ по ЧИСЛОВОМУ id
        try:
            await app.send_message(me.id, "✅ self-check по me.id")
            print("OK: self by me.id")
        except Exception as e:
            print("FAIL self by me.id:", e)

        # 1) «Разбудим» диалоги: напишем системным ботам
        for uname in ("SpamBot", "BotFather"):
            try:
                await app.send_message(uname, "ping")
                print(f"OK: wrote @{uname}")
            except Exception as e:
                print(f"FAIL @{uname}:", e)

        # 2) Попробуем ADMIN_ID (по числу) ещё раз
        try:
            await app.get_users(ADMIN_ID)  # импорт пира
            await app.send_message(ADMIN_ID, "✅ тест для ADMIN_ID после get_users")
            print("OK: sent to ADMIN_ID")
        except PeerIdInvalid as e:
            print("PeerIdInvalid on ADMIN_ID:", e)
        except Exception as e:
            print("FAIL ADMIN_ID:", e)

asyncio.run(main())