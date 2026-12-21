"""
АВТО-ДИАЛОГ С ПРОДАВЦАМИ (21.12.2026, решения Савелия).

Сценарий (после первого письма «Ваше объявление ещё актуально? <ссылка>»):
  1. «да, актуально»       → «Можно мы разместим у себя на сайте ваше объявление? Бесплатно»
  2. «да» на размещение    → «Готово ✅ Ваше объявление уже на сайте <карточка>» + про привязку
  3. «что за сайт?»        → «Мы сделали сайт вроде авито…» + ссылка (дальше ждём ответ)
  4. «нет», «продано», непонятное, вопрос не по сценарию
                           → бот МОЛЧИТ, ставит пометку в таблице и шлёт Савелию
                             уведомление: дальше человек ведёт сам
  5. молчит 2 дня после «актуально?» → одно напоминание; ещё 2 дня тишины → «Молчит»

Если с отправляющего аккаунта в этот чат написал ЧЕЛОВЕК (не бот) — бот из
диалога выходит насовсем («Вручную»).

Здесь только ЛОГИКА: тексты, понимание ответа и переходы. Telegram, таблица и
сайт подключаются в outreach.py — так сценарий проверяется без сети
(sim_dialog.py).
"""
from __future__ import annotations

import json
import os
import random
from datetime import datetime, timedelta, timezone

# ── шаги диалога ──
ASKED_ACTUAL = "asked_actual"   # спросили «актуально?»
ASKED_PLACE = "asked_place"     # спросили «можно разместим?»
DONE = "done"                   # разместили, отправили ссылку
MANUAL = "manual"               # передали Савелию
SILENT = "silent"               # не ответил и на напоминание
ACTIVE = (ASKED_ACTUAL, ASKED_PLACE, DONE)

# ── что человек ответил (определяет ИИ) ──
YES = "yes"                # да / актуально / можно / согласие
NO = "no"                  # нет / не надо / против
SOLD = "sold"              # уже продано / сдано / неактуально
WHAT_SITE = "what_site"    # что за сайт? кто вы? откуда? (в т.ч. «да, а что за сайт?»)
THANKS = "thanks"          # спасибо / ок / 👍 — без вопросов
OTHER = "other"            # всё остальное — разбирает Савелий
INTENTS = (YES, NO, SOLD, WHAT_SITE, THANKS, OTHER)

# ── значения колонки «Написали?» в таблице ──
ST_ASKED = "Спросили"
ST_REMINDED = "Напомнили"
ST_ACTUAL = "Актуально"
ST_PLACED = "Разместили"
ST_MANUAL = "Вручную"
ST_SILENT = "Молчит"

SITE_URL = os.environ.get("SITE_PUBLIC_URL", "https://farang.market").rstrip("/")

# ─────────────────────────── ТЕКСТЫ ───────────────────────────
# Несколько вариантов там, где пишем первыми (антиспам Telegram), в ответах —
# ровно тексты Савелия.
REMIND_TEXTS = [
    "Подскажите, пожалуйста, объявление ещё актуально?",
    "Добрый день! Напомню про ваше объявление — оно ещё актуально?",
    "Здравствуйте! Объявление ещё в силе?",
]
ASK_PLACE_TEXTS = [
    "Можно мы разместим у себя на сайте ваше объявление? Бесплатно",
    "Можно мы разместим ваше объявление у себя на сайте? Бесплатно",
]
SITE_TEXT = ("Мы сделали сайт вроде авито, и сейчас наполняем его живыми объявлениями.\n\n"
             f"{SITE_URL}")
SITE_THEN_ASK = SITE_TEXT + "\n\nМожно разместим ваше объявление? Это бесплатно"
DONE_TEXT = ("Готово ✅\n"
             "Ваше объявление уже на сайте {url}\n"
             "После регистрации, объявление прикрепится к вашему телеграм\n\n"
             "Если страшно переходить по ссылке, наберите в Гугл «Фаранг Маркет», "
             "наш сайт будет 1 или 2 строчкой.")


def listing_url(listing_id: str | None) -> str:
    return f"{SITE_URL}/ru/listing/{listing_id}" if listing_id else f"{SITE_URL}/ru"


