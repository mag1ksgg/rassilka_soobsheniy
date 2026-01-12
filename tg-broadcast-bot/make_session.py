import asyncio
# Создаём цикл событий заранее (нужно для Python 3.14, иначе Pyrogram ругается)
asyncio.set_event_loop(asyncio.new_event_loop())

from pyrogram import Client

API_ID = int(input("API_ID: ").strip())
API_HASH = input("API_HASH: ").strip()

async def main():
    async with Client("user_session_build", api_id=API_ID, api_hash=API_HASH) as app:
        s = await app.export_session_string()
        print("\n=== USER_SESSION_STRING ===\n" + s + "\n===========================\n")

asyncio.run(main())