"""Executor seguro de tarefas de limpeza e otimização (usuário + helper root único)."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .config import HOME, Settings, format_bytes, get_helper_path
from .history import append_history
from .scanner import (
    BROWSER_PROFILES,
    SAFE_USER_CACHE_DIRS,
    dir_size,
    get_running_browsers,
)

LogCallback = Callable[[str], None]
ProgressCallback = Callable[[float, str], None]

ROOT_ACTION_MAP = {
    "apt_cache": "clean-apt",
    "apt_autoremove": "autoremove",
    "dpkg_rc": "purge-rc",
    "journal_logs": "vacuum-journal",
    "crash_reports": "clean-crash",
    "old_tmp": "clean-tmp",
    "fstrim": "fstrim",
    "drop_caches": "drop-caches",
}


@dataclass
class RunResult:
    bytes_freed: int = 0
    tasks_ok: int = 0
    tasks_failed: int = 0
    duration_seconds: float = 0.0
    actions_done: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    dry_run: bool = False


def _remove_contents(directory: Path, dry_run: bool = False) -> tuple[int, int]:
    """Remove conteúdo interno de `directory` preservando o diretório raiz."""
    if not directory.exists():
        return 0, 0
    freed = 0
    removed = 0
    for child in list(directory.iterdir()):
        try:
            if child.is_symlink():
                if not dry_run:
                    child.unlink(missing_ok=True)
                removed += 1
            elif child.is_dir():
                s, c = dir_size(child)
                if not dry_run:
                    shutil.rmtree(child, ignore_errors=True)
                freed += s
                removed += c
            else:
                s = child.stat().st_size
                if not dry_run:
                    child.unlink(missing_ok=True)
                freed += s
                removed += 1
        except OSError:
            continue
    return freed, removed


def clean_user_thumbnails(dry_run: bool = False) -> tuple[int, str]:
    thumb_dir = HOME / ".cache" / "thumbnails"
    if not thumb_dir.exists():
        return 0, "Nenhuma miniatura em cache."
    freed, count = _remove_contents(thumb_dir, dry_run=dry_run)
    prefix = "[Simulação] " if dry_run else ""
    return freed, f"{prefix}Miniaturas: {count} arquivo(s) ({format_bytes(freed)})."


def clean_user_trash(dry_run: bool = False) -> tuple[int, str]:
    trash_root = HOME / ".local" / "share" / "Trash"
    total_freed = 0
    total_count = 0
    for sub in ("files", "info", "expunged"):
        target = trash_root / sub
        if target.exists():
            f, c = _remove_contents(target, dry_run=dry_run)
            total_freed += f
            total_count += c
    prefix = "[Simulação] " if dry_run else ""
    return total_freed, f"{prefix}Lixeira: {total_count} item(ns) ({format_bytes(total_freed)})."


def clean_browser_caches(dry_run: bool = False) -> tuple[int, str]:
    running = set(get_running_browsers())
    total_freed = 0
    cleaned_names: list[str] = []
    skipped_names: list[str] = []

    for key, info in BROWSER_PROFILES.items():
        any_dir = any(p.exists() for p in info["cache_dirs"])
        if not any_dir:
            continue
        if key in running:
            skipped_names.append(info["label"])
            continue
        sub_freed = 0
        for cdir in info["cache_dirs"]:
            if cdir.exists():
                f, _ = _remove_contents(cdir, dry_run=dry_run)
                sub_freed += f
        total_freed += sub_freed
        cleaned_names.append(f"{info['label']} ({format_bytes(sub_freed)})")

    prefix = "[Simulação] " if dry_run else ""
    parts: list[str] = []
    if cleaned_names:
        parts.append("limpos: " + ", ".join(cleaned_names))
    if skipped_names:
        parts.append("ignorados (abertos): " + ", ".join(skipped_names))
    if not parts:
        return 0, f"{prefix}Nenhum cache de navegador encontrado."
    return total_freed, f"{prefix}Navegadores — " + " | ".join(parts) + "."


def clean_user_temp_caches(dry_run: bool = False) -> tuple[int, str]:
    cache_root = HOME / ".cache"
    total_freed = 0
    cleaned: list[str] = []
    for rel in SAFE_USER_CACHE_DIRS:
        target = cache_root / rel
        if target.exists():
            f, _ = _remove_contents(target, dry_run=dry_run)
            if f > 0:
                total_freed += f
                cleaned.append(rel)
    prefix = "[Simulação] " if dry_run else ""
    if not cleaned:
        return 0, f"{prefix}Caches temporários já estão limpos."
    return (
        total_freed,
        f"{prefix}Caches de apps ({', '.join(cleaned[:6])}): {format_bytes(total_freed)}.",
    )


def clean_flatpak_unused(dry_run: bool = False) -> tuple[int, str]:
    if not shutil.which("flatpak"):
        return 0, "Flatpak não instalado."
    if dry_run:
        return 0, "[Simulação] Verificaria e removeria runtimes Flatpak não usados."
    try:
        res = subprocess.run(
            ["flatpak", "uninstall", "--unused", "-y"],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if res.returncode == 0:
            return 0, "Runtimes Flatpak não utilizados removidos (se existentes)."
        return 0, f"Aviso ao limpar Flatpak: {res.stderr.strip() or res.stdout.strip()}"
    except (OSError, subprocess.SubprocessError) as exc:
        return 0, f"Erro no Flatpak: {exc}"


def execute_helper_command(
    args: list[str],
    log_cb: LogCallback | None = None,
    timeout: int = 300,
) -> tuple[bool, int, list[str], list[str]]:
    """Executa o helper privilegiado via pkexec (uma única solicitação de senha)."""
    helper = get_helper_path()
    if not helper.exists():
        msg = f"Helper privilegiado não encontrado: {helper}"
        if log_cb:
            log_cb(f"✖ {msg}")
        return False, 0, [], [msg]

    if os.geteuid() == 0:
        cmd = [str(helper), *args]
    else:
        pkexec = shutil.which("pkexec")
        if not pkexec:
            msg = "pkexec não encontrado para executar tarefas de administrador."
            if log_cb:
                log_cb(f"✖ {msg}")
            return False, 0, [], [msg]
        cmd = [pkexec, str(helper), *args]

    freed_bytes = 0
    done: list[str] = []
    errors: list[str] = []

    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            line = raw_line.rstrip()
            if not line:
                continue
            if line.startswith("@@OK:"):
                parts = line.split(":", 3)
                action = parts[1] if len(parts) > 1 else "tarefa"
                try:
                    b = int(parts[2]) if len(parts) > 2 else 0
                except ValueError:
                    b = 0
                detail = parts[3] if len(parts) > 3 else ""
                freed_bytes += max(0, b)
                done.append(action)
                if log_cb:
                    extra = f" — {detail}" if detail else ""
                    log_cb(f"✔ {action}{extra}")
            elif line.startswith("@@ERR:"):
                parts = line.split(":", 2)
                action = parts[1] if len(parts) > 1 else "tarefa"
                detail = parts[2] if len(parts) > 2 else "falhou"
                errors.append(f"{action}: {detail}")
                if log_cb:
                    log_cb(f"✖ {action}: {detail}")
            elif line.startswith("@@INFO:"):
                if log_cb:
                    log_cb(f"• {line[7:]}")
            else:
                if log_cb:
                    log_cb(f"  {line}")
        rc = proc.wait(timeout=timeout)
        if rc == 126 or rc == 127:
            msg = "Autorização de administrador cancelada pelo usuário."
            if msg not in errors:
                errors.append(msg)
            if log_cb:
                log_cb(f"⚠ {msg}")
            return False, freed_bytes, done, errors
        return (rc == 0 and not errors), freed_bytes, done, errors
    except subprocess.TimeoutExpired:
        msg = "Tempo limite excedido ao executar tarefas administrativas."
        errors.append(msg)
        if log_cb:
            log_cb(f"✖ {msg}")
        return False, freed_bytes, done, errors
    except OSError as exc:
        msg = f"Falha ao iniciar helper: {exc}"
        errors.append(msg)
        if log_cb:
            log_cb(f"✖ {msg}")
        return False, freed_bytes, done, errors


def run_optimization(
    selected_ids: list[str],
    settings: Settings,
    dry_run: bool = False,
    include_root: bool = True,
    mode_label: str = "completa",
    log_cb: LogCallback | None = None,
    progress_cb: ProgressCallback | None = None,
) -> RunResult:
    """Executa todas as tarefas selecionadas (usuário primeiro, depois 1 único pkexec)."""
    start = time.monotonic()
    result = RunResult(dry_run=dry_run)

    user_tasks = [
        ("thumbnails", "Limpando miniaturas...", clean_user_thumbnails),
        ("trash", "Esvaziando Lixeira...", clean_user_trash),
        ("browser_cache", "Limpando cache de navegadores...", clean_browser_caches),
        ("user_cache_temp", "Limpando caches temporários...", clean_user_temp_caches),
        ("flatpak_unused", "Limpando runtimes Flatpak...", clean_flatpak_unused),
    ]

    active_user_tasks = [t for t in user_tasks if t[0] in selected_ids]
    root_actions: list[str] = []
    if include_root:
        for item_id in selected_ids:
            mapped = ROOT_ACTION_MAP.get(item_id)
            if mapped:
                if mapped == "vacuum-journal":
                    root_actions.append(f"vacuum-journal={settings.journal_max_age},{settings.journal_max_size}")
                else:
                    root_actions.append(mapped)

    total_steps = max(1, len(active_user_tasks) + (1 if root_actions else 0))
    step = 0

    def emit(msg: str) -> None:
        if log_cb:
            log_cb(msg)

    emit(
        "Iniciando simulação (nenhuma alteração será feita)..."
        if dry_run
        else "Iniciando otimização do sistema..."
    )

    for item_id, label, func in active_user_tasks:
        if progress_cb:
            progress_cb(step / total_steps, label)
        try:
            freed, msg = func(dry_run=dry_run)
            result.bytes_freed += freed
            result.tasks_ok += 1
            result.actions_done.append(item_id)
            emit(f"✔ {msg}")
        except Exception as exc:  # noqa: BLE001
            result.tasks_failed += 1
            result.errors.append(f"{item_id}: {exc}")
            emit(f"✖ Erro em {item_id}: {exc}")
        step += 1

    if root_actions:
        if progress_cb:
            progress_cb(step / total_steps, "Executando tarefas de sistema...")
        if dry_run:
            for act in root_actions:
                result.tasks_ok += 1
                result.actions_done.append(act)
                emit(f"✔ [Simulação] Executaria (root): {act}")
        else:
            emit("• Solicitando permissão de administrador (apenas uma vez)...")
            ok, r_freed, r_done, r_errors = execute_helper_command(
                ["batch", *root_actions],
                log_cb=emit,
            )
            result.bytes_freed += r_freed
            result.tasks_ok += len(r_done)
            result.tasks_failed += len(r_errors)
            result.actions_done.extend(r_done)
            result.errors.extend(r_errors)
            if not ok and not r_errors:
                result.tasks_failed += 1
        step += 1

    if progress_cb:
        progress_cb(1.0, "Concluído!")

    result.duration_seconds = round(time.monotonic() - start, 2)
    summary = (
        f"{'Simulação' if dry_run else 'Otimização'} concluída em {result.duration_seconds:.1f}s — "
        f"{format_bytes(result.bytes_freed)} liberados, {result.tasks_ok} tarefa(s) ok"
    )
    if result.tasks_failed:
        summary += f", {result.tasks_failed} aviso(s)/erro(s)"
    summary += "."
    emit(summary)

    if not dry_run:
        settings.last_clean_timestamp = datetime.now().isoformat(timespec="seconds")
        settings.save()
        append_history(
            mode=mode_label,
            bytes_freed=result.bytes_freed,
            tasks_ok=result.tasks_ok,
            tasks_failed=result.tasks_failed,
            duration_seconds=result.duration_seconds,
            summary=summary,
            actions=result.actions_done,
        )
    return result
