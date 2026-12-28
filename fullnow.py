"""
ВЫЛОЖИТЬ НА САЙТ ВСЁ ЗА МЕСЯЦ ПО ОДНОМУ ГОРОДУ, В ФОНЕ.

Чтение групп (runnow.py) и выкладка идут одновременно: выкладка разбирает то,
что уже прочитано, и возвращается за новым, пока чтение не закончится. Занята
плановой выкладкой — ждёт и пробует снова.

Запуск:  python3 fullnow.py phuket
Ход:     tail -n 40 prepare.log
"""
import fcntl
import os
import subprocess
import sys
import time

from channels import city_arg

HERE = os.path.dirname(os.path.abspath(__file__))
WAIT = 300


def reading() -> bool:
    """Идёт ли сейчас чтение групп (замок parser.py занят)."""
    with open(os.path.join(HERE, ".parser.lock"), "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return False
        except OSError:
            return True


def loop(city: str) -> None:
    while True:
        more = reading()   # спрашиваем ДО выкладки: дочитанное за это время — в след. круг
        code = subprocess.run([sys.executable, "-u", "prepare.py", city, "d31", "3000"],
                              cwd=HERE).returncode
        if not more and code == 0:
            print(f"🏁 месяц по городу {city} выложен полностью", flush=True)
            return
        time.sleep(WAIT)


if __name__ == "__main__":
    town = city_arg(sys.argv[1:])
    if not town:
        sys.exit("нужен город: python3 fullnow.py phuket")
    if "loop" in sys.argv:
        loop(town)
    else:
        with open(os.path.join(HERE, "prepare.log"), "a", encoding="utf-8") as log:
            p = subprocess.Popen([sys.executable, "-u", "fullnow.py", town, "loop"], cwd=HERE,
                                 stdout=log, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, start_new_session=True)
        print(f"выкладка запущена в фоне, номер процесса {p.pid}; ход: tail -n 40 prepare.log")
