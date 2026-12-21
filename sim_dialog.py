"""
ПРОГОН БЕЗ СЕТИ авто-диалога (outreach.py + dialog.py).
Поддельные: Telegram (два аккаунта и продавцы-«актёры»), таблица, сайт, ИИ.
Файлы состояния — во временной папке. Запуск: python3 sim_dialog.py
"""
import asyncio
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

os.environ.update({"TG_SEND_SESSION_1": "s1", "TG_SEND_SESSION_2": "s2",
                   "OUTREACH_NOTIFY_TO": "savely_k", "TG_API_ID": "1", "TG_API_HASH": "x"})
for k in ("TG_SEND_SESSION_3", "TG_SEND_SESSION_4", "TG_SEND_SESSION_5", "SHEET_WEBHOOK_URL"):
    os.environ.pop(k, None)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import dialog as dl  # noqa: E402
import outreach as ob  # noqa: E402
import outreach_queue  # noqa: E402
from telethon.errors import PeerFloodError, UserPrivacyRestrictedError  # noqa: E402

TMP = tempfile.mkdtemp()
ob.CONTACTED_FILE = os.path.join(TMP, "contacted.json")
ob.STATE_FILE = os.path.join(TMP, "state.json")
ob.LOG_FILE = os.path.join(TMP, "log.txt")
ob.PEERS_FILE = os.path.join(TMP, "peers.json")
dl.DIALOGS_FILE = os.path.join(TMP, "dialogs.json")
outreach_queue.QUEUE_FILE = os.path.join(TMP, "queue.jsonl")

CLOCK = [datetime(2026, 12, 22, 3, 0, tzinfo=timezone.utc)]  # 10:00 Бангкок
ob._now = lambda: CLOCK[0]


async def _nosleep(*a, **k):
    return None
ob.asyncio.sleep = _nosleep

FAILS = []


def check(cond, what):
    print(("  ✅ " if cond else "  ❌ ") + what)
    if not cond:
        FAILS.append(what)


# ── «мир» Telegram ──
class Msg:
    def __init__(self, mid, out, text):
        self.id, self.out, self.message, self.media = mid, out, text, None


class World:
    def __init__(self):
        self.users = {}       # ник -> id
        self.chats = {}       # (акк, ник) -> [Msg]
        self.next_id = 100
        self.notes = []       # уведомления Савелию
        self.privacy = set()
        self.flood_accts = set()

    def uid(self, nick):
        return self.users.setdefault(nick, 1000 + len(self.users))

    def nick(self, uid):
        return next(n for n, u in self.users.items() if u == uid)

    def add(self, acct, nick, out, text):
        self.next_id += 1
        m = Msg(self.next_id, out, text)
        self.chats.setdefault((acct, nick), []).append(m)
        return m

    def said(self, acct, nick):
        return [m.message for m in self.chats.get((acct, nick), []) if m.out]


W = World()


class Ent:
    def __init__(self, uid):
        self.id, self.access_hash = uid, 7


class FakeClient:
    def __init__(self, session):
        self.acct = {"s1": "1", "s2": "2"}[session]

    async def connect(self):
        return None

    async def disconnect(self):
        return None

    async def is_user_authorized(self):
        return True

    async def get_me(self):
        class Me:
            username = f"farang_acc{self.acct}"
            first_name = "x"
        return Me()

    async def get_entity(self, nick):
        if nick in W.privacy:
            return Ent(W.uid(nick))
        return Ent(W.uid(nick))

    def _nick(self, ent):
        if isinstance(ent, str):
            return ent
        return W.nick(getattr(ent, "user_id", None) or ent.id)

    async def send_message(self, ent, text):
        nick = self._nick(ent)
        if nick == "savely_k":
            W.notes.append(text)
            return Msg(0, True, text)
        if nick in W.privacy:
            raise UserPrivacyRestrictedError(request=None)
        if self.acct in W.flood_accts:
            raise PeerFloodError(request=None)
        return W.add(self.acct, nick, True, text)

    async def get_messages(self, ent, limit=30, min_id=0):
        nick = self._nick(ent)
        ms = [m for m in W.chats.get((self.acct, nick), []) if m.id > min_id]
        return list(reversed(ms))[:limit]

    async def send_read_acknowledge(self, ent):
        return None


class FakeSheet:
    def __init__(self):
        self.status, self.consent = {"written_before": "Да"}, {"refuser": "отказ",
                                                               "selfreg": "зарегистрирован"}
        self.consent_set = {}

    def read_statuses(self):
        return dict(self.status)

    def read_consents(self):
        return dict(self.consent)

    def mark_written(self, a, v="Да"):
        self.status[a] = v
        return True

    def set_consent(self, a, st, reason=""):
        self.consent_set[a] = st
        return True


