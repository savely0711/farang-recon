"""
ДАТЫ ПОСТОВ TELEGRAM для объявлений, которые уже на сайте (db/67, db/68):
свежесть в ленте считается от даты поста. Новые посты шлют дату сами —
этот скрипт нужен один раз; повторный запуск берёт только то, где даты нет.
Пост удалён — берём дату ближайшего предыдущего сообщения группы.
Запуск:  python3 postdates.py
"""
import asyncio
import os
import re
from collections import defaultdict

import prepare
from telethon.errors import FloodWaitError
from telethon.sessions import StringSession

LINK = re.compile(r"^https://t\.me/(\w+)/(\d+)$")


def call(site, **body):
    r = site._client.post(site.url, json={"token": site.token, "action": "dates", **body})
    r.raise_for_status()
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(data)
    return data


async def main() -> None:
    site, seen, saved, bad = prepare.Site(), set(), 0, []
    async with prepare.tg_client(StringSession(os.environ["TG_SESSION"]),
                                 int(os.environ["TG_API_ID"]), os.environ["TG_API_HASH"]) as c:
        while True:
            links = [l for l in call(site)["links"] if l not in seen]
            if not links:
                break
            seen.update(links)
            by = defaultdict(dict)
            for l in links:
                m = LINK.match(l)
                if m:
                    by[m.group(1)][int(m.group(2))] = l
            for ch, ids in by.items():
                try:
                    ent = await c.get_entity(ch)
                    keys, items = sorted(ids), {}
                    for i in range(0, len(keys), 100):
                        part = keys[i:i + 100]
                        for k, m in zip(part, await c.get_messages(ent, ids=part)):
                            if not m or not m.date:
                                near = await c.get_messages(ent, limit=1, offset_id=k + 1)
                                m = near[0] if near else None
                                await asyncio.sleep(0.5)
                            if m and m.date:
                                items[ids[k]] = m.date.isoformat()
                        await asyncio.sleep(1)
                    n = call(site, items=items)["saved"] if items else 0
                    saved += n
                    print(f"  {ch}: {n} из {len(ids)}", flush=True)
                except FloodWaitError as e:
                    print(f"⏳ Telegram просит подождать {e.seconds} с — запустите позже")
                    return
                except Exception as e:  # noqa: BLE001
                    bad.append(ch)
                    print(f"  ⚠ {ch}: {e}")
            if bad and len(links) == 1000:
                break   # недоступные группы не должны закрыть остальные по кругу
    print(f"🏁 сохранено дат: {saved}; не вышло: {bad or 'нет'}")


asyncio.run(main())
