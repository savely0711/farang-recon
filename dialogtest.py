"""
ЖИВОЙ ТЕСТ авто-диалога на ОДНОМ человеке (обычно — на себе).

  python3 dialogtest.py savely-k a1e35e92-5871-418c-9f35-416f115e3884

Первое слово — ник в Telegram (подчёркивание пишите дефисом: в VNC-консоли
Aeza нет Shift), второе — номер любой карточки на сайте. Бот с аккаунта 1
пишет «актуально?», потом 20 минут ждёт ваших ответов и отвечает по сценарию,
печатая каждый шаг. Таблицу и список «кому писали» НЕ трогает.
Прервать — Ctrl+C.
"""
import asyncio
import os
import sys
import time

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

import dialog as dl  # noqa: E402
import outreach as ob  # noqa: E402

MINUTES = 20


async def main(nick: str, listing_id: str):
    from telethon.sessions import StringSession
    from tgclient import tg_client
    sessions = ob._sessions()
    if not sessions:
        print("⛔ нет TG_SEND_SESSION_1 — сначала войдите: python3 loginsend.py")
        return
    acct_id = sorted(sessions)[0]
    client = tg_client(StringSession(sessions[acct_id]),
                       int(os.environ["TG_API_ID"]), os.environ["TG_API_HASH"])
    await client.connect()
    if not await client.is_user_authorized():
        print(f"⛔ аккаунт {acct_id} не залогинен")
        return
    me = await client.get_me()
    print(f"Пишу с @{me.username} → @{nick}")
    dialogs = dl.load()
    peers = ob._load_json(ob.PEERS_FILE, {})
    entity = await client.get_entity(nick)
    ob.peer_to_cache(peers, nick.lower(), entity)
    row = {"link": dl.listing_url(listing_id), "listing_id": listing_id}
    dlg = dl.new_dialog(acct_id, row["link"], listing_id, ob._now(), test=True)
    await ob._say(client, entity, dlg, ob.pick_message() + row["link"])
    dialogs[nick.lower()] = dlg
    dl.save(dialogs)
    print("✉ «актуально?» отправлено. Отвечайте в Telegram — жду "
          f"{MINUTES} мин (Ctrl+C — выйти).")
    acct = {}
    end = time.time() + MINUTES * 60
    try:
        while time.time() < end and dlg["stage"] in dl.ACTIVE:
            await asyncio.sleep(15)
            await ob.handle_replies(client, acct_id, acct, dialogs, peers, None,
                                    only_test=True)
            dl.save(dialogs)
            dlg = dialogs[nick.lower()]
        print(f"🏁 шаг диалога: {dlg['stage']}")
    finally:
        # тестовый диалог убираем, чтобы бот не продолжал его в боевом режиме
        dialogs.pop(nick.lower(), None)
        dl.save(dialogs)
        await client.disconnect()


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    asyncio.run(main(sys.argv[1].replace("-", "_").lstrip("@"), sys.argv[2]))
