"""
Карта каналов для чтения. Источник правды по составу — Google-таблица
«Фаранг — Разведка рынка». Здесь — рабочий список для парсера.

Начинаем с топ-3 лидеров (проверенные юзернеймы). Остальные добавим
после первого прогона (часть юзернеймов уточняется уже с аккаунта).

Каждый канал:
  username  — без @ (для построения ссылок t.me/<username>/<id>)
  title     — короткое имя для вкладки в таблице
  tab       — имя вкладки Google-таблицы (создаётся автоматически)
"""

CHANNELS = [
    {
        "username": "pattaya01",
        "title": "Паттайя Барахолка №1",
        "tab": "pattaya01",
    },
    {
        "username": "baraholka_pattaya",
        "title": "Барахолка Паттайя (SEA)",
        "tab": "baraholka_pattaya",
    },
    {
        "username": "baraholka_pattaya_ru",
        "title": "Объявления Паттайя (SEA)",
        "tab": "baraholka_pattaya_ru",
    },
    # --- добавлены 03.08.2026 (проверены: открытые, живые) ---
    # @pattaya2nd не берём: Савелий не смог вступить в группу.
    {
        "username": "Pattaia_barakholka",
        "title": "Паттайа Чат Объявления Барахолка №1",   # ~6,3 тыс. участников
        "tab": "Pattaia_barakholka",
    },
    {
        "username": "barakholka_pattaia",
        "title": "Паттайя Барахолка / Объявления",   # ~11,2 тыс.
        "tab": "barakholka_pattaia",
    },
    {
        "username": "pattaya_baraholka77",
        "title": "Паттайя Объявления | Барахолка",   # ~4,8 тыс.
        "tab": "pattaya_baraholka77",
    },
    {
        "username": "pattaya_happy_ads",
        "title": "Паттайя - Объявления/Барахолка",   # ~10 тыс.
        "tab": "pattaya_happy_ads",
    },
    # --- добавлены 14.08.2026 (Савелий вступил руками; проверены: открытые, живые) ---
    {
        "username": "pattaia_chatt",
        "title": "Паттайя Барахолка Аренда",   # ~23,7 тыс. — сеть SEA, много перепостов
        "tab": "pattaia_chatt",
    },
    {
        "username": "pattaiaFeeds",
        "title": "Паттайя Чат Объявления / Аренда",   # ~14,4 тыс.
        "tab": "pattaiaFeeds",
    },
    {
        "username": "baraholkaPattayaGo",
        "title": "Барахолка Паттайя Вещи",   # ~8,1 тыс.
        "tab": "baraholkaPattayaGo",
    },
    {
        "username": "Thailand_friend",
        "title": "Работа, услуги, продажа. Паттайя",   # ~5,2 тыс. — много работы/услуг
        "tab": "Thailand_friend",
    },
    # --- добавлены 14.08.2026, вторая пачка ---
    {
        "username": "pattayabaraholka",
        "title": "Паттайя Авито Барахолка",   # ~0,6 тыс.
        "tab": "pattayabaraholka",
    },
    {
        "username": "pattayaBaraholkaa",
        "title": "Паттайя Барахолка Объявления",   # ~5,9 тыс.
        "tab": "pattayaBaraholkaa",
    },
    {
        "username": "it_market_pattaya",
        "title": "Барахолка и аренда IT тусовки",   # ~0,4 тыс., ядро аудитории
        "tab": "it_market_pattaya",
    },
    # --- ПХУКЕТ (25.12.2026, решение Савелия: владельцы групп разрешили перенос) ---
    # on=False — группа пока не в расписании: её берёт только ручной запуск со
    # словом «phuket» (check.py / runnow.py / preparenow.py). realty=False —
    # объявления о жилье из этой группы не берём (жильё — только из island_rental).
    {
        "username": "phuketo", "title": "Пхукет Объявления", "tab": "phuketo",
        "city": "phuket", "first_days": 30, "realty": False, "on": False,
    },
    {
        "username": "phuket2nd", "title": "Пхукет Барахолка", "tab": "phuket2nd",
        "city": "phuket", "first_days": 30, "realty": False, "on": False,
    },
    {
        "username": "pkhuketb", "title": "Пхукет Объявления / Барахолка", "tab": "pkhuketb",
        "city": "phuket", "first_days": 30, "realty": False, "on": False,
    },
    {
        "username": "phuketsell", "title": "Пхукет барахолка N1", "tab": "phuketsell",
        "city": "phuket", "first_days": 30, "realty": False, "on": False,
    },
    {
        "username": "phuketmotorent", "title": "Пхукет Авто Мото Скутер", "tab": "phuketmotorent",
        "city": "phuket", "first_days": 30, "realty": False, "on": False,
    },
    {
        "username": "island_rental", "title": "Недвижимость Пхукет", "tab": "island_rental",
        "city": "phuket", "first_days": 30, "realty": True, "on": False,
    },
    {
        "username": "fixusphuket", "title": "Пхукет Барахолка Авито", "tab": "fixusphuket",
        "city": "phuket", "first_days": 30, "realty": False, "on": False,
    },
    {
        "username": "phuket_sales", "title": "Пхукет Барахолка Объявления", "tab": "phuket_sales",
        "city": "phuket", "first_days": 30, "realty": False, "on": False,
    },
]

DEFAULT_CITY = "pattaya"
CITIES = {"pattaya": "Паттайя", "phuket": "Пхукет"}   # slug — как на сайте (lib/cities.ts)
_BY_NAME = {c["username"].lower(): c for c in CHANNELS}


def city_of(username: str) -> str:
    """Город группы; незнакомая группа (например, из недвижимости) — Паттайя."""
    return _BY_NAME.get((username or "").lower(), {}).get("city", DEFAULT_CITY)


def is_on(username: str) -> bool:
    """В расписании ли группа. Незнакомые (недвижимость) — да."""
    return _BY_NAME.get((username or "").lower(), {}).get("on", True)


def city_arg(args) -> str | None:
    """Город из аргументов командной строки: «python3 check.py phuket»."""
    return next((a.strip().lower() for a in args if a.strip().lower() in CITIES), None)


def pick(city: str | None = None) -> list:
    """Какие группы читать: без города — все включённые, с городом — все группы
    этого города, включая ещё не поставленные в расписание."""
    if city:
        return [c for c in CHANNELS if c.get("city", DEFAULT_CITY) == city]
    return [c for c in CHANNELS if c.get("on", True)]
