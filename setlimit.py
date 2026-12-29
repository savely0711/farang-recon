"""
ПОТОЛОК ПЛАНОВОЙ ВЫКЛАДКИ (PREPARE_LIMIT в .env) — сколько постов за запуск.
Меняет только эту строку, остальные не показывает и не трогает.
Запуск:  python3 setlimit.py 150      без числа — показать, что стоит сейчас
"""
import os
import re
import sys

ENV = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
ROW = re.compile(r"^\s*(?:export\s+)?PREPARE_LIMIT\s*=\s*(.*)$")


def current(lines: list) -> list:
    return [m.group(1).strip() for m in map(ROW.match, lines) if m]


def main() -> None:
    with open(ENV, encoding="utf-8") as f:
        lines = f.read().splitlines()
    print("было:", current(lines) or "не задан (в коде 150)")
    if len(sys.argv) < 2:
        return
    n = int(sys.argv[1])
    if not 1 <= n <= 1000:
        sys.exit("число от 1 до 1000")
    out = [l for l in lines if not ROW.match(l)] + [f"PREPARE_LIMIT={n}"]
    tmp = ENV + ".tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w",
              encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    os.replace(tmp, ENV)
    print("стало:", current(out), "строк в файле:", len(lines), "->", len(out))


main()
