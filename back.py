"""
РАЗОБРАТЬ ЗАНОВО отдельные посты (например, зря отброшенные как повтор).
Запуск:  python3 back.py phuketo 505396 505321
"""
import asyncio
import os
import sys
from collections import Counter

import outreach_queue
import prepare
from sheets import Sheet
from telethon.sessions import StringSession


async def main() -> None:
    channel, ids = sys.argv[1], sys.argv[2:]
    links = [f"https://t.me/{channel}/{i}" for i in ids]
    nicks = {r.get("link"): (r.get("author") or "").lstrip("@")
             for r in outreach_queue.read_all()}
    site, stats = prepare.Site(), Counter()
    schema = site.schema()
    async with prepare.tg_client(StringSession(os.environ["TG_SESSION"]),
                                 int(os.environ["TG_API_ID"]), os.environ["TG_API_HASH"]) as c:
        for link in links:
            if not nicks.get(link):
                print(f"  ⚠ автор не найден: {link}")
                continue
            await prepare.process_row(c, site, Sheet(), {"link": link, "nick": nicks[link]},
                                      stats, schema)
    print(f"\n🏁 {dict(stats)}")


asyncio.run(main())
