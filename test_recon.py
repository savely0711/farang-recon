"""
Проверка питон-части разведки после перехода на мини-CRM «Присутствие».
Ничего не пишет в Google и не ходит в сеть. Запуск: python3 test_recon.py
"""
import json
import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

FAILED = []


def check(name, cond, extra=""):
    if cond:
        print(f"  ✅ {name}")
    else:
        FAILED.append(name)
        print(f"  ❌ {name}" + (f"\n       {extra}" if extra else ""))


# ─────────────── dedup.py ───────────────
print("\n1. Повторы объявлений (dedup.py)")
import dedup  # noqa: E402

tmpdir = tempfile.mkdtemp()
dedup.DEDUP_FILE = os.path.join(tmpdir, "dedup.json")
dedup.load()

TEXT = "Продам айфон 13, 15000 бат, Джомтьен"
dedup.remember("ivan", TEXT, "Барахолка")
check("тот же автор и тот же текст — повтор", dedup.is_dup("ivan", TEXT, "Барахолка"))
check("тот же автор, другой текст — новое объявление",
      not dedup.is_dup("ivan", "Продам макбук, 30000 бат", "Барахолка"))
check("другой автор, тот же текст — новое объявление",
      not dedup.is_dup("petr", TEXT, "Барахолка"))
check("@ и регистр ника не важны", dedup.is_dup("@IVAN", TEXT, "Барахолка"))
check("эмодзи, регистр и лишние пробелы не создают новую строку",
      dedup.is_dup("ivan", "🔥ПРОДАМ  Айфон 13 — 15000 бат!!! Джомтьен🔥", "Барахолка"))
check("изменённая цена = новое объявление (так и задумано)",
      not dedup.is_dup("ivan", "Продам айфон 13, 12000 бат, Джомтьен", "Барахолка"))

dedup.remember(None, "Отдам диван даром, Наклуа", "Барахолка")
check("пост без ника запоминается по каналу",
      dedup.is_dup("", "Отдам диван даром, Наклуа", "Барахолка"))
check("тот же текст без ника в ДРУГОМ канале — отдельное объявление",
      not dedup.is_dup("", "Отдам диван даром, Наклуа", "Аренда Паттайя"))
check("безымянный и именной ключи не склеиваются",
      dedup.make_key(None, TEXT, "Барахолка") != dedup.make_key("ivan", TEXT, "Барахолка"))

# --- склейка по почти тому же тексту и по фотографии (02.09.2026) ---
LONG = ("Продаю холодильник Samsung двухкамерный, состояние отличное, "
        "работает тихо, забрать самовывозом в Джомтьене, цена 8500 бат, "
        "торг уместен, пишите в личку")
NEAR = ("Продаю холодильник Samsung двухкамерный, состояние отличное, "
        "работает тихо, забрать самовывозом в Джомтьене, 8500 бат, торг "
        "уместен, пишите в личку, срочно")
OTHER = ("Сдаю студию в Пратамнаке на длительный срок, есть бассейн и "
         "спортзал, депозит два месяца, свободна с первого числа")
PH1 = "1010" * 16
PH2 = ("1010" * 16)[:-3] + "011"   # три бита разницы — то же фото
PH3 = "0011" * 16                   # совсем другое фото

dedup.remember("masha", LONG, "Барахолка", [PH1])
check("переписанный тем же продавцом пост — та же строка",
      dedup.is_dup("masha", NEAR, "Барахолка"))
check("другое объявление того же продавца — новая строка",
      not dedup.is_dup("masha", OTHER, "Барахолка"))
check("та же фотография, но цена другая — новая строка",
      not dedup.is_dup("masha", LONG.replace("8500", "7900"), "Барахолка", [PH1]))

NOPRICE = "Продаю велосипед горный, рама алюминий, катался мало, самовывоз"
NOPRICE2 = "Велик отдам в хорошие руки, Пратамнак, состояние живое, торг"
dedup.remember("kolya", NOPRICE, "Барахолка", [PH1])
check("то же фото при другом тексте — та же строка",
      dedup.is_dup("kolya", NOPRICE2, "Барахолка", [PH2]))
check("другое фото и другой текст — новая строка",
      not dedup.is_dup("kolya", NOPRICE2, "Барахолка", [PH3]))
check("то же фото у ДРУГОГО продавца — новая строка (это работа сайта)",
      not dedup.is_dup("sveta", NOPRICE2, "Барахолка", [PH1]))

