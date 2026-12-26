"""Agendamento automático de manutenção do usuário via systemd --user timer."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from .config import HOME

USER_SYSTEMD_DIR = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config")) / "systemd" / "user"
SERVICE_NAME = "mintboost-autoclean.service"
TIMER_NAME = "mintboost-autoclean.timer"

SERVICE_FILE = USER_SYSTEMD_DIR / SERVICE_NAME
TIMER_FILE = USER_SYSTEMD_DIR / TIMER_NAME

FREQUENCY_CALENDAR = {
    "daily": "daily",
    "weekly": "weekly",
    "biweekly": "Sun *-*-1,15 10:00:00",
}

FREQUENCY_LABELS = {
    "daily": "Diariamente",
    "weekly": "Semanalmente",
    "biweekly": "Quinzenalmente",
}


def _resolve_exec_command() -> str:
    installed = shutil.which("mintboost")
    if installed:
        return f"{installed} --auto-clean"
    project_root = Path(__file__).resolve().parent.parent
    return f"{sys.executable} -m mintboost --auto-clean"


def _write_units(frequency: str) -> None:
    USER_SYSTEMD_DIR.mkdir(parents=True, exist_ok=True)
    calendar = FREQUENCY_CALENDAR.get(frequency, "weekly")
    project_root = Path(__file__).resolve().parent.parent
    exec_cmd = _resolve_exec_command()

    service_content = f"""[Unit]
Description=MintBoost - Limpeza automática de usuário

[Service]
Type=oneshot
WorkingDirectory={project_root}
ExecStart={exec_cmd}
Nice=19
IOSchedulingClass=idle
"""
    timer_content = f"""[Unit]
Description=MintBoost - Agendamento automático ({FREQUENCY_LABELS.get(frequency, 'Semanalmente')})

[Timer]
OnCalendar={calendar}
Persistent=true
RandomizedDelaySec=15m

[Install]
WantedBy=timers.target
"""
    SERVICE_FILE.write_text(service_content, encoding="utf-8")
    TIMER_FILE.write_text(timer_content, encoding="utf-8")


def _systemctl_user(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["systemctl", "--user", *args],
        capture_output=True,
        text=True,
        timeout=8,
        check=False,
    )


def get_timer_status() -> tuple[bool, str]:
    if not TIMER_FILE.exists():
        return False, "Desativado"
    if not shutil.which("systemctl"):
        return False, "systemctl indisponível"
    try:
        res = _systemctl_user("is-enabled", TIMER_NAME)
        enabled = res.returncode == 0 and "enabled" in res.stdout.strip()
        if not enabled:
            return False, "Desativado"
        next_res = _systemctl_user("list-timers", TIMER_NAME, "--no-pager", "--no-legend")
        line = next_res.stdout.strip()
        if line:
            parts = line.split()
            next_info = " ".join(parts[:3]) if len(parts) >= 3 else line
            return True, f"Ativo (próxima: {next_info})"
        return True, "Ativo"
    except (OSError, subprocess.SubprocessError):
        return False, "Indisponível no ambiente atual"


def enable_auto_clean(frequency: str) -> tuple[bool, str]:
    try:
        _write_units(frequency)
    except OSError as exc:
        return False, f"Erro ao criar arquivos de timer: {exc}"

    if not shutil.which("systemctl"):
        return False, "systemctl não encontrado."
    try:
        _systemctl_user("daemon-reload")
        res = _systemctl_user("enable", "--now", TIMER_NAME)
        if res.returncode == 0:
            return True, f"Limpeza automática ativada ({FREQUENCY_LABELS.get(frequency, frequency)})."
        return False, (
            "Arquivos criados em ~/.config/systemd/user, mas não foi possível ativar o timer "
            f"nesta sessão: {res.stderr.strip()}"
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"Erro ao ativar timer: {exc}"


def disable_auto_clean() -> tuple[bool, str]:
    if shutil.which("systemctl"):
        try:
            _systemctl_user("disable", "--now", TIMER_NAME)
            _systemctl_user("daemon-reload")
        except (OSError, subprocess.SubprocessError):
            pass
    for path in (TIMER_FILE, SERVICE_FILE):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
    return True, "Limpeza automática desativada."