class FakeSite:
    def __init__(self):
        self.review = {"https://t.me/bara/review"}

    def ask(self, payload):
        assert payload.get("ids") is True
        st, ids = {}, {}
        for link in payload["links"]:
            if link in self.review:
                st[link] = "review"
            else:
                st[link] = "catalog"
                ids[link] = "id-" + link.rsplit("/", 1)[-1]
        return {"ok": True, "states": st, "ids": ids}


SHEET, SITE = FakeSheet(), FakeSite()


def ai(system, user):
    import re
    t = user.split("Ответ продавца:", 1)[1].lower()
    w = set(re.findall(r"[а-яёa-z]+", t))
    if "сайт" in t or "кто вы" in t:
        return '{"intent":"what_site"}'
    if "продан" in t:
        return '{"intent":"sold"}'
    if "нет" in w:
        return '{"intent":"no"}'
    if "спасибо" in t:
        return '{"intent":"thanks"}'
    if w & {"да", "актуально", "давайте"}:
        return '{"intent":"yes"}'
    return '{"intent":"other"}'


def run():
    asyncio.run(ob.send_all(ai_call=ai, client_factory=FakeClient, site=SITE, sheet=SHEET))


def tick(minutes):
    CLOCK[0] += timedelta(minutes=minutes)


def reply(nick, text):
    acct = dl.load()[nick]["account"]
    W.add(acct, nick, False, text)


def stage(nick):
    return dl.load().get(nick, {}).get("stage")


# ── очередь объявлений ──
def q(nick, slug, hours_ago):
    d = CLOCK[0] - timedelta(hours=hours_ago)
    outreach_queue.enqueue(nick, f"https://t.me/bara/{slug}", d)


q("old_seller", "old", 24 * 20)        # старше 14 дней — пропуск
q("written_before", "wb", 10)           # в таблице «Да» — пропуск
q("refuser", "rf", 10)                  # реестр «отказ» — пропуск
q("selfreg", "sr", 10)                  # зарегистрирован — пропуск
q("in_review", "review", 10)            # на сайте ждёт модератора — пропуск
q("too_new", "new", 1)                  # моложе 3 ч — пока пропуск
for i, n in enumerate(["silent_sam", "manual_max", "sold_sue", "site_sid", "yes_yan"]):
    q(n, f"p{i}", 5 + i)                # yes_yan — самый свежий
q("yes_yan", "p9", 30)                  # второе объявление того же автора — старее
q("closed_cleo", "cc", 4.5)             # личка закрыта
W.privacy.add("closed_cleo")

print("1) Первые письма: свежие первыми, по аккаунтам поровну, темп")
run()
d = dl.load()
check(set(d) == {"yes_yan", "closed_cleo"} or len(d) == 2, f"за первый запуск 2 письма: {sorted(d)}")
check(SHEET.status.get("closed_cleo") == ob.ST_UNDELIVERABLE, "закрытая личка → «Не доставлено»")
accts = {v["account"] for v in d.values()}
check(accts == {"1", "2"}, f"письма с двух аккаунтов: {accts}")
run()
check(len(dl.load()) == 2, "сразу повторный запуск — новых писем нет (темп 3–5 мин)")
for _ in range(6):
    tick(6)
    run()
d = dl.load()
names = set(d)
check({"silent_sam", "manual_max", "sold_sue", "site_sid", "yes_yan"} <= names,
      f"все пятеро получили «актуально?»: {sorted(names)}")
check(not names & {"old_seller", "written_before", "refuser", "selfreg", "in_review"},
      "старые / «Да» / отказ / зарегистрирован / на модерации — не тронуты")
check(SHEET.status.get("yes_yan") == dl.ST_ASKED, "в таблице «Спросили»")
check(d["yes_yan"]["listing_id"] == "id-p4",
      "у автора двух объявлений взято самое свежее, с номером карточки")
first = W.said(d["yes_yan"]["account"], "yes_yan")[0]
check("t.me/bara/p4" in first and "актуальн" in first.lower() or "в силе" in first.lower(),
      f"первое письмо со ссылкой на пост: «{first}»")
tick(60 * 3)
run()
check("too_new" in dl.load(), "объявление, которому стало 3+ ч, тоже получает письмо")

print("\n2) «Да» → «разместим?» → «да» → ссылка на карточку")
reply("yes_yan", "Здравствуйте, да")
tick(4); run()
check(stage("yes_yan") == dl.ASKED_PLACE, "спросили про размещение")
acc = dl.load()["yes_yan"]["account"]
check("разместим" in W.said(acc, "yes_yan")[-1], "текст «Можно мы разместим… Бесплатно»")
check(SHEET.status["yes_yan"] == dl.ST_ACTUAL, "таблица: «Актуально»")
reply("yes_yan", "Да, ссылку скинете потом?")
tick(4); run()
last = W.said(acc, "yes_yan")[-1]
check(stage("yes_yan") == dl.DONE and "Готово" in last
      and "farang.market/ru/listing/id-p4" in last, "«Готово ✅» + ссылка на карточку")
