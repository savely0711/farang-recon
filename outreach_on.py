"""Включает авто-отправку и авто-диалог: ставит OUTREACH_ENABLED=1 в .env и
ставит outreach.py в cron каждые 3 минуты (убирает строку outreach_off.py).

Запуск: python3 outreach_on.py   (выключить: python3 outreach_off.py)
"""
import os
import re
import subprocess

BASE = os.path.dirname(os.path.abspath(__file__))
CRON_LINE = f"*/3 * * * * cd {BASE} && /usr/bin/python3 outreach.py >> outreach.log 2>&1"

ENV_PATH = os.path.join(BASE, ".env")
text = open(ENV_PATH, encoding="utf-8").read()
if re.search(r"^OUTREACH_ENABLED=.*$", text, re.MULTILINE):
    text = re.sub(r"^OUTREACH_ENABLED=.*$", "OUTREACH_ENABLED=1", text, flags=re.MULTILINE)
else:
    text = text.rstrip() + "\nOUTREACH_ENABLED=1\n"
open(ENV_PATH, "w", encoding="utf-8").write(text)
print("✅ Авто-отправка ВКЛЮЧЕНА (OUTREACH_ENABLED=1).")

cur = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
existing = cur.stdout if cur.returncode == 0 else ""
lines = [l for l in existing.splitlines() if l.strip()]
# старую строку (раз в 25 мин) заменяем: с 21.12.2026 бот ведёт диалоги и
# проверяет ответы каждые 3 минуты (темп писем держит сам бот)
lines = [l for l in lines if " outreach.py" not in l]
lines.append(CRON_LINE)
subprocess.run(["crontab", "-"], input="\n".join(lines) + "\n", text=True)
print("🕒 outreach.py в расписании: каждые 3 минуты (ответы + первые письма).")
