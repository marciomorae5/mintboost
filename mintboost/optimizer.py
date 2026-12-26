"""Ajustes de desempenho para notebook (energia, sysctl, SSD TRIM, atualizações)."""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Callable

from .cleaner import execute_helper_command

LogCallback = Callable[[str], None]

PROFILE_LABELS = {
    "power-saver": "Economia de energia",
    "balanced": "Equilibrado",
    "performance": "Desempenho máximo",
}


def set_power_profile(profile: str) -> tuple[bool, str]:
    """Define o perfil de energia via powerprofilesctl (sem exigir senha)."""
    if profile not in PROFILE_LABELS:
        return False, "Perfil de energia inválido."
    if not shutil.which("powerprofilesctl"):
        return False, "powerprofilesctl não está instalado neste sistema."
    try:
        res = subprocess.run(
            ["powerprofilesctl", "set", profile],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if res.returncode == 0:
            return True, f"Perfil alterado para: {PROFILE_LABELS[profile]}."
        return False, res.stderr.strip() or res.stdout.strip() or "Falha ao alterar perfil."
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"Erro ao executar powerprofilesctl: {exc}"


def apply_sysctl_tuning(
    swappiness: int,
    vfs_cache_pressure: int,
    log_cb: LogCallback | None = None,
) -> tuple[bool, str]:
    sw = max(1, min(100, int(swappiness)))
    vfs = max(10, min(200, int(vfs_cache_pressure)))
    ok, _, _, errs = execute_helper_command(
        ["set-sysctl", str(sw), str(vfs)],
        log_cb=log_cb,
    )
    if ok:
        return True, f"Ajustes aplicados e salvos: swappiness={sw}, vfs_cache_pressure={vfs}."
    return False, "; ".join(errs) if errs else "Não foi possível aplicar os ajustes."


def enable_fstrim_timer(log_cb: LogCallback | None = None) -> tuple[bool, str]:
    ok, _, _, errs = execute_helper_command(["enable-fstrim-timer"], log_cb=log_cb)
    if ok:
        return True, "Timer semanal fstrim.timer ativado com sucesso."
    return False, "; ".join(errs) if errs else "Falha ao ativar fstrim.timer."


def run_fstrim_now(log_cb: LogCallback | None = None) -> tuple[bool, str]:
    ok, _, _, errs = execute_helper_command(["fstrim"], log_cb=log_cb)
    if ok:
        return True, "TRIM executado no SSD com sucesso."
    return False, "; ".join(errs) if errs else "Falha ao executar TRIM."


def drop_ram_caches(log_cb: LogCallback | None = None) -> tuple[bool, str]:
    ok, _, _, errs = execute_helper_command(["drop-caches"], log_cb=log_cb)
    if ok:
        return True, "Cache de páginas da memória liberado."
    return False, "; ".join(errs) if errs else "Falha ao liberar cache de RAM."


def check_apt_updates() -> tuple[int, list[str], str]:
    """Verifica pacotes atualizáveis já presentes no cache local do APT (somente leitura)."""
    if not shutil.which("apt-get"):
        return 0, [], "apt-get não disponível."
    try:
        env = os.environ.copy()
        env["LC_ALL"] = "C"
        res = subprocess.run(
            ["apt-get", "-s", "upgrade"],
            capture_output=True,
            text=True,
            timeout=20,
            env=env,
            check=False,
        )
        pkgs: list[str] = []
        for line in res.stdout.splitlines():
            if line.startswith("Inst "):
                parts = line.split()
                if len(parts) >= 2:
                    pkgs.append(parts[1])
        return len(pkgs), pkgs, ""
    except (OSError, subprocess.SubprocessError) as exc:
        return 0, [], str(exc)


def refresh_and_upgrade_apt(log_cb: LogCallback | None = None) -> tuple[bool, str]:
    ok, _, _, errs = execute_helper_command(["apt-upgrade"], log_cb=log_cb, timeout=600)
    if ok:
        return True, "Sistema atualizado com sucesso!"
    return False, "; ".join(errs) if errs else "Falha ao atualizar o sistema."