check(SHEET.status["yes_yan"] == dl.ST_PLACED and SHEET.consent_set.get("yes_yan") == "согласен",
      "таблица: «Разместили» + «согласен» в реестре")
n_before = len(W.said(acc, "yes_yan"))
reply("yes_yan", "Ок спасибо!")
tick(4); run()
check(len(W.said(acc, "yes_yan")) == n_before and stage("yes_yan") == dl.DONE,
      "«Ок спасибо» — бот промолчал")

print("\n3) «Что за сайт?» сразу на «актуально?»")
reply("site_sid", "А вы кто? Что за сайт?")
tick(4); run()
acc = dl.load()["site_sid"]["account"]
last = W.said(acc, "site_sid")[-1]
check(stage("site_sid") == dl.ASKED_PLACE and "вроде авито" in last and "Можно разместим" in last,
      "рассказали о сайте и спросили про размещение")
reply("site_sid", "давайте")
tick(4); run()
check(stage("site_sid") == dl.DONE, "после «давайте» — размещено")

print("\n4) «Нет, продано» → Савелию")
notes = len(W.notes)
reply("sold_sue", "нет, уже продано")
tick(4); run()
check(stage("sold_sue") == dl.MANUAL and SHEET.status["sold_sue"] == dl.ST_MANUAL,
      "передано вам, в таблице «Вручную»")
check(len(W.notes) == notes + 1 and "sold_sue" in W.notes[-1], "уведомление Савелию ушло")

print("\n5) Человек сам написал с аккаунта → бот выходит без уведомления")
acc = dl.load()["manual_max"]["account"]
W.add(acc, "manual_max", True, "Здравствуйте, это Савелий")
reply("manual_max", "да")
notes = len(W.notes)
tick(4); run()
check(stage("manual_max") == dl.MANUAL and len(W.notes) == notes, "бот вышел, уведомлений нет")

print("\n6) Молчун: напоминание через 2 дня, ещё через 2 — «Молчит»")
tick(60 * 49); run()
d = dl.load()["silent_sam"]
check(d["reminded"] and SHEET.status["silent_sam"] == dl.ST_REMINDED, "одно напоминание")
tick(60 * 49); run()
check(stage("silent_sam") == dl.SILENT and SHEET.status["silent_sam"] == dl.ST_SILENT,
      "«Молчит», больше не пишем")
cnt = len(W.said(dl.load()["silent_sam"]["account"], "silent_sam"))
tick(60 * 49); run()
check(len(W.said(dl.load()["silent_sam"]["account"], "silent_sam")) == cnt, "третьего письма нет")

print("\n7) Бан: PeerFlood → пауза, разгон заново, уведомление; ответы продолжаются")
for i in range(3):
    q(f"fresh{i}", f"f{i}", 4)
W.flood_accts.add("1")
notes = len(W.notes)
tick(6); run()
st = ob._load_json(ob.STATE_FILE, {})["accounts"]["1"]
check(st.get("paused_until") and st.get("started") == ob._bkk_today(), "аккаунт 1 на паузе, разгон с нуля")
check(any("ограничил" in n for n in W.notes[notes:]), "уведомление о бане")
W.flood_accts.clear()

print("\n8) Дневной лимит с разгоном")
a = {"started": ob._bkk_today()}
check(ob._cap_today(a) == 15, "первый день — 15")
a = {"started": (datetime.now(ob.BKK) - timedelta(days=3)).strftime("%Y-%m-%d")}
check(ob._cap_today(a) == 45, "четвёртый день — 45")
a = {"started": "2020-01-01"}
check(ob._cap_today(a) == 140, "потолок — 140")

print("\n9) ИИ сломался → ответ уходит Савелию")
check(dl.ai_intent(dl.ASKED_ACTUAL, ["да"], call=lambda s, u: 1 / 0) == dl.OTHER,
      "сбой ИИ = «непонятно» = вам")
check(dl.decide({"stage": dl.ASKED_PLACE, "site_shown": True}, dl.WHAT_SITE)["stage"] == dl.MANUAL,
      "второй раз «что за сайт?» — вам")

print("\nЖурнал бота (хвост):")
print("".join(open(ob.LOG_FILE, encoding="utf-8").readlines()[-8:]))
print("ИТОГ:", "ВСЁ ЗЕЛЁНОЕ" if not FAILS else f"ОШИБОК {len(FAILS)}: {FAILS}")
sys.exit(1 if FAILS else 0)
