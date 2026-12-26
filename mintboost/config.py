"""Configurações, caminhos e preferências persistentes do MintBoost."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

HOME = Path.home()
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config")) / "mintboost"
DATA_DIR = Path(os.environ.get("XDG_DATA_HOME", HOME / ".local" / "share")) / "mintboost"
CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME", HOME / ".cache")) / "mintboost"

CONFIG_FILE = CONFIG_DIR / "settings.json"
HISTORY_FILE = DATA_DIR / "history.json"

SYSTEM_HELPER_PATH = Path("/usr/lib/mintboost/mintboost-helper")
LOCAL_HELPER_PATH = Path(__file__).resolve().parent.parent / "scripts" / "mintboost-helper"

SYSTEM_ICON_PATH = Path("/usr/share/icons/hicolor/scalable/apps/mintboost.svg")
LOCAL_ICON_PATH = Path(__file__).resolve().parent.parent / "data" / "icons" / "mintboost.svg"


def get_helper_path() -> Path:
    if SYSTEM_HELPER_PATH.exists():
        return SYSTEM_HELPER_PATH
    return LOCAL_HELPER_PATH


def get_icon_path() -> Path | None:
    if SYSTEM_ICON_PATH.exists():
        return SYSTEM_ICON_PATH
    if LOCAL_ICON_PATH.exists():
        return LOCAL_ICON_PATH
    return None


def default_clean_selection() -> dict[str, bool]:
    return {
        "thumbnails": True,
        "trash": True,
        "browser_cache": True,
        "user_cache_temp": True,
        "flatpak_unused": True,
        "apt_cache": True,
        "apt_autoremove": True,
        "dpkg_rc": True,
        "journal_logs": True,
        "crash_reports": True,
        "old_tmp": True,
        "fstrim": True,
        "drop_caches": False,
    }


@dataclass
class Settings:
    journal_max_age: str = "7d"
    journal_max_size: str = "100M"
    target_swappiness: int = 10
    target_vfs_cache_pressure: int = 50
    auto_clean_enabled: bool = False
    auto_clean_frequency: str = "weekly"  # daily | weekly | biweekly
    auto_clean_notify: bool = True
    clean_selection: dict[str, bool] = field(default_factory=default_clean_selection)
    last_scan_timestamp: str = ""
    last_clean_timestamp: str = ""

    @classmethod
    def load(cls) -> "Settings":
        if not CONFIG_FILE.exists():
            return cls()
        try:
            raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            defaults = default_clean_selection()
            saved_sel = raw.get("clean_selection", {})
            if isinstance(saved_sel, dict):
                defaults.update({k: bool(v) for k, v in saved_sel.items() if k in defaults})
            return cls(
                journal_max_age=str(raw.get("journal_max_age", "7d")),
                journal_max_size=str(raw.get("journal_max_size", "100M")),
                target_swappiness=max(1, min(100, int(raw.get("target_swappiness", 10)))),
                target_vfs_cache_pressure=max(10, min(200, int(raw.get("target_vfs_cache_pressure", 50)))),
                auto_clean_enabled=bool(raw.get("auto_clean_enabled", False)),
                auto_clean_frequency=str(raw.get("auto_clean_frequency", "weekly")),
                auto_clean_notify=bool(raw.get("auto_clean_notify", True)),
                clean_selection=defaults,
                last_scan_timestamp=str(raw.get("last_scan_timestamp", "")),
                last_clean_timestamp=str(raw.get("last_clean_timestamp", "")),
            )
        except (OSError, ValueError, TypeError):
            return cls()

    def save(self) -> None:
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            CONFIG_FILE.write_text(
                json.dumps(asdict(self), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            pass


def format_bytes(size: int | float) -> str:
    """Formata bytes em unidade legível (B, KB, MB, GB, TB)."""
    val = float(max(0, size))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(val)} B"
            return f"{val:.1f} {unit}".replace(".", ",")
        val /= 1024.0
    return f"{val:.1f} TB".replace(".", ",")
