"""
С 22.12.2026 — «ИИ-МЕНЕДЖЕР»: ботом управляет панель /admin/outreach на сайте
(выключатели «Первые письма» и «Автоответы», тексты, ответы продавцам, проверка
на себе, поправки «верно / неверно», на которых бот учится). Связь — panel.py.
На сервере один раз python3 sendon.py; дальше всё с сайта. Команды из панели
выполняются в любое время, сам бот пишет только в окне 9–21.

С 21.12.2026 — АВТО-ДИАЛОГ (решения Савелия, сценарий — в dialog.py):
  - бот не только пишет первым, но и ВЕДЁТ переписку: «актуально?» → «можно
    разместим? бесплатно» → «готово ✅ + ссылка на карточку»; «что за сайт?» —
    рассказывает; «нет»/продано/непонятное — шлёт Савелию уведомление и молчит;
    молчуну через 2 дня одно напоминание, потом «Молчит»;
  - пишет ТОЛЬКО тем, чьё объявление сейчас в каталоге сайта (номер карточки
    даёт сайт: /api/recon action=states + ids), свежие объявления первыми
    (3 ч … 14 дней), не трогает «отказ»/«зарегистрирован» и всех, кому уже писали;
  - темп как у автодожима «Верни своё», но с разгоном: 3–5 мин между письмами
    одного аккаунта, в день 15 → +10/день → до 140; бан Telegram → пауза
    6/24/72 ч и разгон с 15 заново; окно 9–21 по Бангкоку; аккаунты по очереди;
  - cron каждые 3 минуты (outreach_on.py), повторный запуск при живом
    предыдущем — выход (outreach.lock); статусы шагов — в «Написали?» таблицы;
  - прогон без сети: python3 sim_dialog.py; живой тест на себе: dialogtest.py;
    сводка: python3 outreach.py report.

РАНЬШЕ (до 21.12.2026):
«Первое касание» — авто-отправка авторам объявлений (Направление 3, пункт 14).

ЧТО ДЕЛАЕТ за один запуск:
  - берёт очередь новых объявлений (outreach_queue.jsonl), которую наполняет
    разведка (parser.py) — только объявления с открытым ником автора;
  - отбирает тех, кому МОЖНО написать: объявление старше суток И автору ещё
    НИ РАЗУ не писали (вечный список contacted.json — один автор = одно
    сообщение навсегда);
  - с 2–3 личных аккаунтов Савелия (по очереди) шлёт короткое сообщение,
    каждый раз выбирая СЛУЧАЙНЫЙ вариант формулировки («Здравствуйте! Ваше
    объявление ещё актуально? <ссылка>» и т.п.) — одинаковый текст всем подряд
    антиспам Telegram замечает быстрее всего;
    дальше диалог Савелий ведёт сам, как человек;
  - соблюдает ЩАДЯЩИЙ режим: дневной лимит на аккаунт с ПРОГРЕВОМ (растёт по
    дням), случайные паузы, только «человеческие» часы по Бангкоку;
  - ГЛАВНОЕ ПРАВИЛО ТЕМПА: между двумя письмами ОДНОГО аккаунта проходит не
    меньше OUTREACH_MIN_GAP_MIN минут (по умолчанию 25) плюс случайная добавка
    до OUTREACH_GAP_JITTER_MIN минут — чтобы не выглядело «как по часам».
    Правило живёт в самом боте (в файле состояния), поэтому его не сломает ни
    сбитое расписание cron, ни настройка OUTREACH_PER_RUN больше единицы;
  - сразу записывает автора в contacted.json + строку в outreach.log;
  - если письмо не ушло, разбирается ПОЧЕМУ и больше не топчется на одном
    человеке: «нужен Premium» → статус «Премиум» в таблице (пишет Савелий сам),
    «личка закрыта / ника нет» → «Не доставлено», временный сбой → ещё пара
    попыток, потом тоже «Не доставлено». За один запуск пробует нескольких
    авторов подряд (MAX_ATTEMPTS), пока одно письмо не уйдёт.

БЕЗОПАСНОСТЬ (осознанный риск Савелия — рассылка первым это против правил TG):
  - по умолчанию ВЫКЛЮЧЕНО (OUTREACH_ENABLED=1 включает);
  - если Telegram ограничивает аккаунт (PeerFlood/FloodWait) — аккаунт ставится
    на паузу с нарастающим сроком: первая блокировка 6 ч, вторая ПОДРЯД сутки,
    третья и дальше трое суток. «Подряд» = новая блокировка случилась в течение
    OUTREACH_PEERFLOOD_RESET_HOURS часов (по умолчанию сутки) после того, как
    закончилась прошлая пауза. Прошли эти сутки спокойно или ушло хоть одно
    письмо — счёт начинается заново с 6 часов. Савелию в личку уходит
    предупреждение, чтобы простой не остался незамеченным;
  - адреса авторов запоминаются (peers.json): повторный поиск ника через
    Telegram не выполняется — меньше «спамных» обращений к API;
  - за один запуск с аккаунта уходит максимум OUTREACH_PER_RUN сообщений (по
    умолчанию 1) — реальный объём набирается частыми мелкими запусками (cron),
    так это выглядит по-человечески и размазано во времени.

Запуск: python3 outreach.py   (обычно из cron каждые ~20–30 мин в рабочие часы)
Тест без отправки: OUTREACH_DRY=1 python3 outreach.py  (только показывает, кому бы написал)
"""
import asyncio
import json
import os
import random
import sys
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv

load_dotenv()

# ── таймзона Таиланда (без перехода на летнее время) ──
BKK = timezone(timedelta(hours=7))

# ── настройки (значения по умолчанию — щадящие) ──
ENABLED = os.environ.get("OUTREACH_ENABLED") == "1"
DRY = os.environ.get("OUTREACH_DRY") == "1"
# ── текст письма: НЕСКОЛЬКО вариантов ──
# Один и тот же текст всем подряд — самый заметный признак рассылки для
# антиспама Telegram. Поэтому берём случайный вариант из списка. Формулировки
# нейтральные: подходят и продаже, и аренде, и услугам.
DEFAULT_MESSAGES = [
    "Здравствуйте! Ваше объявление ещё актуально? ",
    "Добрый день! Подскажите, объявление ещё в силе? ",
    "Добрый день! Ещё актуально? ",
    "Здравствуйте! Интересует ваше объявление — оно ещё актуально? ",
    "Здравствуйте! Подскажите, объявление ещё актуально? ",
    "Добрый день! Ваше объявление ещё в силе? ",
]
# можно переопределить из .env: варианты через «|»
_env_msgs = os.environ.get("OUTREACH_MESSAGES", "")
MESSAGES = [m for m in _env_msgs.split("|") if m.strip()] or DEFAULT_MESSAGES
# старая одиночная настройка: если задана — используется всегда (обратная совместимость)
MESSAGE_FIXED = os.environ.get("OUTREACH_MESSAGE", "").strip()


def pick_message() -> str:
    return MESSAGE_FIXED + " " if MESSAGE_FIXED else random.choice(MESSAGES)
