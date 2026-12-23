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
        self.spambot = "Good news, no limits are currently applied to your account."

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
        if nick == ob.SPAMBOT:
            m = W.add(self.acct, nick, True, text)
            if W.spambot:
                W.add(self.acct, nick, False, W.spambot)
            return m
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

    async def get_dialogs(self, limit=200):
        class D:
            is_user = True
        out = []
        for (acct, nick), ms in W.chats.items():
            if acct == self.acct and ms:
                d = D()
                d.id, d.message = W.uid(nick), ms[-1]
                out.append(d)
        W.dialog_calls = getattr(W, "dialog_calls", 0) + 1
        return out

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
        self.settings = {"cold_on": True, "auto_on": True, "paused_accounts": [], "texts": {}}
        self.dialogs, self.messages, self.cmds, self.done = {}, {}, [], {}
        self.members = {"member_mia"}
        self.examples, self.info, self.down, self.lose_answer = [], None, False, False

    def cmd(self, kind, author, payload=""):
        c = {"id": len(self.cmds) + 1, "kind": kind, "author": author, "payload": payload}
        self.cmds.append(c)
        return c["id"]

    def ask(self, payload):
        if self.down:
            return None
        if payload["action"] == "outreach_sync":
            json.dumps(payload)  # всё должно ложиться в JSON
            for d in payload["dialogs"]:
                self.dialogs[d["author"]] = d
            for m in payload["messages"]:
                assert m["uid"] not in self.messages or self.lose_answer, "повтор " + m["uid"]
                self.messages[m["uid"]] = m
            for r in payload["results"]:
                self.done[r["id"]] = r
            self.info = payload.get("info") or self.info
            if self.lose_answer:
                return None
            return {"ok": True, "settings": self.settings, "examples": self.examples,
                    "commands": [c for c in self.cmds if c["id"] not in self.done]}
        if payload["action"] == "author_cards":
            return {"ok": True, "cards": {n.lower(): {"link": "https://t.me/bara/orig", "id": "id-orig"}
                                          for n in payload["nicks"] if n == "Re_Poster"}}
        if payload["action"] == "registered":
            return {"ok": True, "registered": [n for n in payload["nicks"] if n in self.members]}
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


AI_CALLS = []


def ai(system, user):
    import re
    AI_CALLS.append(user)
    t = user.rsplit("Ответ продавца:", 1)[1].lower()
    w = set(re.findall(r"[а-яёa-z]+", t))
    def out(intent, conf=0.95):
        return json.dumps({"intent": intent, "confidence": conf})
    if "сайт" in t or "кто вы" in t:
        return out("what_site")
    if "продан" in t:
        return out("sold")
    if "наверное" in t:
        return out("yes", 0.5)
    if "нет" in w:
        return out("no")
    if "спасибо" in t:
        return out("thanks")
    if w & {"да", "актуально", "давайте"}:
        return out("yes")
    return out("other", 0.4)


def run(**kw):
    asyncio.run(ob.send_all(ai_call=ai, client_factory=FakeClient, site=SITE, sheet=SHEET, **kw))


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
    st = ob._load_json(ob.STATE_FILE, None)
    if st:  # очередь собирается раз в час — в прогоне просим сразу
        st["queue_at"] = None
        ob._save_json(ob.STATE_FILE, st)


q("old_seller", "old", 24 * 20)        # старше 14 дней — пропуск
q("written_before", "wb", 10)           # в таблице «Да» — пропуск
q("refuser", "rf", 10)                  # реестр «отказ» — пропуск
q("selfreg", "sr", 10)                  # зарегистрирован — пропуск
q("in_review", "review", 10)            # на сайте ждёт модератора — пропуск
q("too_new", "new", 1)                  # моложе 3 ч — пока пропуск
for i, n in enumerate(["silent_sam", "manual_max", "sold_sue", "site_sid", "yes_yan"]):
    q(n, f"p{i}", 5 + i)                # yes_yan — самый свежий
q("member_mia", "mm", 6)                # есть аккаунт на сайте, таблица ещё не знает
q("two_ads", "review", 4)               # свежее — на модерации…
q("two_ads", "older", 20)               # …зато более раннее в каталоге
q("yes_yan", "p9", 30)                  # второе объявление того же автора — старее
q("closed_cleo", "cc", 4.5)             # личка закрыта
W.privacy.add("closed_cleo")

