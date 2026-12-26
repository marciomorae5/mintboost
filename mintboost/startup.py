"""Diagnóstico de inicialização (systemd-analyze) e apps no autostart do usuário."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .config import HOME

USER_AUTOSTART_DIR = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config")) / "autostart"
SYSTEM_AUTOSTART_DIR = Path("/etc/xdg/autostart")


@dataclass
class BootService:
    name: str
    time_text: str
    seconds: float


@dataclass
class BootAnalysis:
    summary: str = ""
    total_seconds: float | None = None
    services: list[BootService] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.services is None:
            self.services = []


@dataclass
class AutostartEntry:
    desktop_id: str
    name: str
    comment: str
    exec_cmd: str
    enabled: bool
    user_file: Path
    source_file: Path
    is_system: bool = False


def _parse_time_to_seconds(token: str) -> float:
    total = 0.0
    for val, unit in re.findall(r"([\d.]+)(min|ms|s)", token):
        num = float(val)
        if unit == "min":
            total += num * 60.0
        elif unit == "ms":
            total += num / 1000.0
        else:
            total += num
    return round(total, 3)


def analyze_boot(limit: int = 15) -> BootAnalysis:
    """Executa systemd-analyze e systemd-analyze blame (somente leitura)."""
    result = BootAnalysis()
    if not shutil.which("systemd-analyze"):
        result.summary = "systemd-analyze não disponível neste ambiente."
        return result

    try:
        env = os.environ.copy()
        env["LC_ALL"] = "C"
        res = subprocess.run(
            ["systemd-analyze"],
            capture_output=True,
            text=True,
            timeout=5,
            env=env,
            check=False,
        )
        first_line = (res.stdout.strip().splitlines() or [""])[0]
        result.summary = first_line or res.stderr.strip() or "Tempo de boot indisponível."
        m = re.search(r"=\s*([\d.]+(?:min|ms|s)(?:\s+[\d.]+(?:min|ms|s))?)", first_line)
        if m:
            result.total_seconds = _parse_time_to_seconds(m.group(1))
    except (OSError, subprocess.SubprocessError) as exc:
        result.summary = f"Erro ao consultar tempo de boot: {exc}"

    try:
        env = os.environ.copy()
        env["LC_ALL"] = "C"
        blame = subprocess.run(
            ["systemd-analyze", "blame"],
            capture_output=True,
            text=True,
            timeout=8,
            env=env,
            check=False,
        )
        for line in blame.stdout.splitlines():
            parts = line.strip().split(None, 1)
            if len(parts) != 2:
                continue
            time_text, svc = parts[0], parts[1].strip()
            if not svc:
                continue
            secs = _parse_time_to_seconds(time_text)
            result.services.append(BootService(name=svc, time_text=time_text, seconds=secs))
            if len(result.services) >= limit:
                break
    except (OSError, subprocess.SubprocessError):
        pass
    return result


def _parse_desktop_file(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    in_entry = False
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("["):
                in_entry = stripped == "[Desktop Entry]"
                continue
            if in_entry and "=" in stripped:
                k, v = stripped.split("=", 1)
                data[k.strip()] = v.strip()
    except OSError:
        return {}
    return data


def list_autostart_entries() -> list[AutostartEntry]:
    """Lista aplicativos na inicialização (prioriza override do usuário em ~/.config/autostart)."""
    entries_by_id: dict[str, AutostartEntry] = {}

    def scan_dir(directory: Path, is_system: bool) -> None:
        if not directory.exists():
            return
        for path in sorted(directory.glob("*.desktop")):
            data = _parse_desktop_file(path)
            if not data:
                continue
            if data.get("NoDisplay", "").lower() == "true" and not is_system:
                continue
            if is_system and path.name in entries_by_id:
                continue
            # Pula entradas puramente ocultas se for sistema sem override
            if data.get("Hidden", "").lower() == "true" and is_system:
                continue
            name = data.get("Name[pt_BR]") or data.get("Name") or path.stem
            comment = data.get("Comment[pt_BR]") or data.get("Comment") or ""
            exec_cmd = data.get("Exec", "")
            enabled = (
                data.get("Hidden", "false").lower() != "true"
                and data.get("X-GNOME-Autostart-enabled", "true").lower() != "false"
            )
            entries_by_id[path.name] = AutostartEntry(
                desktop_id=path.name,
                name=name,
                comment=comment,
                exec_cmd=exec_cmd,
                enabled=enabled,
                user_file=USER_AUTOSTART_DIR / path.name,
                source_file=path,
                is_system=is_system,
            )

    scan_dir(USER_AUTOSTART_DIR, is_system=False)
    scan_dir(SYSTEM_AUTOSTART_DIR, is_system=True)
    return sorted(entries_by_id.values(), key=lambda e: e.name.lower())


def set_autostart_enabled(entry: AutostartEntry, enabled: bool) -> tuple[bool, str]:
    """Ativa ou desativa um app de inicialização sem apagar o arquivo original."""
    USER_AUTOSTART_DIR.mkdir(parents=True, exist_ok=True)
    target = entry.user_file

    try:
        if target.exists():
            content = target.read_text(encoding="utf-8", errors="replace").splitlines()
        elif entry.source_file.exists():
            content = entry.source_file.read_text(encoding="utf-8", errors="replace").splitlines()
        else:
            return False, "Arquivo .desktop de origem não encontrado."

        new_lines: list[str] = []
        in_desktop = False
        saw_hidden = False
        saw_gnome = False
        val_hidden = "false" if enabled else "true"
        val_gnome = "true" if enabled else "false"

        for line in content:
            stripped = line.strip()
            if stripped.startswith("["):
                if in_desktop:
                    if not saw_hidden:
                        new_lines.append(f"Hidden={val_hidden}")
                        saw_hidden = True
                    if not saw_gnome:
                        new_lines.append(f"X-GNOME-Autostart-enabled={val_gnome}")
                        saw_gnome = True
                in_desktop = stripped == "[Desktop Entry]"
                new_lines.append(line)
                continue
            if in_desktop and stripped.startswith("Hidden="):
                new_lines.append(f"Hidden={val_hidden}")
                saw_hidden = True
                continue
            if in_desktop and stripped.startswith("X-GNOME-Autostart-enabled="):
                new_lines.append(f"X-GNOME-Autostart-enabled={val_gnome}")
                saw_gnome = True
                continue
            new_lines.append(line)

        if in_desktop:
            if not saw_hidden:
                new_lines.append(f"Hidden={val_hidden}")
            if not saw_gnome:
                new_lines.append(f"X-GNOME-Autostart-enabled={val_gnome}")

        target.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        entry.enabled = enabled
        state = "ativado" if enabled else "desativado"
        return True, f"{entry.name} {state} na inicialização."
    except OSError as exc:
        return False, f"Erro ao atualizar inicialização: {exc}"