dedup.save()
with open(dedup.DEDUP_FILE, encoding="utf-8") as f:
    saved = json.load(f)
check("файл сохранён в третьем формате", saved.get("v") == 3, str(saved)[:120])

# старый формат (ключи по никам) должен обнулиться
with open(dedup.DEDUP_FILE, "w", encoding="utf-8") as f:
    json.dump({"keys": ["deadbeef"]}, f)
dedup._keys = None
dedup.load()
check("файл старого формата сбрасывается", dedup._keys == set())

# ─────────────── classify.py ───────────────
print("\n2. Разбор ответа ИИ (classify.py)")
os.environ.setdefault("ANTHROPIC_API_KEY", "test")
import classify  # noqa: E402


def fake_client(payload_text):
    msg = types.SimpleNamespace(content=[types.SimpleNamespace(text=payload_text)])
    messages = types.SimpleNamespace(create=lambda **kw: msg)
    return types.SimpleNamespace(messages=messages)


classify._get_client = lambda: fake_client(
    '{"is_listing": true, "category": "realty", "price_thb": 25000, "is_business": true}')
r = classify.classify("Сдаём кондо, у нас в наличии 40 объектов")
check("бизнес распознан", r["is_business"] is True and r["seller_type"] == "бизнес", str(r))
check("категория и цена не сломались", r["category"] == "realty" and r["price_thb"] == 25000)

classify._get_client = lambda: fake_client(
    '{"is_listing": true, "category": "electronics", "price_thb": 15000, "is_business": false}')
r = classify.classify("Продам свой айфон")
check("частник распознан", r["is_business"] is False and r["seller_type"] == "частник", str(r))

classify._get_client = lambda: fake_client(
    '{"is_listing": true, "category": "electronics", "price_thb": 100}')
r = classify.classify("Старый ответ без нового поля")
check("ответ без is_business не роняет разбор (считаем частником)",
      r["seller_type"] == "частник", str(r))


def boom():
    raise RuntimeError("нет связи")


classify._get_client = boom
r = classify.classify("любой текст")
check("сбой ИИ: пост не теряется и уезжает в основную таблицу",
      r["category"] == "other" and r["seller_type"] == "частник", str(r))

r = classify.classify("")
check("пустой текст — не объявление", r["is_listing"] is False and "seller_type" in r)

# Разбор «грязных» ответов — в боевом логе такое реально встречалось
d = classify._extract_json(
    '{"is_listing": true, "category": "auto", "price_thb": 5000, "is_business": false}\n\n'
    'Пояснение: {"почему": "продаёт свой байк"}')
check("два JSON подряд: берём первый (раньше падало «Extra data»)",
      d["category"] == "auto" and d["price_thb"] == 5000, str(d))

d = classify._extract_json(
    '```json\n{"is_listing": true, "category": "other", "price_thb": null, '
    '"is_business": true}\n```')
check("ответ в ```json``` разбирается", d["is_business"] is True, str(d))

d = classify._extract_json(
    'Вот разбор: {"is_listing": true, "category": "realty", '
    '"price_thb": 20000, "is_business": false, "note": "цена {за месяц}"}')
check("вложенные скобки внутри строки не ломают разбор",
      d["category"] == "realty" and d["price_thb"] == 20000, str(d))

try:
    classify._extract_json("тут вообще нет ответа")
    check("текст без JSON поднимает ошибку", False)
except ValueError:
    check("текст без JSON поднимает ошибку", True)

# ─────────────── sheets.py ───────────────
print("\n3. Подготовка строки для таблицы (sheets.py)")
import sheets  # noqa: E402
from categories import ALL_CATEGORIES  # noqa: E402
from datetime import datetime  # noqa: E402

row = sheets.Sheet._row({
    "author": "ivan", "link": "https://t.me/g/1", "channel": "Барахолка",
    "category": "realty", "date": datetime(2026, 8, 17, 10, 30),
    "snippet": "Кондо\nу моря", "seller_type": "бизнес",
})
check("slug категории уходит в таблицу (по нему выбирается вкладка)",
      row["category_slug"] == "realty", str(row))
check("человекочитаемая категория тоже на месте",
      row["category"] == ALL_CATEGORIES["realty"], str(row["category"]))
check("тип продавца уходит в таблицу", row["seller_type"] == "бизнес")
check("перенос строки в описании убран", "\n" not in row["snippet"])

