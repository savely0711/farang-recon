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
    # --- ПХУКЕТ (состав утвердил Савелий 28.12.2026) ---
    # В расписании с 28.12.2026. Поле "on": False убирает группу из расписания:
    # тогда её берёт только ручной запуск со словом «phuket».
    {
        "username": "phuketo", "title": "Пхукет Объявления", "tab": "phuketo",
        "city": "phuket", "first_days": 30,
    },
    {
        "username": "phuket2nd", "title": "Пхукет Барахолка", "tab": "phuket2nd",
        "city": "phuket", "first_days": 30,
    },
    {
        "username": "fixusphuket", "title": "Пхукет Барахолка Авито", "tab": "fixusphuket",
        "city": "phuket", "first_days": 30,
    },
    {
        "username": "pkhuket_obyavlenia1", "title": "Пхукет: pkhuket_obyavlenia1", "tab": "pkhuket_obyavlenia1",
        "city": "phuket", "first_days": 30,
    },
    {
        "username": "pxuketbr", "title": "Пхукет Барахолка №1 (pxuketbr)", "tab": "pxuketbr",
        "city": "phuket", "first_days": 30,
    },
    {
        "username": "pxuketa", "title": "Пхукет Барахолка #1 (pxuketa)", "tab": "pxuketa",
        "city": "phuket", "first_days": 30,
    },
    {
        "username": "pkhuket_barakholka", "title": "Пхукет Барахолка / Доска Объявлений", "tab": "pkhuket_barakholka",
        "city": "phuket", "first_days": 30,
    },
    {
        "username": "pkhuket_barakholka1", "title": "Пхукет: pkhuket_barakholka1", "tab": "pkhuket_barakholka1",
        "city": "phuket", "first_days": 30,
    },
    {
        "username": "barakholka_pkhuket", "title": "Пхукет: barakholka_pkhuket", "tab": "barakholka_pkhuket",
        "city": "phuket", "first_days": 30,
    },
    {
        "username": "pkhuket", "title": "Пхукет Чат Объявления Услуги", "tab": "pkhuket",
        "city": "phuket", "first_days": 30,
    },
    {
        "username": "pkhuketc", "title": "Пхукет: pkhuketc", "tab": "pkhuketc",
        "city": "phuket", "first_days": 30,
    },
    {
        "username": "chat_pkhuket", "title": "Пхукет чат Объявления Барахолка Недвижимость", "tab": "chat_pkhuket",
        "city": "phuket", "first_days": 30,
    },
    {
        "username": "pkhuket_chatt", "title": "Пхукет Чат Общения Объявления", "tab": "pkhuket_chatt",
        "city": "phuket", "first_days": 30,
    },
    {
        "username": "svoi_phuket_ads", "title": "Свои на Пхукете Объявления", "tab": "svoi_phuket_ads",
        "city": "phuket", "first_days": 30,
    },
    {
        "username": "barakholka_pkhuketa", "title": "Пхукет Барахолка Объявления (barakholka_pkhuketa)",
        "tab": "barakholka_pkhuketa", "city": "phuket", "first_days": 30,   # 29.12.2026
    },
]

DEFAULT_CITY = "pattaya"
CITIES = {"pattaya": "Паттайя", "phuket": "Пхукет"}   # slug — как на сайте (lib/cities.ts)
_BY_NAME = {c["username"].lower(): c for c in CHANNELS}

# Не подходят для мониторинга (Савелий, 28.12.2026). НЕ СТИРАТЬ: посты части этих
# групп уже лежат в таблице, и без запрета ушли бы на сайт как Паттайя.
REJECTED = {"pkhuketb", "phuketsell", "phuketmotorent", "island_rental",
            "phuket_sales", "rentbuyphuket", "adsphuket"}


def is_rejected(username: str) -> bool:
    return (username or "").lower() in REJECTED


def city_of(username: str) -> str:
    """Город группы; незнакомая группа (например, из недвижимости) — Паттайя."""
    return _BY_NAME.get((username or "").lower(), {}).get("city", DEFAULT_CITY)


def is_on(username: str) -> bool:
    """В расписании ли группа. Незнакомые (недвижимость) — да."""
    if is_rejected(username):
        return False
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
