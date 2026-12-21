"""Убирает из .env СТАРЫЕ настройки темпа летней рассылки (25 мин, 5→18/день,
10–20 ч и т.п.), чтобы заработали значения авто-диалога из outreach.py
(3–5 мин, 15 → +10/день → 140, 9–21 ч). Копия .env — env.before.pace.
Без «_» и заглавных в имени — набирается в VNC-консоли Aeza.

Запуск: python3 paceset.py
"""
import os
import re
import shutil

BASE = os.path.dirname(os.path.abspath(__file__))
ENV = os.path.join(BASE, ".env")
OLD = ("DAILY_START", "DAILY_MAX", "WARMUP_STEP", "MIN_GAP_MIN", "GAP_JITTER_MIN",
       "HOURS", "DELAY_MIN", "DELAY_MAX", "MIN_AGE_HOURS")
pat = re.compile(r"^\s*OUTREACH_(%s)\s*=" % "|".join(OLD))

shutil.copy(ENV, os.path.join(BASE, "env.before.pace"))
lines = open(ENV, encoding="utf-8").read().splitlines()
keep = [ln for ln in lines if not pat.match(ln)]
removed = len(lines) - len(keep)
with open(ENV, "w", encoding="utf-8") as f:
    f.write("\n".join(keep) + "\n")
print(f"убрано старых строк темпа: {removed} (копия: env.before.pace)")
for ln in keep:
    if ln.startswith("OUTREACH_") and "SESSION" not in ln:
        print("  " + ln)
