"""Interface de linha de comando (CLI) e modo automático do MintBoost."""

from __future__ import annotations

import argparse
import sys

from . import __app_name__, __version__
from .cleaner import run_optimization
from .config import Settings, format_bytes
from .metrics import compute_health_score, get_system_info, take_snapshot
from .scanner import run_full_scan


def _notify_user(title: str, body: str) -> None:
    try:
        import gi

        gi.require_version("Notify", "0.7")
        from gi.repository import Notify

        Notify.init(__app_name__)
        Notify.Notification.new(title, body, "mintboost").show()
    except Exception:  # noqa: BLE001
        pass


def cmd_status() -> int:
    info = get_system_info()
    snap = take_snapshot()
    report = run_full_scan()
    score, label, tips = compute_health_score(
        snap,
        reclaimable_bytes=report.total_reclaimable_bytes,
        orphan_count=len(report.orphan_packages),
        rc_count=len(report.rc_packages),
        is_ssd=info.is_ssd,
    )
    print(f"{__app_name__} v{__version__} — {info.os_name} (Kernel {info.kernel})")
    print(f"Saúde do sistema: {score}/100 ({label})")
    print(f"CPU: {snap.cpu_percent:.1f}% | RAM: {snap.mem_percent:.1f}% ({format_bytes(snap.mem_used)}/{format_bytes(snap.mem_total)})")
    print(f"Disco /: {snap.disk_percent:.1f}% (livre: {format_bytes(snap.disk_free)})")
    if snap.cpu_temp_c is not None:
        print(f"Temperatura CPU: {snap.cpu_temp_c:.1f} °C")
    print(f"Espaço recuperável estimado: {format_bytes(report.total_reclaimable_bytes)}")
    print("Dicas:")
    for tip in tips:
        print(f"  • {tip}")
    return 0


def cmd_scan() -> int:
    report = run_full_scan()
    print(f"Varredura do {__app_name__} — recuperável estimado: {format_bytes(report.total_reclaimable_bytes)}")
    print("-" * 68)
    for item in report.items:
        size = format_bytes(item.estimated_bytes) if item.estimated_bytes > 0 else f"{item.count} item(ns)"
        root_tag = " [Admin]" if item.requires_root else ""
        print(f"• {item.title}{root_tag}: {size}")
        if item.warning:
            print(f"    ⚠ {item.warning}")
    return 0


def cmd_auto_clean(dry_run: bool = False) -> int:
    settings = Settings.load()
    safe_user_ids = ["thumbnails", "browser_cache", "user_cache_temp", "flatpak_unused"]
    result = run_optimization(
        selected_ids=safe_user_ids,
        settings=settings,
        dry_run=dry_run,
        include_root=False,
        mode_label="automatica",
        log_cb=print,
    )
    if not dry_run and settings.auto_clean_notify:
        _notify_user(
            f"{__app_name__} — Limpeza automática",
            f"Concluída! {format_bytes(result.bytes_freed)} liberados.",
        )
    return 0 if result.tasks_failed == 0 else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="mintboost",
        description="MintBoost — Otimizador completo para notebooks com Linux Mint.",
    )
    parser.add_argument("--version", action="version", version=f"{__app_name__} {__version__}")
    parser.add_argument("--scan", action="store_true", help="Executa varredura somente-leitura e exibe resumo.")
    parser.add_argument("--status", action="store_true", help="Mostra pontuação de saúde e métricas atuais.")
    parser.add_argument(
        "--auto-clean",
        action="store_true",
        help="Executa limpeza automática segura de usuário (sem solicitar senha).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Usado com --auto-clean para simular sem apagar nada.",
    )

    args = parser.parse_args(argv)

    if args.status:
        return cmd_status()
    if args.scan:
        return cmd_scan()
    if args.auto_clean:
        return cmd_auto_clean(dry_run=args.dry_run)

    # Sem flags: abre a interface gráfica GTK 3
    from .app import run_gui

    return run_gui()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