row_no_nick = sheets.Sheet._row({
    "author": None, "link": "https://t.me/g/2", "channel": "Барахолка",
    "category": "other", "date": datetime(2026, 8, 17, 11, 0),
    "snippet": "Диван", "seller_type": "частник",
})
check("объявление без ника готовится к записи (а не выбрасывается)",
      row_no_nick["author"] == "" and row_no_nick["link"] == "https://t.me/g/2")

# Неудача авто-подготовки: ячейка остаётся ПУСТОЙ, причина уходит в примечание
# (статус «Не вышло» упразднён 01.09.2026). Проверяем именно то, что улетает
# в скрипт таблицы, — сам запрос не отправляем.
sent = {}


class _FakeSheet(sheets.Sheet):
    def __init__(self):  # без сети и без .env
        self._token = "T"

    def _post_retry(self, payload, note=""):
        sent.clear()
        sent.update(payload)
        return True


_FakeSheet().set_site_fail("https://t.me/g/9", "нет фотографий")
check("неудача пишет ПУСТОЕ значение в «На сайте»", sent.get("value") == "", str(sent))
check("причина уходит в примечание", sent.get("note") == "нет фотографий", str(sent))
_FakeSheet().set_site_result("https://t.me/g/9", sheets.SITE_REVIEW)
check("успех идёт без примечания", sent.get("value") == "Ждёт модератора"
      and sent.get("note") == "", str(sent))
check("старые имена статусов ведут на новые",
      sheets.SITE_CATALOG == "На сайте" and sheets.SITE_GONE == "Снято")

# ─────────────── outreach_queue.py ───────────────
print("\n4. Очередь первого касания (outreach_queue.py)")
import outreach_queue  # noqa: E402

outreach_queue.QUEUE_FILE = os.path.join(tmpdir, "q.jsonl")
outreach_queue.enqueue("ivan", "https://t.me/g/1", None)
outreach_queue.enqueue(None, "https://t.me/g/2", None)
outreach_queue.enqueue("", "https://t.me/g/3", None)
q = outreach_queue.read_all()
check("в рассылку попал только автор с ником", len(q) == 1 and q[0]["author"] == "ivan",
      json.dumps(q, ensure_ascii=False))

# ─────────────── build.py (сборка карточки, этап 4) ───────────────
print("\n5. Сборка карточки объявления (build.py)")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
import build  # noqa: E402


class _FakeResp:
    def __init__(self, text):
        self.content = [types.SimpleNamespace(text=text, type="text")]


def fake_ai(answer):
    """Подменяет вызов ИИ заранее заданным ответом."""
    client = types.SimpleNamespace(
        messages=types.SimpleNamespace(create=lambda **kw: _FakeResp(answer))
    )
    build._client = client
    return client


fake_ai('{"ok": true, "title": "iPhone 13 128 ГБ", "description": "Состояние отличное.",'
        ' "price_thb": 15000, "is_free": false, "is_negotiable": false,'
        ' "category": "electronics"}')
card = build.build_listing("Продам айфон 13, 15000 бат, пишите в личку @ivan")
check("карточка собрана", card["ok"] and card["title"] == "iPhone 13 128 ГБ",
      json.dumps(card, ensure_ascii=False))
check("цена числом", card["price_thb"] == 15000 and not card["is_free"])
check("без подкатегории и признаков карточка всё равно валидна",
      card["subcategory"] is None and card["district"] is None and card["attrs"] == {})

# Подкатегория, район и признаки (справочник приходит с сайта)
SCHEMA = {
    "subcategories": [{"slug": "realty-condo", "name": "Квартиры и кондо",
                       "section": "realty"}],
    "districts": [{"slug": "jomtien", "name": "Джомтьен"}],
    "attrs": {"realty": [
        {"key": "deal", "type": "select", "name": "Тип сделки", "unit": None,
         "subcats": "*", "showIf": None,
         "options": [{"value": "rent", "name": "Аренда"}]},
        {"key": "bedrooms", "type": "select", "name": "Спальни", "unit": None,
         "subcats": ["realty-condo"], "showIf": None,
         "options": [{"value": "2", "name": "2"}]},
    ]},
}
hint = build._schema_hint(SCHEMA)
check("в подсказку попали подкатегории", "realty-condo: Квартиры и кондо" in hint, hint)
check("в подсказку попали районы", "jomtien — Джомтьен" in hint)
check("в подсказку попали признаки и их варианты",
      "bedrooms (select)" in hint and "rent=Аренда" in hint)
