"""
ИТОГ ВЫКЛАДКИ по prepare.log: по каждой группе — в ленте, в ручной, отсеяно.
Только читает лог.  Запуск:  python3 itog.py phuket        (весь лог)
"""
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict

from channels import city_arg, city_of

HERE = os.path.dirname(os.path.abspath(__file__))
KINDS = [("✅ опубликовано", "лента"), ("🕓", "ручная"), ("↩", "повтор"), ("🚫", "отклон"),
         ("👤", "зарег"), ("⛔", "отсев")]


def main() -> None:
    city = city_arg(sys.argv[1:])
    per, why, last = defaultdict(Counter), Counter(), {}
    cur, tail = None, []
    with open(os.path.join(HERE, "prepare.log"), encoding="utf-8", errors="replace") as f:
        for line in f:
            m = re.search(r"📄 @\S+ · https://t\.me/(\w+)/(\d+)", line)
            if m:
                cur = (m.group(1), m.group(2))
                continue
            if "в очереди" in line or "🏁" in line or "⏳" in line:
                tail.append(line.strip())
            if not cur:
                continue
            for mark, kind in KINDS:
                if line.strip().startswith(mark):
                    last[cur] = (kind, line.strip()[:70])   # пост мог разбираться дважды
                    cur = None
                    break
    for (ch, _), (kind, text) in last.items():
        if city and city_of(ch) != city:
            continue
        per[ch][kind] += 1
        per["ВСЕГО"][kind] += 1
        if kind in ("отсев", "ручная"):
            why[text] += 1
    cols = [k for _, k in KINDS]
    print(f"{'группа':21}" + "".join(f"{c:>8}" for c in cols))
    for ch, c in sorted(per.items(), key=lambda x: sum(x[1].values())):
        print(f"{ch[:20]:21}" + "".join(f"{c[k]:>8}" for k in cols))
    for t, n in why.most_common(6):
        print(f"  {n:4} {t}")
    print("\n".join(t[:150] for t in tail[-4:]))
    for name in ("fullnow.py", "parser.py", "prepare.py"):
        r = subprocess.run(["pgrep", "-f", name], capture_output=True, text=True)
        print(name, "работает" if r.stdout.strip() else "не запущен", end="; ")
    print()


main()
