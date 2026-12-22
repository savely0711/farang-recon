"""
ПОЧЕМУ У ПРОДАВЦА НЕТ КАРТОЧКИ НА САЙТЕ — разбор тех, кого очередь
ИИ-менеджера пропустила со словами «объявления нет в каталоге».

Ничего не пишет и не тратит ИИ. Запуск:  python3 nocard.py
По каждому: что говорит сайт (ждёт проверки / снято / нет) и чем кончилась
авто-подготовка его последнего поста (prepare.log).
"""
import os
import re
from collections import Counter

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

import dialog as dl  # noqa: E402
import outreach as ob  # noqa: E402
import outreach_queue  # noqa: E402
from sheets import Sheet  # noqa: E402
from syncsite import Site  # noqa: E402

RANK = {"review": 0, "off": 1, "gone": 2}
NAME = {"review": "ЖДЁТ ПРОВЕРКИ в админке", "off": "СНЯТО с сайта", "gone": "НА САЙТЕ НЕТ (не дошло или удалено)"}


def outcomes() -> dict:
    """{ссылка: последний итог подготовки} из prepare.log."""
    out, link = {}, None
    path = os.path.join(ob.BASE, "prepare.log")
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = re.search(r"📄 @\S+ · (\S+)", line)
            if m:
                link = m.group(1)
                out[link] = "подготовка оборвалась"
            elif link and line.strip() and line.strip()[0] in "⛔🚫↩👤🕓✅":
                out[link] = line.strip()[1:].strip(" \ufe0f")[:90]
    return out


def short(why: str) -> str:
    """Причина без подробностей, чтобы одинаковые складывались."""
    if why.startswith("в ручную очередь"):
        return "ушло в ручную очередь, сейчас на сайте нет (удалено при разборе)"
    if why.startswith("ИИ не ответил"):
        return "ИИ не смог разобрать пост"
    if why.startswith("опубликовано"):
        return "было опубликовано, сейчас на сайте нет (удалено)"
    return re.sub(r"\d+", "N", why)


def main():
    site, sheet = Site(), Sheet()
    statuses, consents = sheet.read_statuses() or {}, sheet.read_consents() or {}
    contacted = ob._load_json(ob.CONTACTED_FILE, {"authors": {}})
    dialogs = dl.load()
    queue, counts = ob.build_queue(site, contacted, statuses, dialogs, consents)
    if queue is None:
        print("⛔ сайт не ответил")
        return
    written, blocked = ob._skip_sets(contacted, statuses, dialogs, consents)
    skip = written | blocked | {q["author"] for q in queue}
    rows = [r for r in outreach_queue.read_all()
            if ob._norm_author(r.get("author")) and r.get("link") and ob._is_fresh(r)
            and ob._norm_author(r["author"]) not in skip]
    skip = ob.registered_on_site(site, [ob._norm_author(r["author"]) for r in rows]) or set()
    rows = [r for r in rows if ob._norm_author(r["author"]) not in skip]
    rows.sort(key=lambda r: str(r.get("date") or ""))
    states = {}
    for part in ob._chunks([r["link"] for r in rows]):
        states.update((site.ask({"action": "states", "links": part}) or {}).get("states") or {})
    log = outcomes()
    best = {}
    for r in rows:  # от старых к новым: при равенстве побеждает свежее
        a, st = ob._norm_author(r["author"]), states.get(r["link"], "gone")
        if a not in best or RANK.get(st, 3) <= RANK.get(best[a][0], 3):
            best[a] = (st, r["link"], log.get(r["link"], "ещё не брали в работу"))
    print(f"Продавцов без карточки: {len(best)}")
    for st in ("review", "off", "gone"):
        mine = [v for v in best.values() if v[0] == st]
        print(f"\n{NAME[st]}: {len(mine)}")
        for why, n in Counter(short(v[2]) for v in mine).most_common():
            print(f"  {n}  {why}")
    print("\nПримеры «не объявление»:")
    print("  " + "  ".join(v[1].replace("https://t.me/", "") for v in best.values()
                         if "не объявление" in v[2]))


if __name__ == "__main__":
    main()