check("ограничение признака по подкатегории видно",
      "только для: realty-condo" in hint)
check("пустой справочник не ломает подсказку", build._schema_hint({}) == "")

fake_ai('{"ok": true, "title": "Кондо 2 спальни", "description": "У моря.",'
        ' "price_thb": null, "is_free": false, "is_negotiable": true,'
        ' "category": "realty", "subcategory": "realty-condo",'
        ' "district": "jomtien", "attrs": {"deal": "rent", "bedrooms": "2"}}')
full = build.build_listing("Сдам кондо 2 спальни в Джомтьене, договорная", SCHEMA)
check("подкатегория и район дошли",
      full["subcategory"] == "realty-condo" and full["district"] == "jomtien",
      json.dumps(full, ensure_ascii=False))
check("признаки дошли", full["attrs"] == {"deal": "rent", "bedrooms": "2"})

fake_ai('{"ok": true, "title": "Стол", "description": "", "price_thb": 500,'
        ' "is_free": false, "is_negotiable": false, "category": "furniture",'
        ' "attrs": "не объект"}')
bad = build.build_listing("Продам стол 500 бат")
check("мусор вместо признаков не роняет разбор", bad["ok"] and bad["attrs"] == {})

fake_ai('{"ok": false}')
check("не объявление — отказ", not build.build_listing("Кто знает хорошего врача?")["ok"])

fake_ai('{"ok": true, "title": "Диван", "description": "", "price_thb": null,'
        ' "is_free": false, "is_negotiable": false, "category": "furniture"}')
check("без цены и без «даром» — не публикуем",
      not build.build_listing("Отдам диван")["ok"])

fake_ai('{"ok": true, "title": "Диван", "description": "", "price_thb": null,'
        ' "is_free": true, "is_negotiable": false, "category": "furniture"}')
free = build.build_listing("Отдам диван даром")
check("«даром» проходит без цены", free["ok"] and free["is_free"] and free["price_thb"] is None)

fake_ai('{"ok": true, "title": "Байк", "description": "", "price_thb": 500,'
        ' "is_free": false, "is_negotiable": true, "category": "auto"}')
both = build.build_listing("Сдам байк 500 бат, торг")
check("цена сильнее «договорной»", both["price_thb"] == 500 and not both["is_negotiable"])

fake_ai('{"ok": true, "title": "Что-то", "description": "", "price_thb": 100,'
        ' "is_free": false, "is_negotiable": false, "category": "other"}')
check("категория other на сайт не идёт", not build.build_listing("Всякое")["ok"])

# --- Услуги (сессия 4, 07.09.2026) -----------------------------------------
# У мастеров цены в посте часто нет вовсе. Раньше такое объявление отбивалось
# ещё до сайта («цена не разобрана») — теперь считается «договорным».
fake_ai('{"ok": true, "title": "Уборка квартир", "description": "Выезд по Паттайе.",'
        ' "price_thb": null, "is_free": false, "is_negotiable": false,'
        ' "category": "services", "subcategory": "services-home"}')
serv = build.build_listing("Уборка квартир, цена по запросу")
check("услуга без цены = «договорная», а не отказ",
      serv["ok"] and serv["is_negotiable"] and serv["price_thb"] is None,
      json.dumps(serv, ensure_ascii=False))
check("подкатегория услуги дошла", serv["subcategory"] == "services-home")

fake_ai('{"ok": true, "title": "Стул", "description": "", "price_thb": null,'
        ' "is_free": false, "is_negotiable": false, "category": "furniture"}')
check("послабление по цене НЕ распространилось на вещи",
      not build.build_listing("Продам стул")["ok"])
nop = build.build_listing("Продам стул", allow_no_price=True)
check("режим «всё на сайт»: вещь без цены собирается, цена пустая",
      nop["ok"] and nop["price_thb"] is None and not nop["is_negotiable"])

# Примеры к подкатегориям приходят с сайта (поле hint) и попадают в подсказку.
SCHEMA_SERV = {"subcategories": [
    {"slug": "services-home", "name": "Уборка и помощь по дому",
     "section": "services", "hint": "уборка квартир, мойка окон, няня"},
    {"slug": "transport-moto", "name": "Мотоциклы и скутеры",
     "section": "transport"},
]}
hs = build._schema_hint(SCHEMA_SERV)
check("примеры подкатегории попали в подсказку",
      "например: уборка квартир, мойка окон, няня" in hs, hs)