MIN_AGE_HOURS = int(os.environ.get("OUTREACH_MIN_AGE_HOURS", "3"))
MAX_AGE_DAYS = int(os.environ.get("OUTREACH_MAX_AGE_DAYS", "14"))  # старше — скорее всего продано
DAILY_START = int(os.environ.get("OUTREACH_DAILY_START", "15"))   # старт прогрева
DAILY_MAX = int(os.environ.get("OUTREACH_DAILY_MAX", "140"))      # потолок в день
WARMUP_STEP = int(os.environ.get("OUTREACH_WARMUP_STEP", "10"))   # +N/день
PER_RUN = int(os.environ.get("OUTREACH_PER_RUN", "1"))            # макс. за 1 запуск/аккаунт
# ── ТЕМП: минимальный «отдых» аккаунта между двумя письмами ──
# Это главная защита от спешки. Считается по часам самого бота (файл состояния),
# а не по расписанию cron: даже если запуски пойдут чаще или PER_RUN окажется
# больше 1, письмо не уйдёт, пока не отдохнёт положенное.
MIN_GAP_MIN = int(os.environ.get("OUTREACH_MIN_GAP_MIN", "3"))   # минимум минут между письмами
GAP_JITTER_MIN = int(os.environ.get("OUTREACH_GAP_JITTER_MIN", "2"))  # случайная добавка 0..N мин
HOURS = os.environ.get("OUTREACH_HOURS", "9-21")                 # «человеческие» часы (Бангкок)
DELAY_MIN = int(os.environ.get("OUTREACH_DELAY_MIN", "10"))       # пауза перед письмом, сек
DELAY_MAX = int(os.environ.get("OUTREACH_DELAY_MAX", "40"))
# сколько авторов пробуем за один запуск, пока одно письмо не уйдёт (глухие
# авторы больше не съедают весь запуск)
MAX_ATTEMPTS = int(os.environ.get("OUTREACH_MAX_ATTEMPTS", "5"))
# столько неудач подряд по «временным» причинам — и автор помечается «Не доставлено»
FAIL_LIMIT = int(os.environ.get("OUTREACH_FAIL_LIMIT", "3"))
RETRY_DELAY_MIN = int(os.environ.get("OUTREACH_RETRY_DELAY_MIN", "5"))
RETRY_DELAY_MAX = int(os.environ.get("OUTREACH_RETRY_DELAY_MAX", "15"))
# кому в Telegram слать предупреждение, если рассылка встала (ник Савелия)
NOTIFY_TO = os.environ.get("OUTREACH_NOTIFY_TO", "").strip()
# «умная пауза» после PeerFlood: первая блокировка — 6 ч, вторая подряд — сутки,
# третья и дальше — трое суток.
PF_STEPS_HOURS = [
    int(x) for x in os.environ.get("OUTREACH_PEERFLOOD_STEPS", "6,24,72").split(",")
]
# Что считать «подряд». Счётчик обнуляется в двух случаях: (1) ушло удачное
# письмо; (2) после окончания прошлой паузы бот проработал столько часов без
# новой блокировки. Иначе редкие блокировки раз в несколько дней складывались бы
# в трёхсуточный простой — это неверно.
PF_RESET_HOURS = int(os.environ.get("OUTREACH_PEERFLOOD_RESET_HOURS", "24"))

# статусы в колонке «Написали?» таблицы-CRM
ST_DONE = "Да"
ST_TODO = "Нет"
ST_PREMIUM = "Премиум"        # пишут только Premium-аккаунты → Савелий напишет сам
ST_UNDELIVERABLE = "Не доставлено"  # личка закрыта, ник исчез и т.п.

BASE = os.path.dirname(__file__)
CONTACTED_FILE = os.path.join(BASE, "contacted.json")
STATE_FILE = os.path.join(BASE, "outreach_state.json")
LOG_FILE = os.path.join(BASE, "outreach.log")
# запомненные «адреса» авторов: чтобы не дёргать Telegram поиском ника заново
PEERS_FILE = os.path.join(BASE, "peers.json")

import outreach_queue


# ─────────────────────── маленькие хранилища ───────────────────────
def _load_json(path, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return default


def _save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _log(line: str) -> None:
    stamp = datetime.now(BKK).strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"{stamp}  {line}\n")
    print(line)


# ─────────────────────── вспомогательное ───────────────────────
def within_hours() -> bool:
    lo, hi = (int(x) for x in HOURS.split("-"))
    return lo <= datetime.now(BKK).hour < hi


def _norm_author(a) -> str:
    return (a or "").lstrip("@").strip().lower()


def _now():
    return datetime.now(timezone.utc)


