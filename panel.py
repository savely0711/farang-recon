"""
СВЯЗЬ БОТА С ПАНЕЛЬЮ «ИИ-МЕНЕДЖЕР» на сайте (/admin/outreach), 22.12.2026.

Один запрос /api/recon action=outreach_sync делает всё сразу:
  туда    — изменившиеся диалоги, новые сообщения, итоги команд, сводка бота;
  обратно — выключатели и тексты, команды Савелия, примеры для распознавания.

Что ещё не доехало до сайта, помечено прямо в dialogs.json (dirty / synced) и
уедет в следующий раз, поэтому сбой сети ничего не теряет. Команды сайт отдаёт
повторно, пока не получит итог; бот помнит уже начатые (cmd_seen) и второй раз
НЕ выполняет — двойных сообщений продавцу не будет.

Сайт ни разу не ответил → выключатели считаем выключенными: бот сам не пишет.
"""
from __future__ import annotations

OFF = {"cold_on": False, "auto_on": False, "paused_accounts": [], "texts": {}}
FIELDS = ("account", "link", "listing_id", "stage", "held_stage", "status", "needs_human",
          "reason", "reminded", "got_reply", "step", "test", "last_intent",
          "started_at", "last_out_at", "last_in_at")
CHUNK = 40


class Panel:
    def __init__(self, site, state: dict):
        self.site, self.state = site, state
        self.commands: list[dict] = []
        self.online = False
        state.setdefault("cmd_seen", [])
        state.setdefault("cmd_results", [])

    # то, с чем бот работает (последнее, что сказал сайт)
    @property
    def cfg(self) -> dict:
        return {**OFF, **(self.state.get("panel") or {})}

    @property
    def examples(self) -> list:
        return self.state.get("examples") or []

    def _outgoing(self, dialogs: dict) -> list:
        """Список (автор, диалог, несинхронизированные сообщения)."""
        out = []
        for author, d in dialogs.items():
            msgs = [h for h in d.get("history", []) if not h.get("synced")]
            if d.get("dirty", True) or msgs:
                out.append((author, d, msgs))
        return out

    def sync(self, dialogs: dict, info: dict | None = None) -> bool:
        """Отправить накопленное и забрать свежее. False — сайт не ответил."""
        todo = self._outgoing(dialogs)
        parts = [todo[i:i + CHUNK] for i in range(0, len(todo), CHUNK)] or [[]]
        data = None
        for part in parts:
            results = list(self.state["cmd_results"])
            data = self.site.ask({
                "action": "outreach_sync",
                "dialogs": [{"author": a, **{k: d.get(k) for k in FIELDS}} for a, d, _ in part],
                "messages": [{"author": a, **{k: h.get(k) for k in
                              ("uid", "who", "text", "at", "stage", "intent", "conf", "source")}}
                             for a, _, ms in part for h in ms],
                "results": results,
                "info": info,
            })
            if not data:
                self.online = False
                return False
            for _, d, ms in part:
                d["dirty"] = False
                for h in ms:
                    h["synced"] = True
            sent = {r["id"] for r in results}
            self.state["cmd_results"] = [r for r in self.state["cmd_results"]
                                         if r["id"] not in sent]
        self.online = True
        if data.get("settings"):
            self.state["panel"] = data["settings"]
        if data.get("examples") is not None:
            self.state["examples"] = data["examples"]
        self._take(data.get("commands") or [])
        return True

    def _take(self, commands: list) -> None:
        have = {r["id"] for r in self.state["cmd_results"]}
        self.commands = []
        for c in commands:
            if c["id"] in have:
                continue
            if c["id"] in self.state["cmd_seen"]:
                # начали и не закончили (сервер перезапустился на полуслове)
                self.result(c, False, "прервалось на отправке — проверьте чат в Telegram")
            else:
                self.commands.append(c)

    def begin(self, cmd: dict) -> None:
        self.state["cmd_seen"] = (self.state["cmd_seen"] + [cmd["id"]])[-500:]
        self.commands = [c for c in self.commands if c["id"] != cmd["id"]]

    def result(self, cmd: dict, ok: bool, error: str = "") -> None:
        self.state["cmd_results"].append({"id": cmd["id"], "ok": ok, "error": error[:300]})