check("подкатегория без примеров не ломает строку",
      "transport-moto: Мотоциклы и скутеры (раздел transport)" in hs, hs)


def boom(**kw):
    raise RuntimeError("ИИ недоступен")


build._client = types.SimpleNamespace(
    messages=types.SimpleNamespace(create=boom)
)
check("сбой ИИ не роняет прогон", not build.build_listing("Продам стол")["ok"])

# ─────────────── prepare.py (разбор ссылки) ───────────────
print("\n6. Авто-подготовка (prepare.py)")
import prepare  # noqa: E402

m = prepare.LINK_RE.match("https://t.me/baraholka_pattaya/12345")
check("ссылка на пост разбирается", bool(m) and m.group(1) == "baraholka_pattaya"
      and m.group(2) == "12345")
check("ссылка со слэшем на конце тоже",
      bool(prepare.LINK_RE.match("https://t.me/g/7/")))
check("чужая ссылка отбрасывается",
      not prepare.LINK_RE.match("https://example.com/g/7"))
check("приватная ссылка (t.me/c/...) не берётся",
      not prepare.LINK_RE.match("https://t.me/c/1234567/89"))

# ─────────────── непонятные посты не теряем (22.12.2026) ───────────────
print("\n6а. Непонятный пост: фото → ручная очередь")
import asyncio  # noqa: E402


def _run_post(answers, photos, text="Продам за 8000₽ @ivan +66 81 234 5678", site_errors=()):
    """Прогон process_row с поддельными Telegram, ИИ и сайтом."""
    seen, sent, marks = [], [], []
    left = list(answers)

    def create(**kw):
        seen.append(kw["messages"][0]["content"])
        a = left.pop(0)
        if isinstance(a, Exception):
            raise a
        return _FakeResp(a)
    build._client = types.SimpleNamespace(messages=types.SimpleNamespace(create=create))

    async def collect(*a):
        return photos

    class C:
        async def get_entity(self, c):
            return c

        async def get_messages(self, e, ids=None):
            return types.SimpleNamespace(message=text)
    errs = list(site_errors)

    def send(p):
        sent.append(p)
        return {"ok": False, "error": errs.pop(0)} if errs else {"ok": True, "verdict": "review"}
    sheet = types.SimpleNamespace(set_site_fail=lambda l, r: marks.append(r),
                                  set_site_result=lambda *a: marks.append(a[1]))
    from collections import Counter
    prepare.DRY, prepare._collect_photos = False, collect
    asyncio.run(prepare.process_row(C(), types.SimpleNamespace(send=send), sheet,
                                    {"link": "https://t.me/g/1", "nick": "ivan"}, Counter(), {}))
    return seen, sent, marks


_PIC = [{"data": "QUJD", "ext": "jpg", "phash": None}]
_OK = '{"kind":"offer","title":"Кресло","description":"x","price_thb":500,"category":"furniture"}'
seen, sent, marks = _run_post(['{"kind":"unclear"}', _OK], _PIC)
check("второй раз спросили вместе с фото", len(seen) == 2 and seen[1][0]["type"] == "image")
check("распознано по фото → на проверку человеку", sent[0]["title"] == "Кресло" and sent[0]["doubt"])
seen, sent, marks = _run_post(['{"kind":"unclear"}', "не буду готовить"], _PIC)
check("не разобрал и с фото → заготовка в ручную очередь",
      sent[0]["category_slug"] == "misc" and "не разобрал" in sent[0]["doubt"])
s2 = _run_post(["поговорим?"], [])
s3 = _run_post([_OK], _PIC, text="Продам пептиды Tirzepatide, 4500")
check("табак и препараты — только через человека", "решите сами" in s3[1][0]["doubt"])
check("болтовня без фото в ручную очередь не идёт", not s2[1] and s2[2])
check("пост передан ИИ как данные, в рамке", "<post>" in s2[0][0])
check("контакты из заготовки вычищены", "@ivan" not in sent[0]["description"] and "234" not in sent[0]["description"])
seen, sent, marks = _run_post(['{"kind":"no"}'], _PIC)
check("«куплю/ищу» по-прежнему отсеиваем без второго запроса", len(seen) == 1 and not sent)
seen, sent, marks = _run_post([RuntimeError("нет кредитов")], _PIC)
check("сбой ИИ — не в ручную очередь", not sent and marks)
seen, sent, marks = _run_post([_OK], _PIC, site_errors=["category"])
check("раздел не сошёлся → misc на проверку", sent[1]["category_slug"] == "misc" and sent[1]["doubt"])
seen, sent, marks = _run_post([_OK], _PIC)
check("обычный пост идёт как раньше, без сомнений", len(sent) == 1 and not sent[0]["doubt"])