def _parse_dt(iso):
    """Строка времени из файла состояния → дата. Мусор и пустота → None."""
    try:
        dt = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def gap_left_min(acct: dict) -> int:
    """Сколько минут аккаунту ещё «отдыхать» после прошлого письма (0 — можно слать)."""
    na = _parse_dt(acct.get("next_allowed_at"))
    if not na:
        return 0
    seconds = (na - _now()).total_seconds()
    return max(0, -(-int(seconds) // 60)) if seconds > 0 else 0


def set_next_allowed(acct: dict) -> int:
    """После удачного письма: запоминаем время и когда аккаунту можно снова."""
    wait = MIN_GAP_MIN + (random.randint(0, GAP_JITTER_MIN) if GAP_JITTER_MIN > 0 else 0)
    now = _now()
    acct["last_sent_at"] = now.isoformat()
    acct["next_allowed_at"] = (now + timedelta(minutes=wait)).isoformat()
    return wait


def peerflood_streak(acct: dict) -> tuple:
    """Какая это блокировка ПОДРЯД. Если после окончания прошлой паузы бот
    спокойно проработал PF_RESET_HOURS часов — счёт начинается заново.
    Возвращает (номер по счёту, было ли обнуление)."""
    prev_end = _parse_dt(acct.get("pf_pause_end"))
    if prev_end and (_now() - prev_end) >= timedelta(hours=PF_RESET_HOURS):
        return 1, True
    return acct.get("peerflood_streak", 0) + 1, False


def is_old_enough(row) -> bool:
    iso = row.get("date") or row.get("queued_at")
    if not iso:
        return False
    try:
        dt = datetime.fromisoformat(iso)
    except ValueError:
        return False
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return _now() - dt >= timedelta(hours=MIN_AGE_HOURS)


def _cap_today(acct: dict) -> int:
    """Дневной лимит с прогревом: растёт по дням с момента старта аккаунта."""
    started = acct.get("started")
    try:
        d0 = datetime.strptime(started, "%Y-%m-%d").date()
        days = (datetime.now(BKK).date() - d0).days
    except (TypeError, ValueError):
        days = 0
    return min(DAILY_MAX, DAILY_START + WARMUP_STEP * max(0, days))


def _refresh_day(acct: dict) -> None:
    today = datetime.now(BKK).strftime("%Y-%m-%d")
    if not acct.get("started"):
        acct["started"] = today
    if acct.get("day") != today:
        acct["day"] = today
        acct["sent_today"] = 0


def _sessions() -> dict:
    """Собирает сессии отправляющих аккаунтов из .env: TG_SEND_SESSION_1..5."""
    out = {}
    for i in range(1, 6):
        s = os.environ.get(f"TG_SEND_SESSION_{i}")
        if s:
            out[str(i)] = s
    return out


def classify_error(e) -> str:
    """Что за отказ: 'premium' (нужен Telegram Premium), 'permanent' (написать
    никогда не выйдет), 'retry' (похоже на временный сбой — попробуем позже)."""
    text = str(e).upper()
    if "PREMIUM" in text:
        return "premium"
    name = type(e).__name__
    permanent_names = {
        "UserPrivacyRestrictedError", "UsernameNotOccupiedError",
        "UsernameInvalidError", "UserIsBlockedError", "YouBlockedUserError",
        "InputUserDeactivatedError", "UserDeactivatedError", "UserBannedInChannelError",
        "PeerIdInvalidError", "UserIsBotError", "ForbiddenError", "ValueError",
    }
    if name in permanent_names:
        return "permanent"
    permanent_markers = (
        "PRIVACY", "USERNAME_NOT_OCCUPIED", "USERNAME_INVALID", "PEER_ID_INVALID",
        "USER_IS_BLOCKED", "USER_DEACTIVATED", "USER_BANNED", "CHAT_WRITE_FORBIDDEN",
        "NO USER HAS", "CANNOT FIND ANY ENTITY",
    )
    for marker in permanent_markers:
        if marker in text:
            return "permanent"
    return "retry"


async def notify(client, text: str) -> None:
    """Предупреждение Савелию в личку (с отправляющего аккаунта). Если ник не
    задан или отправить не вышло — просто пишем в лог, работу не ломаем."""
    if not NOTIFY_TO:
        return
    try:
        await client.send_message(NOTIFY_TO, text)
        _log(f"  🔔 предупредил {NOTIFY_TO}")
    except Exception as e:  # noqa: BLE001
        _log(f"  (не смог отправить предупреждение: {type(e).__name__}: {e})")


def peer_from_cache(peers: dict, author: str, acct_id: str | None = None):
    """Готовый «адрес» автора из памяти — тогда поиск ника через Telegram не нужен."""
    rec = peers.get(author)
    # «адрес» действует только для того аккаунта, который его получил
    if not rec or (acct_id is not None and rec.get("acct") != acct_id):
        return None
    try:
        from telethon.tl.types import InputPeerUser
        return InputPeerUser(int(rec["id"]), int(rec["hash"]))
    except (KeyError, TypeError, ValueError, ImportError):
        return None


def peer_to_cache(peers: dict, author: str, entity, acct_id: str | None = None) -> None:
    uid = getattr(entity, "id", None)
    ahash = getattr(entity, "access_hash", None)
    if uid is None or ahash is None:
        return
    peers[author] = {"id": uid, "hash": ahash, "acct": acct_id,
                     "at": datetime.now(timezone.utc).isoformat()}
    _save_json(PEERS_FILE, peers)


def _mark_bad(contacted, author, status, reason, acct_id):
    """Больше к этому автору не возвращаемся (локальная память бота)."""
    contacted["authors"][author] = {
        "status": status, "reason": reason,
        "at": datetime.now(timezone.utc).isoformat(), "account": acct_id,
    }
    _save_json(CONTACTED_FILE, contacted)


# ─────────────────────── авто-диалог (21.12.2026) ───────────────────────
import dialog as dl

REMIND_HOURS = float(os.environ.get("OUTREACH_REMIND_HOURS", "48"))  # тишина до напоминания
REPLY_PAUSE_MIN = int(os.environ.get("OUTREACH_REPLY_PAUSE_MIN", "8"))   # «печатает» перед ответом, сек
REPLY_PAUSE_MAX = int(os.environ.get("OUTREACH_REPLY_PAUSE_MAX", "25"))
QUEUE_V = 3  # поднять, если изменились правила отбора: очередь пересоберётся сразу
PANEL_QUEUE = 500  # сколько человек из очереди показываем в панели
LOCK_FILE = os.path.join(BASE, "outreach.lock")
SKIP_PRESENCE = ("отказ", "зарегистрирован")  # реестр согласий: таким не пишем
# агенты, чьи квартиры сайт сам берёт из их таблиц: с ними уже договорились
SKIP_AUTHORS = {"real_estate_thai", "evgenia_rent_pattaya"}


def _is_fresh(row) -> bool:
    """Объявление не моложе MIN_AGE_HOURS и не старше MAX_AGE_DAYS."""
    if not is_old_enough(row):
        return False
    iso = row.get("date") or row.get("queued_at")
    dt = _parse_dt(iso)
    return bool(dt) and _now() - dt <= timedelta(days=MAX_AGE_DAYS)


# ─────────────────────── отбор кандидатов ───────────────────────
def _chunks(items: list, size: int = 150):
    for i in range(0, len(items), size):
        yield items[i:i + size]


def registered_on_site(site, nicks: list) -> set | None:
    """Кто из них уже завёл аккаунт на сайте. Спрашиваем сайт напрямую: таблица
    узнаёт об этом только ночью. None — сайт не ответил (тогда не пишем никому)."""
    out = set()
    for part in _chunks(sorted(set(nicks)), 500):
        data = site.ask({"action": "registered", "nicks": part})
        if not data:
            return None
        out |= {_norm_author(n) for n in data.get("registered") or []}
    return out


def _skip_sets(contacted: dict, statuses: dict, dialogs: dict | None, consents: dict | None):
    """(кому уже писали, кому нельзя) — по таблице, реестру и памяти бота."""
    written = set(contacted.get("authors", {})) | set(dialogs or {})
    written |= {k for k, v in (statuses or {}).items()
                if str(v).strip() and str(v).strip() != ST_TODO}
    blocked = {k for k, v in (consents or {}).items()
               if str(v).strip().lower() in SKIP_PRESENCE}
    return written, blocked | SKIP_AUTHORS


def build_queue(site, contacted: dict, statuses: dict, dialogs: dict | None = None,
                consents: dict | None = None) -> tuple:
    """ВСЕ, кому можно написать: выкладывали объявление за MAX_AGE_DAYS дней,
    не зарегистрированы на сайте, им ещё не писали, не «отказ», и хотя бы одно
    их объявление сейчас в каталоге (берём самое свежее из таких).
    Возвращает (очередь — свежие первыми, счётчики для панели); (None, {}) —
    сайт не ответил."""
    written, blocked = _skip_sets(contacted, statuses, dialogs, consents)
    rows = [r for r in outreach_queue.read_all()
            if _norm_author(r.get("author")) and r.get("link") and _is_fresh(r)]
    rows.sort(key=lambda r: str(r.get("date") or r.get("queued_at") or ""), reverse=True)
    authors = {_norm_author(r["author"]) for r in rows}
    registered = registered_on_site(site, list(authors)) if authors else set()
    if registered is None:
        return None, {}
    # «зарегистрирован» из реестра — тоже зарегистрированные, просто узнали раньше
    registered |= {a for a in authors
                   if str((consents or {}).get(a, "")).strip().lower() == "зарегистрирован"}
    rest = authors - registered
    skip_blocked = rest & blocked
    skip_written = (rest - blocked) & written
    ok = rest - skip_blocked - skip_written
    live = live_on_site(site, [r for r in rows if _norm_author(r["author"]) in ok])
    if live is None:
        return None, {}
    queue, used = [], set()
    for r in live:
        a = _norm_author(r["author"])
        if a not in used:
            used.add(a)
            queue.append({"author": a, "link": r["link"], "listing_id": r["listing_id"],
                          "date": r.get("date")})
    # Свежий пост — повтор: карточка привязана к более раннему посту человека.
    # Тогда и спрашиваем про тот пост, по которому карточка сделана.
    left = sorted({r["author"].lstrip("@").strip() for r in rows
                   if _norm_author(r["author"]) in ok - used})
    for part in _chunks(left, 400):
        data = site.ask({"action": "author_cards", "nicks": part})
        for nick, card in ((data or {}).get("cards") or {}).items():
            a = _norm_author(nick)
            if a in ok and a not in used:
                used.add(a)
                date = next((r.get("date") for r in rows if _norm_author(r["author"]) == a), None)
                queue.append({"author": a, "link": card["link"], "listing_id": card["id"],
                              "date": date})
    queue.sort(key=lambda q: str(q.get("date") or ""), reverse=True)
    return queue, {"authors": len(authors), "registered": len(registered),
                   "written": len(skip_written), "blocked": len(skip_blocked),
                   "no_card": len(ok - used), "queue": len(queue)}


def next_from_queue(site, queue: list, contacted: dict, statuses: dict, dialogs: dict,
                    consents: dict, need: int = 10) -> list:
    """Первые `need` из готовой очереди, перепроверенные прямо сейчас: за час
    человек мог зарегистрироваться, а объявление — уйти из каталога."""
    written, blocked = _skip_sets(contacted, statuses, dialogs, consents)
    top = [q for q in queue if q["author"] not in written | blocked][:need]
    if not top:
        return []
    registered = registered_on_site(site, [q["author"] for q in top])
    if registered is None:
        return []
    return live_on_site(site, [q for q in top if q["author"] not in registered]) or []


def live_on_site(site, rows: list) -> list | None:
    """Оставляет только объявления, которые сейчас В КАТАЛОГЕ сайта, и
    добавляет им listing_id (для ссылки на карточку). None — сайт не ответил
    или старая версия без номеров: без карточки первыми не пишем."""
    out = []
    for part in _chunks(rows):
        data = site.ask({"action": "states", "links": [r["link"] for r in part], "ids": True})
        if not data:
            return None
        states, ids = data.get("states") or {}, data.get("ids")
        if ids is None:
            _log("⚠ сайт не отдал номера объявлений (нужна новая версия сайта) — "
                 "первые письма пропускаю")
            return None
        for r in part:
            if states.get(r["link"]) == "catalog" and ids.get(r["link"]):
                out.append({**r, "listing_id": ids[r["link"]]})
    return out


# ─────────────────────── отправка ───────────────────────
def _bkk_today() -> str:
    return datetime.now(BKK).strftime("%Y-%m-%d")


def _set(dlg: dict, sheet, author: str, **kw) -> None:
    """Поменять поля диалога; статус — ещё и в таблицу (кроме тестовых)."""
    dlg.update(kw)
    dlg["dirty"] = True
    if kw.get("status") and sheet and not dlg.get("test"):
        sheet.mark_written(author, kw["status"])


async def _say(client, entity, dlg: dict, text: str, who: str = "bot"):
    """Отправить сообщение в диалоге и запомнить, что это написал бот
    (who='me' — текст Савелия из панели)."""
    msg = await client.send_message(entity, text)
    mid = getattr(msg, "id", 0) or 0
    dlg.setdefault("bot_ids", []).append(mid)
    dlg["last_seen_id"] = max(int(dlg.get("last_seen_id") or 0), mid)
    dlg["last_out_at"] = _now().isoformat()
    dl.remember(dlg, who, text, f"{dlg.get('account')}:{mid}", _now(), stage=dlg.get("stage"))
    return msg


def _ban_pause(acct: dict) -> tuple:
    """Telegram ограничил аккаунт: пауза по ступеням 6/24/72 ч + разгон заново."""
    streak, restarted = peerflood_streak(acct)
    acct["peerflood_streak"] = streak
    hours = PF_STEPS_HOURS[min(streak, len(PF_STEPS_HOURS)) - 1]
    until = _now() + timedelta(hours=hours)
    acct["paused_until"] = until.isoformat()
    acct["pf_pause_end"] = until.isoformat()
    acct["started"] = _bkk_today()  # дневной лимит снова с DAILY_START
    acct["block"] = {"kind": "peerflood", "at": _now().isoformat(), "hours": hours}
    return streak, hours, until, restarted


def block_info(acct: dict) -> dict | None:
    """Почему аккаунт стоит — для панели. У пауз, поставленных до 23.12.2026,
    причина не записана: время отказа считаем от конца паузы."""
    until = _parse_dt(acct.get("paused_until"))
    if not until or _now() >= until:
        return None
    if acct.get("block"):
        return acct["block"]
    streak = int(acct.get("peerflood_streak") or 0)
    if streak and acct.get("pf_pause_end") == acct.get("paused_until"):
        hours = PF_STEPS_HOURS[min(streak, len(PF_STEPS_HOURS)) - 1]
        return {"kind": "peerflood", "hours": hours,
                "at": (until - timedelta(hours=hours)).isoformat()}
    return None


SPAMBOT = "SpamBot"  # официальный бот Telegram: говорит, ограничен ли аккаунт


def read_spambot(text: str) -> str:
    """free — ограничений нет, limited — есть, unknown — ответ не разобрали."""
    t = (text or "").lower()
    if "no limits are currently" in t or "свободен от" in t:
        return "free"
    if "limited" in t or "ограничен" in t:
        return "limited"
    return "unknown"


async def ask_spambot(client, acct: dict) -> dict:
    """Спросить у @SpamBot, есть ли на аккаунте ограничение. Ответ — в панель."""
    sent = await client.send_message(SPAMBOT, "/start")
    text = ""
    for _ in range(8):
        await asyncio.sleep(2)
        msgs = await client.get_messages(SPAMBOT, limit=5, min_id=getattr(sent, "id", 0) or 0)
        got = [m for m in msgs or [] if not getattr(m, "out", False) and (m.message or "").strip()]
        if got:
            text = max(got, key=lambda m: m.id).message.strip()
            break
    acct["spambot"] = {"at": _now().isoformat(), "text": text[:600],
                       "verdict": read_spambot(text) if text else "unknown"}
    _log(f"  🔎 @SpamBot: {acct['spambot']['verdict']} — {text[:120] or 'не ответил'}")
    return acct["spambot"]


async def try_spambot(client, acct: dict) -> None:
    """То же сразу после отказа Telegram; не вышло — работу не ломаем."""
    try:
        await ask_spambot(client, acct)
    except Exception as e:  # noqa: BLE001
        _log(f"  (не смог спросить @SpamBot: {type(e).__name__}: {e})")


async def resume_account(client, acct: dict) -> None:
    """«Проверить и запустить» из панели: паузу снимаем, только если Telegram
    сам говорит, что ограничений нет. Счёт отказов подряд НЕ обнуляем."""
    got = await ask_spambot(client, acct)
    if got["verdict"] == "limited":
        raise ValueError("Telegram подтвердил ограничение — пауза остаётся")
    if got["verdict"] != "free":
        raise ValueError("@SpamBot не дал понятного ответа — пауза остаётся")
    acct["paused_until"] = None
    acct["block"] = None
    # пауза закончилась сейчас: новый отказ в ближайшие сутки — «подряд»
    if acct.get("pf_pause_end"):
        acct["pf_pause_end"] = _now().isoformat()


async def _entity(client, peers: dict, author: str, acct_id: str):
    entity = peer_from_cache(peers, author, acct_id)
    if entity is None:
        entity = await client.get_entity(author)
        peer_to_cache(peers, author, entity, acct_id)
    return entity


async def fresh_chats(client) -> dict | None:
    """Последнее сообщение в каждом из свежих чатов: {id человека: номер}.
    ОДИН запрос вместо запроса на каждого продавца — иначе при сотнях диалогов
    Telegram начнёт тормозить аккаунт. None — список не прочитался."""
    try:
        chats = await client.get_dialogs(limit=200)
    except Exception as e:  # noqa: BLE001
        _log(f"  ⚠ список чатов не прочитан ({type(e).__name__}: {e})")
        return None
    out = {}
    for c in chats:
        if getattr(c, "is_user", True) and getattr(c, "message", None):
            out[c.id] = c.message.id
    return out


async def handle_replies(client, acct_id: str, acct: dict, dialogs: dict, peers: dict,
                         sheet, only_test: bool = False, ai_call=None, auto: bool = True,
                         examples: list | None = None) -> int:
    """Читает новые сообщения в чатах этого аккаунта и ведёт диалог по сценарию.
    auto=False — сам не отвечает: понял ответ и ждёт подтверждения в панели."""
    from telethon.errors import FloodWaitError, PeerFloodError
    mine = [(a, d) for a, d in dialogs.items()
            if d.get("account") == acct_id and d.get("stage") != dl.FAILED
            and (d.get("test") or not only_test)]
    if not mine:
        return 0
    tops = await fresh_chats(client)
    if tops is None:
        return 0
    handled = 0
    for author, dlg in mine:
        seen = int(dlg.get("last_seen_id") or 0)
        uid = (peers.get(author) or {}).get("id")
        if uid is not None and tops.get(int(uid), 0) <= seen:
            continue  # ничего нового
        try:
            entity = await _entity(client, peers, author, acct_id)
            msgs = await client.get_messages(entity, limit=30, min_id=seen)
        except FloodWaitError as e:
            _log(f"  ⏳ FloodWait {e.seconds}с при чтении — дочитаю в следующий запуск")
            break
        except Exception as e:  # noqa: BLE001
            _log(f"  ⚠ @{author}: не прочитал чат ({type(e).__name__}: {e})")
            continue
        msgs = sorted(msgs or [], key=lambda m: m.id)
        if not msgs:
            continue
        dlg["last_seen_id"] = max(seen, msgs[-1].id)
        bot_ids = set(dlg.get("bot_ids") or [])
        human_out = [m for m in msgs if getattr(m, "out", False) and m.id not in bot_ids]
        incoming = [m for m in msgs if not getattr(m, "out", False)]
        body = lambda m: (m.message or "").strip() or dl.NO_TEXT  # noqa: E731
        if incoming:
            dlg["got_reply"] = True
            dlg["last_in_at"] = _now().isoformat()
        was = dlg["stage"]
        if human_out:
            # в чат написал человек с этого аккаунта — дальше ведёт он
            for m in msgs:
                if m in human_out or m in incoming:
                    dl.remember(dlg, "me" if m in human_out else "them", body(m),
                                f"{acct_id}:{m.id}", _now(), stage=was)
            _set(dlg, sheet, author, stage=dl.MANUAL, status=dl.ST_MANUAL,
                 held_stage=was if was in dl.ACTIVE else dlg.get("held_stage"),
                 needs_human=msgs[-1] in incoming, reason="вы пишете сами")
            _log(f"  ✋ @{author}: в чат написали вручную — бот вышел из диалога")
            continue
        if not incoming:
            continue
        texts = [body(m) for m in incoming]
        # молчун всё-таки ответил — продолжаем с вопроса «актуально?»
        step = dl.ASKED_ACTUAL if was == dl.SILENT else was
        led_by_bot = step in dl.ACTIVE
        ask = step if led_by_bot else (dlg.get("held_stage") or dl.ASKED_ACTUAL)
        got = dl.understand(ask, texts, examples, call=ai_call)
        rec = dl.remember(dlg, "them", "\n".join(texts), f"{acct_id}:{incoming[-1].id}", _now(),
                          stage=ask, intent=got["guess"], conf=round(got["conf"], 2),
                          source=got["source"])
        handled += 1
        _log(f"  💬 @{author} [{was}] «{' / '.join(texts)[:120]}» → {got['guess']} "
             f"({got['source']}, {got['conf']:.2f})")
        if not led_by_bot:
            # диалог ведёт Савелий: показать в панели, позвать один раз
            call_him = not dlg.get("needs_human")
            _set(dlg, None, author, needs_human=True, reason="ответил вам", stage=dl.MANUAL)
            if call_him:
                await _call_owner(client, acct_id, author, dlg, texts)
            continue
        dlg["stage"] = step
        shown = dlg.get("site_shown")
        if auto or dlg.get("test"):
            act = dl.decide(dlg, got["intent"])
            if act["notify"] and got["intent"] == dl.OTHER and got["guess"] != dl.OTHER:
                act["reason"] = "бот не уверен, что понял"
        else:
            act = dl.decide(dict(dlg), got["intent"])
            if act["send"]:  # сам не отвечает — ждёт кнопки в панели
                act = {"send": [], "stage": dl.MANUAL, "status": None, "notify": True,
                       "reason": "автоответы выключены — подтвердите в панели"}
        try:
            await _send_all(client, entity, dlg, act["send"])
        except FloodWaitError as e:
            _log(f"  ⏳ @{author}: FloodWait {e.seconds}с — отвечу в следующий запуск")
            _undo(dlg, rec, was, shown, incoming)
            break
        except PeerFloodError:
            streak, hours, until, _ = _ban_pause(acct)
            _log(f"  🚫 аккаунт {acct_id}: PeerFlood при ответе — пауза {hours} ч")
            _undo(dlg, rec, was, shown, incoming)
            await try_spambot(client, acct)
            break
        except Exception as e:  # noqa: BLE001
            _log(f"  ⚠ @{author}: ответ не ушёл ({type(e).__name__}: {e}) — отдаю Савелию")
            act.update(stage=dl.MANUAL, status=dl.ST_MANUAL, notify=True,
                       reason=f"бот не смог ответить: {type(e).__name__}")
        _apply(dlg, sheet, author, act, step, got["guess"])
        if act["notify"]:
            await _call_owner(client, acct_id, author, dlg, texts)
    return handled


async def _send_all(client, entity, dlg, texts) -> None:
    if texts:
        try:
            await client.send_read_acknowledge(entity)
        except Exception:  # noqa: BLE001
            pass
    for text in texts:
        await asyncio.sleep(random.randint(REPLY_PAUSE_MIN, REPLY_PAUSE_MAX))
        await _say(client, entity, dlg, text)


def _undo(dlg, rec, was, shown, incoming) -> None:
    """Ответить не дали — вернуть всё как было, чтобы перечитать ответ снова."""
    dlg["history"] = [h for h in dlg["history"] if h is not rec]
    dlg.update(stage=was, site_shown=shown, last_seen_id=incoming[0].id - 1)


STEP_NO = {dl.ASKED_ACTUAL: 1, dl.ASKED_PLACE: 2, dl.DONE: 3}


def _apply(dlg: dict, sheet, author: str, act: dict, was: str, intent: str) -> None:
    """Записать итог шага: диалог, таблица, реестр согласий."""
    kw = {"stage": act["stage"], "last_intent": intent, "needs_human": act["notify"],
          "reason": act["reason"], "step": max(int(dlg.get("step") or 0),
                                               STEP_NO.get(act["stage"], 0))}
    if act["stage"] == dl.MANUAL:
        kw["held_stage"] = was
    if act["status"]:
        kw["status"] = act["status"]
    _set(dlg, sheet, author, **kw)
    if sheet and not dlg.get("test") and act["stage"] == dl.DONE and was != dl.DONE:
        try:
            sheet.set_consent(author, "согласен", "ответил «да» боту рассылки")
        except Exception:  # noqa: BLE001
            pass


async def _call_owner(client, acct_id, author, dlg, texts) -> None:
    me = await client.get_me()
    await notify(client, (
        f"🙋 Нужен ваш ответ: @{author} ({dlg.get('reason')}).\n"
        f"Написал(а): «{' / '.join(texts)[:400]}»\n"
        f"Переписка в аккаунте @{getattr(me, 'username', '') or acct_id}.\n"
        f"Ответить в панели: {dl.SITE_URL}/ru/admin/outreach/{author}\n"
        f"Карточка: {dl.listing_url(dlg.get('listing_id'))}"))


# ─────────────────────── команды из панели ───────────────────────
async def run_commands(client, acct_id: str, acct: dict, dialogs: dict, peers: dict,
                       sheet, panel, save, first_acct: bool) -> int:
    """Выполнить то, что Савелий нажал в панели, для диалогов этого аккаунта."""
    from telethon.errors import PeerFloodError
    n = 0
    for cmd in list(panel.commands):
        author, kind = _norm_author(cmd.get("author")), cmd.get("kind")
        payload = str(cmd.get("payload") or "")
        dlg = dialogs.get(author)
        if kind == "test":
            if not first_acct:
                continue
        elif kind == "resume":
            if payload != acct_id:
                continue
        elif dlg is None:
            panel.begin(cmd)
            panel.result(cmd, False, "бот не знает такого диалога")
            continue
        elif dlg.get("account") != acct_id:
            continue
        panel.begin(cmd)
        save()  # запомнить ДО отправки: лучше не отправить, чем отправить дважды
        try:
            if kind == "test":
                if dlg is not None and not dlg.get("test"):
                    raise ValueError("с этим человеком уже идёт настоящий диалог")
                entity = await _entity(client, peers, author, acct_id)
                await first_message(client, acct_id, acct, entity, author,
                                    {"link": dl.listing_url(payload), "listing_id": payload},
                                    dialogs, None, None, test=True)
            elif kind == "resume":
                await resume_account(client, acct)
            elif kind == "text":
                entity = await _entity(client, peers, author, acct_id)
                await _say(client, entity, dlg, payload, who="me")
                held = dlg["stage"] if dlg["stage"] in dl.ACTIVE else dlg.get("held_stage")
                _set(dlg, sheet, author, stage=dl.MANUAL, held_stage=held, needs_human=False,
                     reason="вы ответили", status=dl.ST_MANUAL)
            elif kind == "intent":
                await _confirmed(client, acct_id, dialogs, peers, sheet, author, dlg, payload)
            elif kind in ("close", "refuse"):
                if kind == "refuse" and sheet and not dlg.get("test"):
                    if not sheet.set_consent(author, "отказ", "отказался в переписке с ботом"):
                        raise RuntimeError("таблица не записала «отказ»")
                if kind == "refuse":
                    dlg["last_intent"] = dl.NO
                _set(dlg, None, author, stage=dl.CLOSED, needs_human=False,
                     reason="отказ — больше не берём" if kind == "refuse" else "разобрано")
            else:
                raise ValueError(f"неизвестная команда {kind}")
            panel.result(cmd, True)
            _log(f"  🖐 панель: {kind} → @{author}")
        except PeerFloodError:
            _, hours, _, _ = _ban_pause(acct)
            await try_spambot(client, acct)
            panel.result(cmd, False, f"Telegram ограничил аккаунт, пауза {hours} ч")
        except Exception as e:  # noqa: BLE001
            panel.result(cmd, False, str(e) if kind == "resume" and isinstance(e, ValueError)
                         else f"{type(e).__name__}: {e}")
            _log(f"  ⚠ панель: {kind} → @{author} не вышло ({type(e).__name__}: {e})")
        n += 1
        save()
    return n


async def _confirmed(client, acct_id, dialogs, peers, sheet, author, dlg, intent) -> None:
    """Савелий сказал, что значил ответ, — бот продолжает сценарий с того шага."""
    if intent not in dl.INTENTS:
        raise ValueError("неизвестный смысл ответа")
    step = dlg["stage"] if dlg["stage"] in dl.ACTIVE else (dlg.get("held_stage") or dl.ASKED_ACTUAL)
    if intent in (dl.NO, dl.SOLD):
        _set(dlg, sheet, author, stage=dl.CLOSED, held_stage=step, needs_human=False,
             last_intent=intent, status=dl.ST_MANUAL,
             reason="не хочет" if intent == dl.NO else "продано / неактуально")
        return
    trial = {**dlg, "stage": step}
    if intent == dl.WHAT_SITE:
        trial["site_shown"] = False  # Савелий просит рассказать — рассказываем
    act = dl.decide(trial, intent)
    if act["notify"]:  # сценария на такой ответ нет — остаётся за Савелием
        _set(dlg, None, author, last_intent=intent)
        return
    entity = await _entity(client, peers, author, acct_id)
    await _send_all(client, entity, dlg, act["send"])
    dlg["site_shown"] = trial.get("site_shown")
    _apply(dlg, sheet, author, act, step, intent)


async def first_message(client, acct_id, acct, entity, author, row, dialogs, contacted,
                        sheet, test=False) -> dict:
    """Первое письмо «актуально?» и заведение диалога."""
    dlg = dl.new_dialog(acct_id, row["link"], row.get("listing_id"), _now(), test=test)
    first = random.choice(dl.TEXTS["first"]) + " " if dl.TEXTS.get("first") else pick_message()
    await _say(client, entity, dlg, first + row["link"])
    dialogs[author] = dlg
    _set(dlg, sheet, author, status=dl.ST_ASKED)
    dl.save(dialogs)
    if contacted is not None and not test:
        contacted["authors"][author] = {
            "status": "sent", "at": _now().isoformat(), "account": acct_id,
            "link": row["link"],
        }
        _save_json(CONTACTED_FILE, contacted)
    return dlg


async def send_all(ai_call=None, client_factory=None, site=None, sheet=None,
                   in_hours: bool = True):
    """Один запуск: (0) команды из панели, (1) ответы во всех чатах,
    (2) напоминания, (3) новые письма. in_hours=False — ночь: только команды и тест.
    ai_call / client_factory / site / sheet — подмены для прогона без сети."""
    from telethon.errors import FloodWaitError, PeerFloodError

    sessions = _sessions()
    if not sessions:
        _log("⚠ нет ни одной сессии отправки (TG_SEND_SESSION_1..) — выходим")
        return

    state = _load_json(STATE_FILE, {"accounts": {}})
    contacted = _load_json(CONTACTED_FILE, {"authors": {}})
    contacted.setdefault("authors", {})
    peers = _load_json(PEERS_FILE, {})
    dialogs = dl.load()
    accounts = state.setdefault("accounts", {})
    total_sent = 0

    if site is None:
        from syncsite import Site
        site = Site()
    if not getattr(site, "ready", True):
        _log("⚠ нет SITE_API_URL/RECON_API_TOKEN — без сайта и панели не работаю")
        return
    if sheet is None and os.environ.get("SHEET_WEBHOOK_URL"):
        from sheets import Sheet
        sheet = Sheet()

    def save_all():
        dl.save(dialogs)
        _save_json(STATE_FILE, state)

    from panel import Panel
    panel = Panel(site, state)
    if not panel.sync(dialogs):
        _log("⚠ панель на сайте не ответила — работаю по последним настройкам")
    save_all()
    cfg = panel.cfg
    dl.apply_texts(cfg.get("texts"))
    cold_on, auto_on = bool(cfg["cold_on"]) and in_hours, bool(cfg["auto_on"])

    # Очередь целиком собираем раз в час (и сразу после обновления бота), а перед
    # отправкой перепроверяем её начало. Общая для аккаунтов.
    cands = []
    built_at = _parse_dt(state.get("queue_at"))
    rebuild = (state.get("queue_v") != QUEUE_V or not built_at
               or _now() - built_at > timedelta(hours=1))
    if cold_on or rebuild:
        # таблица — источник правды «кому уже писали»; не прочиталась → не пишем
        statuses = sheet.read_statuses() if sheet else {}
        consents = sheet.read_consents() if sheet else {}
        if statuses is None or consents is None:
            _log("⚠ таблица не прочиталась — новых писем сейчас не шлю")
        else:
            if rebuild:
                queue, counts = build_queue(site, contacted, statuses, dialogs, consents)
                if queue is None:
                    _log("⚠ сайт не ответил — очередь оставляю прежней")
                else:
                    state.update(queue=queue, queue_counts=counts, queue_v=QUEUE_V,
                                 queue_at=_now().isoformat())
                    _log(f"· очередь: авторов за {MAX_AGE_DAYS} дн. {counts['authors']}, "
                         f"зарегистрированы {counts['registered']}, уже писали "
                         f"{counts['written']}, отказ {counts['blocked']}, нет карточки "
                         f"{counts['no_card']} → в очереди {counts['queue']}")
            if cold_on:
                cands = next_from_queue(site, state.get("queue") or [], contacted,
                                        statuses, dialogs, consents)
    alive = set()

    if client_factory is None:
        from telethon.sessions import StringSession
        from tgclient import tg_client
        api_id = int(os.environ["TG_API_ID"])
        api_hash = os.environ["TG_API_HASH"]
        client_factory = lambda s: tg_client(StringSession(s), api_id, api_hash)  # noqa: E731

    for acct_id, session_str in sessions.items():
        acct = accounts.setdefault(acct_id, {})
        _refresh_day(acct)
        client = client_factory(session_str)
        try:
            await client.connect()
            if not await client.is_user_authorized():
                _log(f"⚠ аккаунт {acct_id}: сессия не залогинена — пропускаю")
                acct["ok"] = False
                continue
            acct["ok"] = True
            me = await client.get_me()
            acct["username"] = getattr(me, "username", "") or ""
            first_acct = not alive
            alive.add(acct_id)

            # 0. команды Савелия из панели
            await run_commands(client, acct_id, acct, dialogs, peers, sheet, panel,
                               save_all, first_acct)

            # 1. ответы — всегда, даже если аккаунт на паузе по первым письмам
            n = await handle_replies(client, acct_id, acct, dialogs, peers, sheet,
                                     only_test=not in_hours, ai_call=ai_call, auto=auto_on,
                                     examples=panel.examples)
            dl.save(dialogs)
            if n:
                _log(f"💬 аккаунт {acct_id}: обработано ответов {n}")

            # 2–3. писать первыми можно?
            if not cold_on or acct_id in (cfg.get("paused_accounts") or []):
                continue
            pu = _parse_dt(acct.get("paused_until"))
            if pu and _now() < pu:
                _log(f"⏸ аккаунт {acct_id} на паузе до {pu.isoformat()} — первым не пишу")
                continue
            acct["paused_until"] = acct["block"] = None
            left = gap_left_min(acct)
            if left:
                _log(f"⏱ аккаунт {acct_id}: следующее письмо через {left} мин")
                continue
            cap = _cap_today(acct)
            if acct.get("sent_today", 0) >= cap:
                _log(f"✓ аккаунт {acct_id}: дневной лимит {cap} исчерпан")
                continue

            # 2. напоминания молчунам (их писем — в общий лимит и темп)
            job = None
            waiting = [a for a, d in dialogs.items()
                       if d.get("account") == acct_id and not d.get("test")
                       and dl.due_reminder(d, _now(), REMIND_HOURS)]
            joined = registered_on_site(site, waiting) if waiting else set()
            for author, dlg in dialogs.items():
                if dlg.get("account") != acct_id or dlg.get("test"):
                    continue
                due = dl.due_reminder(dlg, _now(), REMIND_HOURS)
                if due and joined is None:
                    continue  # сайт не ответил — напомним в следующий раз
                if due and author in joined:
                    _set(dlg, None, author, stage=dl.CLOSED,
                         reason="зарегистрировался на сайте сам")
                    _log(f"  · @{author}: уже зарегистрирован — не напоминаю")
                    continue
                if due == "silent":
                    _set(dlg, sheet, author, stage=dl.SILENT, status=dl.ST_SILENT)
                    _log(f"  · @{author}: молчит и после напоминания — «{dl.ST_SILENT}»")
                elif due == "remind" and job is None:
                    job = ("remind", author, dlg)
            dl.save(dialogs)

            # 3. иначе — новое первое письмо
            attempts = 0
            fails = state.setdefault("fails", {})
            while True:
                if job is None:
                    while cands and attempts < MAX_ATTEMPTS:
                        row = cands.pop(0)
                        a = _norm_author(row["author"])
                        if a in dialogs or a in contacted["authors"]:
                            continue
                        job = ("first", a, row)
                        break
                if job is None:
                    break
                kind, author, payload = job
                job = None
                attempts += 1
                await asyncio.sleep(random.randint(DELAY_MIN, DELAY_MAX) if attempts == 1
                                    else random.randint(RETRY_DELAY_MIN, RETRY_DELAY_MAX))
                try:
                    entity = await _entity(client, peers, author, acct_id)
                    if kind == "remind":
                        await _say(client, entity, payload, dl.text_of("remind"))
                        _set(payload, sheet, author, reminded=True, status=dl.ST_REMINDED)
                        dl.save(dialogs)
                        _log(f"  🔁 @{author} ← напоминание, аккаунт {acct_id}")
                    else:
                        await first_message(client, acct_id, acct, entity, author, payload,
                                            dialogs, contacted, sheet)
                        _log(f"  ✉ @{author} ← аккаунт {acct_id}  {payload['link']}")
                except FloodWaitError as e:
                    until = _now() + timedelta(seconds=e.seconds + 30)
                    acct["paused_until"] = until.isoformat()
                    acct["block"] = {"kind": "floodwait", "at": _now().isoformat(),
                                     "hours": round(e.seconds / 3600, 1)}
                    _log(f"⏳ аккаунт {acct_id}: FloodWait {e.seconds}с — пауза до {until.isoformat()}")
                    if e.seconds >= 600:
                        await notify(client, (
                            f"⏳ Фаранг-рассылка: Telegram просит подождать "
                            f"{round(e.seconds / 3600, 1)} ч (аккаунт {acct_id})."))
                    break
                except PeerFloodError:
                    streak, hours, until, restarted = _ban_pause(acct)
                    _log(f"🚫 аккаунт {acct_id}: PeerFlood, подряд {streak}-й раз — пауза "
                         f"{hours} ч, разгон с {DAILY_START}/день заново")
                    await try_spambot(client, acct)
                    await notify(client, (
                        f"⚠️ Фаранг-рассылка: Telegram ограничил аккаунт {acct_id} "
                        f"(сообщения незнакомым), подряд {streak}-й раз.\nПауза {hours} ч — до "
                        f"{until.astimezone(BKK).strftime('%d.%m %H:%M')} по Бангкоку; потом "
                        f"начну снова с {DAILY_START} писем в день. Ответы в начатых "
                        "диалогах продолжаю."))
                    break
                except Exception as e:  # noqa: BLE001
                    ek = classify_error(e)
                    reason = f"{type(e).__name__}: {e}"
                    if kind == "remind":
                        payload["reminded"] = True  # второй раз не пробуем
                        _log(f"  ⚠ @{author}: напоминание не ушло ({reason})")
                    elif ek == "premium":
                        _mark_bad(contacted, author, "premium", reason, acct_id)
                        dialogs[author] = dl.failed_dialog(
                            acct_id, payload, "пишут только с Telegram Premium", ST_PREMIUM, _now())
                        if sheet:
                            sheet.mark_written(author, ST_PREMIUM)
                        _log(f"  ⭐ @{author}: пишут только Premium — «{ST_PREMIUM}»")
                    elif ek == "permanent":
                        _mark_bad(contacted, author, "undeliverable", reason, acct_id)
                        dialogs[author] = dl.failed_dialog(
                            acct_id, payload, "личка закрыта или ника нет", ST_UNDELIVERABLE, _now())
                        if sheet:
                            sheet.mark_written(author, ST_UNDELIVERABLE)
                        _log(f"  ↷ @{author}: написать не выйдет ({type(e).__name__})")
                    else:
                        n = fails.get(author, 0) + 1
                        fails[author] = n
                        if n >= FAIL_LIMIT:
                            fails.pop(author, None)
                            _mark_bad(contacted, author, "undeliverable", reason, acct_id)
                            dialogs[author] = dl.failed_dialog(
                                acct_id, payload, f"сбой: {reason}", ST_UNDELIVERABLE, _now())
                            if sheet:
                                sheet.mark_written(author, ST_UNDELIVERABLE)
                        _log(f"  ↻ @{author}: сбой ({reason}), попытка {n} из {FAIL_LIMIT}")
                    _save_json(STATE_FILE, state)
                    continue
                # успех
                fails.pop(author, None)
                acct["peerflood_streak"] = 0
                acct["pf_pause_end"] = None
                acct["sent_today"] = acct.get("sent_today", 0) + 1
                acct["total"] = acct.get("total", 0) + 1
                total_sent += 1
                wait = set_next_allowed(acct)
                _save_json(STATE_FILE, state)
                _log(f"  ⏱ аккаунт {acct_id}: сегодня {acct['sent_today']} из {cap}, "
                     f"следующее не раньше чем через {wait} мин")
                break
        finally:
            await client.disconnect()
            dl.save(dialogs)
            _save_json(STATE_FILE, state)

    # команда для аккаунта, который не вошёл, — сказать об этом в панели
    for cmd in list(panel.commands):
        panel.begin(cmd)
        panel.result(cmd, False, "аккаунт не в сети — войдите на сервере: loginsend.py")
    sent_to = set(dialogs)
    state["queue"] = [q for q in state.get("queue", []) if q["author"] not in sent_to]
    info = {
        "accounts": [{"id": a, "username": accounts[a].get("username", ""),
                      "ok": accounts[a].get("ok", False),
                      "sent_today": accounts[a].get("sent_today", 0),
                      "cap": _cap_today(accounts[a]),
                      "next_at": accounts[a].get("next_allowed_at"),
                      "paused_until": accounts[a].get("paused_until"),
                      "block": block_info(accounts[a]),
                      "spambot": accounts[a].get("spambot")}
                     for a in sessions if a in accounts],
        "queue": state["queue"][:PANEL_QUEUE], "queue_at": state.get("queue_at"),
        "queue_total": len(state["queue"]), "queue_counts": state.get("queue_counts"),
        "in_hours": in_hours, "hours": HOURS,
    }
    # второй заход: отдать сделанное. Команды, пришедшие за это время, не
    # начаты — сайт отдаст их снова в следующий запуск.
    panel.sync(dialogs, info)
    save_all()
    _log(f"🏁 запуск завершён; первых писем и напоминаний: {total_sent}")


# ─────────────────────── отчёт и тестовый показ ───────────────────────
def report() -> None:
    dialogs = dl.load()
    by = {}
    for d in dialogs.values():
        by[d.get("stage")] = by.get(d.get("stage"), 0) + 1
    names = {dl.ASKED_ACTUAL: "спросили «актуально?»", dl.ASKED_PLACE: "спросили «разместим?»",
             dl.DONE: "разместили", dl.MANUAL: "переданы вам", dl.SILENT: "молчат",
             dl.CLOSED: "разобраны", dl.FAILED: "не доставлено"}
    print(f"Диалогов всего: {len(dialogs)}")
    for k, v in names.items():
        print(f"  {v}: {by.get(k, 0)}")
    state = _load_json(STATE_FILE, {"accounts": {}})
    for aid, a in state.get("accounts", {}).items():
        a2 = dict(a)
        _refresh_day(a2)
        print(f"  аккаунт {aid}: сегодня {a2.get('sent_today', 0)} из {_cap_today(a2)}, "
              f"всего {a2.get('total', 0)}, пауза до {a2.get('paused_until') or '—'}")


def dry_preview():
    contacted = _load_json(CONTACTED_FILE, {"authors": {}})
    dialogs = dl.load()
    statuses, consents = {}, {}
    if os.environ.get("SHEET_WEBHOOK_URL"):
        from sheets import Sheet
        s = Sheet()
        statuses, consents = s.read_statuses() or {}, s.read_consents() or {}
    print("🧪 ТЕСТ: никому не пишу, только показываю план.\n")
    from syncsite import Site
    site = Site()
    live, counts = build_queue(site, contacted, statuses, dialogs, consents) if site.ready else (None, {})
    print(f"Отбор: {counts or 'сайт не ответил'}")
    for r in (live or [])[:15]:
        print(f"  → @{r['author']}  {r['link']}  → {dl.listing_url(r['listing_id'])}")
    print(f"\nАккаунтов: {len(_sessions())}; часы (Бангкок): {HOURS}; сейчас в окне: {within_hours()}")
    print(f"Темп: {MIN_GAP_MIN}–{MIN_GAP_MIN + GAP_JITTER_MIN} мин между письмами; в день "
          f"{DAILY_START} → +{WARMUP_STEP}/день → до {DAILY_MAX} на аккаунт")
    print(f"Уведомления Савелию: {NOTIFY_TO or '(ник не задан!)'}\n")
    report()


def main():
    arg = sys.argv[1].lower() if len(sys.argv) > 1 else ""
    if arg == "report":
        report()
        return
    dry = DRY or arg == "dry"
    if dry:
        dry_preview()
        return
    if not ENABLED:
        print("Отправка ВЫКЛЮЧЕНА. Включить: python3 sendon.py "
              "(тест без отправки: python3 outreach.py dry).")
        return
    import fcntl
    with open(LOCK_FILE, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("Прошлый запуск ещё идёт — выхожу.")
            return
        asyncio.run(send_all(in_hours=within_hours()))


if __name__ == "__main__":
    main()
