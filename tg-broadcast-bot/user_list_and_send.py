# user_list_and_send.py — смотрим диалоги и пробуем отправку в группы
import os, asyncio
asyncio.set_event_loop(asyncio.new_event_loop())

from dotenv import load_dotenv
from pyrogram import Client, enums

load_dotenv()
API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "")
USER_SESSION_STRING = os.getenv("USER_SESSION_STRING", "")

async def main():
    async with Client(":memory:", api_id=API_ID, api_hash=API_HASH,
                      session_string=USER_SESSION_STRING, no_updates=True, in_memory=True) as app:
        me = await app.get_me()
        print(f"🟢 Вошли как @{me.username or me.id}")

        print("\n== Диалоги ==")
        groups = []
        async for d in app.get_dialogs():
            t = d.chat.type
            title = d.chat.title or d.chat.first_name or d.chat.username or str(d.chat.id)
            print(f"- {t.name:10} | {title} | id={d.chat.id}")
            if t in (enums.ChatType.SUPERGROUP, enums.ChatType.GROUP):
                groups.append((d.chat.id, title))

        # Пробуем отправить себе (Saved Messages) и в последний приват, если есть
        try:
            await app.send_message("me", "✅ self-check")
            print("OK: self-check в Избранное")
        except Exception as e:
            print("FAIL self-check:", e)

        # Пробуем в группы
        for cid, title in groups[:3]:
            try:
                await app.send_message(cid, "✅ тест в группу: ping")
                print(f"OK: отправлено в группу: {title} ({cid})")
            except Exception as e:
                print(f"FAIL группа {title} ({cid}): {e}")

asyncio.run(main())