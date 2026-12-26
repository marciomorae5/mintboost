"""Registro persistente de execuções de limpeza e otimização."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime

from .config import DATA_DIR, HISTORY_FILE

MAX_HISTORY_ENTRIES = 100


@dataclass
class HistoryEntry:
    timestamp: str
    mode: str  # "completa", "limpeza", "automatica", "desempenho", "simulacao"
    bytes_freed: int
    tasks_ok: int
    tasks_failed: int
    duration_seconds: float
    summary: str
    actions: list[str] = field(default_factory=list)


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def load_history() -> list[HistoryEntry]:
    if not HISTORY_FILE.exists():
        return []
    try:
        raw = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return []
        entries: list[HistoryEntry] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            entries.append(
                HistoryEntry(
                    timestamp=str(item.get("timestamp", "")),
                    mode=str(item.get("mode", "limpeza")),
                    bytes_freed=int(item.get("bytes_freed", 0)),
                    tasks_ok=int(item.get("tasks_ok", 0)),
                    tasks_failed=int(item.get("tasks_failed", 0)),
                    duration_seconds=float(item.get("duration_seconds", 0.0)),
                    summary=str(item.get("summary", "")),
                    actions=[str(a) for a in item.get("actions", [])],
                )
            )
        return entries
    except (OSError, ValueError, TypeError):
        return []


def append_history(
    mode: str,
    bytes_freed: int,
    tasks_ok: int,
    tasks_failed: int,
    duration_seconds: float,
    summary: str,
    actions: list[str] | None = None,
) -> HistoryEntry:
    entry = HistoryEntry(
        timestamp=_now_iso(),
        mode=mode,
        bytes_freed=max(0, int(bytes_freed)),
        tasks_ok=max(0, int(tasks_ok)),
        tasks_failed=max(0, int(tasks_failed)),
        duration_seconds=round(max(0.0, float(duration_seconds)), 2),
        summary=summary,
        actions=list(actions or []),
    )
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        entries = load_history()
        entries.insert(0, entry)
        entries = entries[:MAX_HISTORY_ENTRIES]
        HISTORY_FILE.write_text(
            json.dumps([asdict(e) for e in entries], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        pass
    return entry


def clear_history() -> None:
    if HISTORY_FILE.exists():
        HISTORY_FILE.unlink()


def total_bytes_freed() -> int:
    return sum(
        e.bytes_freed
        for e in load_history()
        if e.mode != "simulacao"
    )
