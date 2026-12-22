"""
ПОВТОРНЫЙ РАЗБОР ОТСЕЯННЫХ ПОСТОВ после смягчения правил (22.12.2026).

Берёт посты за 14 дней, которые авто-подготовка выбросила сама («не
объявление», ИИ не разобрал, раздел не подошёл). НЕ трогает то, что удалил
или снял человек, отклонила модерация сайта, и повторы.

  python3 redo.py        — сколько таких, ничего не меняет
  python3 redo.py try    — разобрать первые 40 для примера, никуда не отправляя
  python3 redo.py go     — вернуть в очередь и запустить подготовку в фоне
"""
import asyncio
import os
import subprocess
import sys
from collections import Counter

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

import outreach as ob  # noqa: E402
import outreach_queue  # noqa: E402
from nocard import outcomes, short  # noqa: E402

AGAIN = ("ИИ: это не объявление", "ИИ не ответил", "ИИ не смог составить", "категория «",
         "сайт отказал: category", "пост слишком длинный")


def pick() -> list:
    log = outcomes()
    rows = {}
    for r in outreach_queue.read_all():
        link = r.get("link")
        if link and ob._is_fresh(r) and log.get(link, "").startswith(AGAIN):
            rows[link] = {"link": link, "nick": (r.get("author") or "").lstrip("@"),
                          "why": log[link]}
    return list(rows.values())


async def trial(rows: list) -> None:
    import prepare
    from telethon.sessions import StringSession
    prepare.DRY = True
    site = prepare.Site()
    schema = site.schema()
    stats = Counter()
    async with prepare.tg_client(StringSession(os.environ["TG_SESSION"]),
                                 int(os.environ["TG_API_ID"]), os.environ["TG_API_HASH"]) as c:
        for r in rows:
            await prepare.process_row(c, site, None, r, stats, schema)
            await asyncio.sleep(1)
    print(f"\n🏁 проверка: стали объявлением {stats['dry']}, снова отсеяны {stats['fail']}")


def main() -> None:
    rows = pick()
    print(f"Отсеяно автоматикой за 14 дней: {len(rows)}")
    for why, n in Counter(short(r["why"]) for r in rows).most_common():
        print(f"  {n}  {why}")
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "try":
        asyncio.run(trial(rows[-40:]))
    elif mode == "go" and rows:
        from sheets import Sheet
        n = Sheet().set_site_bulk([{"link": r["link"], "value": "", "note": ""} for r in rows])
        print(f"вернул в очередь строк: {n}")
        subprocess.run([sys.executable, "preparenow.py", "300", "d14", "norealty"], cwd=ob.BASE)


if __name__ == "__main__":
    main()