print("1) Первые письма: свежие первыми, по аккаунтам поровну, темп")
run()
d = dl.load()
sent = {a: v for a, v in d.items() if v["stage"] != dl.FAILED}
check(len(sent) == 2, f"за первый запуск 2 письма: {sorted(sent)}")
check(d["closed_cleo"]["stage"] == dl.FAILED and SITE.dialogs["closed_cleo"]["stage"] == dl.FAILED,
      "закрытая личка видна в панели «С ошибкой»")
check(SHEET.status.get("closed_cleo") == ob.ST_UNDELIVERABLE, "закрытая личка → «Не доставлено»")
accts = {v["account"] for v in sent.values()}
check(accts == {"1", "2"}, f"письма с двух аккаунтов: {accts}")
run()
check(len(dl.load()) == 3, "сразу повторный запуск — новых писем нет (темп 3–5 мин)")
for _ in range(6):
    tick(6)
    run()
d = dl.load()
names = set(d)
check({"silent_sam", "manual_max", "sold_sue", "site_sid", "yes_yan"} <= names,
      f"все пятеро получили «актуально?»: {sorted(names)}")
check(not names & {"old_seller", "written_before", "refuser", "selfreg", "in_review", "member_mia"},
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
acc1 = lambda: next(a for a in SITE.info["accounts"] if a["id"] == "1")  # noqa: E731
check(acc1()["block"]["kind"] == "peerflood" and acc1()["block"]["hours"] == 6
      and acc1()["spambot"]["verdict"] == "free", "в панели — причина, время отказа и ответ @SpamBot")
old = {"peerflood_streak": 2, "paused_until": (CLOCK[0] + timedelta(hours=20)).isoformat()}
old["pf_pause_end"] = old["paused_until"]
check(ob.block_info(old)["at"] == (CLOCK[0] - timedelta(hours=4)).isoformat(),
      "старая пауза без записанной причины: время отказа посчитано")
streak = ob._load_json(ob.STATE_FILE, {})["accounts"]["1"]["peerflood_streak"]
W.spambot = "Ваш аккаунт ограничен до 24 Dec 2026."
c = SITE.cmd("resume", "acc:1", "1"); tick(3); run()
check(not SITE.done[c]["ok"] and acc1()["block"], "Telegram подтвердил ограничение — пауза осталась")
W.spambot = ""
c = SITE.cmd("resume", "acc:1", "1"); tick(3); run()
check(not SITE.done[c]["ok"] and acc1()["block"], "@SpamBot молчит — пауза осталась")
W.spambot = "Ваш аккаунт свободен от каких-либо ограничений."
W.flood_accts.clear()
c = SITE.cmd("resume", "acc:1", "1"); tick(3); run()
check(SITE.done[c]["ok"] and acc1()["block"] is None, "ограничений нет — пауза снята")
a = {"peerflood_streak": 2, "paused_until": "x", "pf_pause_end": (CLOCK[0] + timedelta(hours=20)).isoformat()}
asyncio.run(ob.resume_account(FakeClient("s1"), a))
check(ob.peerflood_streak(a) == (3, False), "запустили раньше срока и снова отказ — пауза длиннее, а не с начала")
s_all = ob._load_json(ob.STATE_FILE, {})  # дальше прогон ждёт короткую паузу
s_all["accounts"]["1"].update(peerflood_streak=1, paused_until=(CLOCK[0] + timedelta(hours=6)).isoformat(),
                              pf_pause_end=(CLOCK[0] + timedelta(hours=6)).isoformat())
ob._save_json(ob.STATE_FILE, s_all)
W.flood_accts.clear()

print("\n8) Дневной лимит с разгоном")
a = {"started": ob._bkk_today()}
check(ob._cap_today(a) == 15, "первый день — 15")
a = {"started": (datetime.now(ob.BKK) - timedelta(days=3)).strftime("%Y-%m-%d")}
check(ob._cap_today(a) == 45, "четвёртый день — 45")
a = {"started": "2020-01-01"}
check(ob._cap_today(a) == 140, "потолок — 140")

print("\n9) ИИ сломался → ответ уходит Савелию")
check(dl.understand(dl.ASKED_ACTUAL, ["да вроде бы"], call=lambda s, u: 1 / 0)["intent"] == dl.OTHER,
      "сбой ИИ = «непонятно» = вам")
check(dl.decide({"stage": dl.ASKED_PLACE, "site_shown": True}, dl.WHAT_SITE)["stage"] == dl.MANUAL,
      "второй раз «что за сайт?» — вам")

print("\n10) Панель: переписка, команды, обучение")
for i, n in enumerate(["ann", "bob", "cat", "dan", "eve"]):
    q(n, f"z{i}", 4 + i)
def push():
    for _ in range(12):
        tick(6); run()
push()
check({"ann", "bob", "cat", "dan", "eve"} <= set(dl.load()), "пять новых получили письмо")
y = [m for m in SITE.messages.values() if m["author"] == "yes_yan"]
check([m["who"] for m in y][:4] == ["bot", "them", "bot", "them"], "вся переписка видна на сайте")
check(SITE.info["accounts"][0]["username"] == "farang_acc1", "сводка по аккаунтам на сайте")
reply("ann", "ну наверное")
tick(4); run()
a = SITE.dialogs["ann"]
m = [m for m in SITE.messages.values() if m["author"] == "ann"][-1]
check(a["needs_human"] and a["held_stage"] == dl.ASKED_ACTUAL and m["intent"] == "yes"
      and m["conf"] == 0.5, "неуверенный ответ → вам, с догадкой бота")
c = SITE.cmd("intent", "ann", "yes")
SITE.examples = [{"stage": dl.ASKED_ACTUAL, "text": "ну наверное", "intent": "yes"}]
tick(4); run()
check(SITE.done[c]["ok"] and stage("ann") == dl.ASKED_PLACE and not SITE.dialogs["ann"]["needs_human"],
      "вы сказали «это да» → бот сам продолжил сценарий")
calls = len(AI_CALLS)
reply("bob", "Ну, наверное!")
tick(4); run()
check(stage("bob") == dl.ASKED_PLACE and len(AI_CALLS) == calls, "второй такой же ответ понял сам, без ИИ")
c = SITE.cmd("text", "cat", "Здравствуйте, это Савелий")
run(); run()
said = W.said(dl.load()["cat"]["account"], "cat")
check(SITE.done[c]["ok"] and said.count("Здравствуйте, это Савелий") == 1, "ваш текст ушёл ровно один раз")
notes = len(W.notes)
reply("cat", "да"); tick(4); run()
check(stage("cat") == dl.MANUAL and SITE.dialogs["cat"]["needs_human"] and len(W.notes) == notes + 1,
      "после вашего ответа бот не встревает, а зовёт вас")
c = SITE.cmd("refuse", "cat"); run()
check(SHEET.consent_set.get("cat") == "отказ" and stage("cat") == dl.CLOSED, "«Отказ» — в реестре, больше не берём")

print("\n11) Сеть пропала посреди команды — двойной отправки нет")
SITE.lose_answer = True
c = SITE.cmd("text", "dan", "Одно сообщение"); run()
SITE.lose_answer = False; run()
real, calls_n = SITE.ask, [0]
def flaky(p):
    calls_n[0] += 1
    return None if p["action"] == "outreach_sync" and calls_n[0] > 1 else real(p)
c = SITE.cmd("text", "dan", "Второе сообщение")
SITE.ask = flaky; run(); SITE.ask = real; SITE.lose_answer = True; SITE.lose_answer = False
run(); run()
said = W.said(dl.load()["dan"]["account"], "dan")
check(said.count("Одно сообщение") == 1 and said.count("Второе сообщение") == 1, f"каждое по разу: {said[-2:]}")
check(SITE.done[c]["ok"], "итог команды дошёл после восстановления связи")

print("\n12) Выключатели")
SITE.settings["auto_on"] = False
was = len(W.said(dl.load()["eve"]["account"], "eve"))
reply("eve", "да"); tick(4); run()
check(len(W.said(dl.load()["eve"]["account"], "eve")) == was and SITE.dialogs["eve"]["needs_human"],
      "автоответы выключены — бот молчит и ждёт подтверждения")
SITE.settings["cold_on"] = False
q("late", "late", 5); q("late2", "late2", 6)
for _ in range(3):
    tick(30); run()
check("late" not in dl.load() and any(x["author"] == "late" for x in SITE.info["queue"]),
      "первые письма выключены — никому не пишет, но очередь видна")
SITE.settings.update(cold_on=True, paused_accounts=["1"]); tick(10); run()
check("late" in dl.load() and dl.load()["late"]["account"] == "2" and "late2" not in dl.load(),
      "аккаунт 1 на паузе — пишет только второй")
SITE.settings.update(paused_accounts=[]); SITE.down = True
before = set(dl.load()); tick(10); run()
check(set(dl.load()) == before, "сайт недоступен — новых писем нет")
SITE.down = False

print("\n13) Проверка на себе и тексты из панели; ночью — только команды")
SITE.settings["texts"] = {"first": ["Привет! Проверка"], "done": ["без ссылки"], "ask": ["Берём?"]}
c = SITE.cmd("test", "savely_test", "card-1")
before = set(dl.load()); run(in_hours=False)
d = dl.load()
check(set(d) - before == {"savely_test"}, "ночью ушло только тестовое письмо")
acc = d["savely_test"]["account"]
check(W.said(acc, "savely_test")[0].startswith("Привет! Проверка https://"), "текст из панели")
reply("savely_test", "да"); run(in_hours=False)
check(W.said(acc, "savely_test")[-1] == "Берём?", "тест отвечает даже при выключенных автоответах")
reply("savely_test", "👍"); run(in_hours=False)
check("listing/card-1" in W.said(acc, "savely_test")[-1], "«готово» без места под ссылку заменено стандартным")
check("savely_test" not in SHEET.status, "тест в таблицу не попал")
SITE.settings["texts"] = {}

print("\n14) Молчун ответил позже")
SITE.settings["auto_on"] = True
reply("silent_sam", "да, актуально"); tick(4); run()
check(stage("silent_sam") == dl.ASKED_PLACE, "диалог продолжился с вопроса про размещение")
b0 = W.dialog_calls; run()
check(W.dialog_calls - b0 == 2, "на проверку ответов — один запрос на аккаунт")

print("\n15) Очередь: все за две недели, кроме зарегистрированных")
check("two_ads" in dl.load() and dl.load()["two_ads"]["listing_id"] == "id-older",
      "свежее объявление не в каталоге — взято более раннее")
SITE.settings["cold_on"] = False
for i in range(330):
    q(f"mass{i}", f"m{i}", 5 + i * 0.5)
SITE.members |= {"mass0", "mass7"}
q("Re_Poster", "review", 9)
tick(6); run()
names = {x["author"] for x in SITE.info["queue"]}
check(SITE.info["queue_total"] >= 328 and {"mass1", "mass329"} <= names, "в очереди все, а не первые 60")
check(next(x for x in SITE.info["queue"] if x["author"] == "re_poster")["listing_id"] == "id-orig",
      "свежий пост — повтор: взята карточка по раннему посту")
check(not names & {"mass0", "mass7", "member_mia"}, "зарегистрированных в очереди нет")
check(SITE.info["queue_counts"]["registered"] >= 3, "сколько исключили — видно")
SITE.members.add("mass1"); SITE.settings["cold_on"] = True
CLOCK[0] = CLOCK[0].replace(hour=5) + timedelta(days=1)
run()
check("mass1" not in dl.load() and "mass2" in dl.load(), "зарегистрировался за последний час — уже не пишем")
SITE.members.add("mass2")
n = len(W.said(dl.load()["mass2"]["account"], "mass2"))
SITE.settings["cold_on"] = True
for _ in range(4):
    tick(60 * 13); run()
check(stage("mass2") == dl.CLOSED and len(W.said(dl.load()["mass2"]["account"], "mass2")) == n,
      "зарегистрировался после письма — не напоминаем")

print("\nЖурнал бота (хвост):")
print("".join(open(ob.LOG_FILE, encoding="utf-8").readlines()[-8:]))
print("ИТОГ:", "ВСЁ ЗЕЛЁНОЕ" if not FAILS else f"ОШИБОК {len(FAILS)}: {FAILS}")
sys.exit(1 if FAILS else 0)