# ─────────────── город группы (25.12.2026) ───────────────
print("\n6б. Город группы")
import channels  # noqa: E402

phuket = channels.pick("phuket")
check("без слова читаем только включённые", all(c.get("on", True) for c in channels.pick()))
check("Паттайя на месте: 14 групп", len(channels.pick("pattaya")) == 14)
check("«phuket» берёт и ещё не включённые", len(phuket) == 15)
check("город по имени группы, регистр не важен",
      channels.city_of("PhuketO") == "phuket" and channels.city_of("neizvestnaya") == "pattaya")
check("город из аргументов", channels.city_arg(["d31", "phuket", "25"]) == "phuket"
      and channels.city_arg(["300"]) is None)
check("отклонённых групп нет в чтении",
      not [c for c in channels.CHANNELS if channels.is_rejected(c["username"])])
_row = lambda c: {"link": f"https://t.me/{c}/5"}  # noqa: E731
_on = channels._BY_NAME["phuketo"].get("on", True)
channels._BY_NAME["phuketo"]["on"] = False
prepare.CITY = None
check("расписание не трогает выключенную группу",
      prepare._wanted(_row("pattaya01")) and not prepare._wanted(_row("phuketo")))
check("посты отклонённой группы не уходят как Паттайя", not prepare._wanted(_row("island_rental")))
prepare.CITY = "phuket"
check("и при запуске по Пхукету тоже", not prepare._wanted(_row("pkhuketb")))
check("запуск «phuket» не берёт Паттайю",
      prepare._wanted(_row("phuketo")) and not prepare._wanted(_row("pattaya01")))
prepare.CITY = None
channels._BY_NAME["phuketo"]["on"] = _on
check("город уходит на сайт", _run_post([_OK], _PIC)[1][0]["city_slug"] == "pattaya")
check("ИИ знает город поста", "Пхукет" in build._city_hint("phuket"))


# ─────────────── phash.py (отпечаток картинки) ───────────────
print("\n7. Отпечаток картинки (phash.py)")
import io  # noqa: E402

import phash  # noqa: E402

try:
    from PIL import Image, ImageDraw, ImageFilter  # noqa: PLC0415

    import random

    random.seed(7)
    pic = Image.new("RGB", (900, 600))
    draw = ImageDraw.Draw(pic)
    for i in range(600):
        draw.line([(0, i), (900, i)], fill=(30 + i // 4, 90 + i // 8, 200 - i // 5))
    for _ in range(40):
        x, y = random.randint(0, 860), random.randint(0, 560)
        draw.ellipse(
            [x, y, x + random.randint(20, 120), y + random.randint(20, 120)],
            fill=(random.randint(0, 255), random.randint(0, 255), random.randint(0, 255)),
        )
    pic = pic.filter(ImageFilter.GaussianBlur(1.2))

    def _jpeg(img, quality=90):
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=quality)
        return buf.getvalue()

    base = phash.fingerprint(_jpeg(pic))
    check("отпечаток — 64 нуля и единицы",
          bool(base) and len(base) == 64 and set(base) <= {"0", "1"})
    # Пережатие и уменьшение картинку не меняют — отпечаток обязан устоять,
    # иначе перепост в Telegram перестанет считаться дублем.
    check("переживает пережатие в JPEG",
          phash.distance(base, phash.fingerprint(_jpeg(pic, 40))) <= 4)
    check("переживает уменьшение вдвое",
          phash.distance(base, phash.fingerprint(_jpeg(pic.resize((450, 300))))) <= 4)
    other = phash.fingerprint(_jpeg(Image.new("RGB", (900, 600), (200, 30, 30))))
    check("другая картинка — далеко", phash.distance(base, other) > 20)
    check("мусор вместо картинки не роняет", phash.fingerprint(b"not an image at all") is None)
except ImportError:
    print("  … Pillow не установлен, проверка пропущена")

# ─────────────── итог ───────────────
if FAILED:
    print(f"\n⛔ ПРОВАЛЕНО ПРОВЕРОК: {len(FAILED)}\n")
    sys.exit(1)
print("\n🏁 ВСЁ ЗЕЛЁНОЕ\n")