# ─────────────────────────── ПЕРЕХОДЫ ───────────────────────────
def decide(dlg: dict, intent: str) -> dict:
    """Что делать с ответом человека.

    dlg — запись диалога (stage, site_shown, listing_id …), intent — из INTENTS.
    Возвращает {'send': [тексты], 'stage': новый шаг, 'status': для таблицы
    или None, 'notify': True — позвать Савелия, 'reason': коротко для него}.
    """
    stage = dlg.get("stage")
    out = {"send": [], "stage": stage, "status": None, "notify": False, "reason": ""}

    def manual(reason):
        out.update(stage=MANUAL, status=ST_MANUAL, notify=True, reason=reason)
        return out

    if stage == ASKED_ACTUAL:
        if intent == YES:
            out.update(send=[random.choice(ASK_PLACE_TEXTS)], stage=ASKED_PLACE,
                       status=ST_ACTUAL)
            return out
        if intent == WHAT_SITE:
            # спрашивает, кто мы, — представимся и сразу спросим про размещение
            out.update(send=[SITE_THEN_ASK], stage=ASKED_PLACE, status=ST_ACTUAL)
            dlg["site_shown"] = True
            return out
        if intent == SOLD:
            return manual("объявление неактуально / продано")
        if intent == NO:
            return manual("ответил «нет» на «актуально?»")
        return manual("непонятный ответ")

    if stage == ASKED_PLACE:
        if intent == YES:
            out.update(send=[DONE_TEXT.format(url=listing_url(dlg.get("listing_id")))],
                       stage=DONE, status=ST_PLACED)
            return out
        if intent == WHAT_SITE and not dlg.get("site_shown"):
            out.update(send=[SITE_TEXT], stage=ASKED_PLACE)
            dlg["site_shown"] = True
            return out
        if intent == NO:
            return manual("не хочет размещать на сайте")
        if intent == SOLD:
            return manual("объявление неактуально / продано")
        if intent == WHAT_SITE:
            return manual("снова спрашивает про сайт")
        return manual("непонятный ответ")

    if stage == DONE:
        if intent in (THANKS, YES):
            return out  # «ок спасибо» — отвечать не нужно
        return manual("написал после размещения")

    return out  # MANUAL / SILENT — бот молчит


def due_reminder(dlg: dict, now: datetime, hours: float) -> str | None:
    """'remind' — пора напомнить, 'silent' — пора сдаться, None — ждём.
    Напоминаем только на шаге «актуально?» и только если человек не отвечал."""
    if dlg.get("stage") != ASKED_ACTUAL or dlg.get("got_reply"):
        return None
    last = _dt(dlg.get("last_out_at"))
    if not last or now - last < timedelta(hours=hours):
        return None
    return "silent" if dlg.get("reminded") else "remind"


def _dt(iso):
    try:
        d = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


# ─────────────────────────── ПОНИМАНИЕ ОТВЕТА (ИИ) ───────────────────────────
_SYSTEM = """Ты помогаешь понять ответ продавца в Telegram. Мы — сайт объявлений
farang.market (Таиланд). Мы написали продавцу первыми. Тебе дают наш последний вопрос
и ответ продавца (одно или несколько сообщений). Определи смысл ответа и верни ТОЛЬКО
JSON {"intent": "..."} — одно из:
- "yes"       — согласие: да, актуально, можно, давайте, конечно, ок (на наш вопрос);
- "no"        — отказ: нет, не надо, не размещайте, не интересно;
- "sold"      — уже продано / сдано / неактуально / нашли покупателя;
- "what_site" — спрашивает, что за сайт, кто мы, откуда номер, зачем, сколько стоит
                (даже если перед этим сказал «да»: «да, а что за сайт?» = what_site);
- "thanks"    — просто благодарит или «ок»/эмодзи, без вопросов (обычно после того,
                как мы сообщили, что разместили);
- "other"     — всё остальное: вопросы не по теме, торг, просьбы, ругань, непонятно.
Если сомневаешься — "other"."""

QUESTIONS = {
    ASKED_ACTUAL: "Ваше объявление ещё актуально?",
    ASKED_PLACE: "Можно мы разместим у себя на сайте ваше объявление? Бесплатно",
    DONE: "Готово, ваше объявление уже на сайте (ссылка).",
}


def ai_intent(stage: str, replies: list[str], call=None) -> str:
    """Смысл ответа одним словом из INTENTS. При любом сбое ИИ — OTHER
    (тогда ответ уйдёт Савелию — безопасная сторона).
    call — подмена ИИ для прогона без сети: call(system, user) -> str."""
    text = "\n".join(r.strip() for r in replies if r and r.strip())[:2000]
    if not text:
        return OTHER
    user = (f"Наш последний вопрос: «{QUESTIONS.get(stage, '')}»\n"
            f"Ответ продавца:\n{text}")
    try:
        raw = call(_SYSTEM, user) if call else _anthropic_call(_SYSTEM, user)
        from classify import _extract_json
        intent = str(_extract_json(raw).get("intent", "")).strip().lower()
    except Exception as e:  # noqa: BLE001
        print(f"  ⚠ ИИ не понял ответ ({type(e).__name__}: {e}) — отдаю Савелию")
        return OTHER
    return intent if intent in INTENTS else OTHER


def _anthropic_call(system: str, user: str) -> str:
    from classify import _MODEL, _get_client
    resp = _get_client().messages.create(
        model=_MODEL, thinking={"type": "disabled"}, max_tokens=60,
        system=system, messages=[{"role": "user", "content": user}])
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


# ─────────────────────────── ХРАНИЛИЩЕ ДИАЛОГОВ ───────────────────────────
DIALOGS_FILE = os.path.join(os.path.dirname(__file__), "dialogs.json")


def load(path: str | None = None) -> dict:
    path = path or DIALOGS_FILE
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save(data: dict, path: str | None = None) -> None:
    path = path or DIALOGS_FILE
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def new_dialog(account: str, link: str, listing_id: str | None, now: datetime,
               test: bool = False) -> dict:
    return {
        "account": account, "link": link, "listing_id": listing_id,
        "stage": ASKED_ACTUAL, "started_at": now.isoformat(),
        "last_out_at": now.isoformat(), "last_seen_id": 0, "bot_ids": [],
        "reminded": False, "got_reply": False, "site_shown": False,
        "test": test, "history": [],
    }
