"""Janela principal GTK 3 do MintBoost."""

from __future__ import annotations

import threading

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from . import __app_id__, __app_name__, __version__
from .cleaner import run_optimization
from .config import Settings, format_bytes, get_icon_path
from .history import total_bytes_freed
from .metrics import CpuSampler, get_system_info, get_uptime_seconds, take_snapshot
from .scanner import ScanReport, run_full_scan
from .ui.automation_view import AutomationView
from .ui.cleaner_view import CleanerView
from .ui.dashboard_view import DashboardView
from .ui.history_view import HistoryView
from .ui.performance_view import PerformanceView
from .ui.startup_view import StartupView
from .ui.styles import CSS


def send_notification(title: str, body: str) -> None:
    try:
        gi.require_version("Notify", "0.7")
        from gi.repository import Notify

        if not Notify.is_initted():
            Notify.init(__app_name__)
        n = Notify.Notification.new(title, body, "mintboost")
        n.show()
    except Exception:  # noqa: BLE001
        pass


class MintBoostWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application) -> None:
        super().__init__(application=app, title=__app_name__)
        self.set_default_size(1040, 700)
        self.set_position(Gtk.WindowPosition.CENTER)

        icon_path = get_icon_path()
        if icon_path:
            try:
                self.set_icon_from_file(str(icon_path))
            except GLib.Error:
                pass

        self._settings = Settings.load()
        self._sys_info = get_system_info()
        self._cpu_sampler = CpuSampler()
        self._last_report: ScanReport | None = None
        self._busy = False
        self._nav_buttons: dict[str, Gtk.Button] = {}

        # Aplica CSS
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        screen = Gdk.Screen.get_default()
        if screen:
            Gtk.StyleContext.add_provider_for_screen(
                screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )

        # Headerbar nativa limpa
        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.set_title(__app_name__)
        header.set_subtitle("Otimizador Completo para Linux Mint")
        self.set_titlebar(header)

        # Layout principal: sidebar + stack
        outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.add(outer)

        sidebar = self._build_sidebar()
        outer.pack_start(sidebar, False, False, 0)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(140)
        outer.pack_start(self.stack, True, True, 0)

        # Views
        self.dashboard_view = DashboardView(
            self._sys_info,
            on_scan=self.start_scan,
            on_optimize=self.start_full_optimization,
        )
        self.cleaner_view = CleanerView(
            self._settings,
            on_scan=self.start_scan,
            on_run=self.start_selected_optimization,
        )
        self.performance_view = PerformanceView(
            self._settings,
            on_refresh_metrics=self._poll_metrics,
        )
        self.startup_view = StartupView()
        self.automation_view = AutomationView(self._settings)
        self.history_view = HistoryView()

        self.stack.add_named(self.dashboard_view, "dashboard")
        self.stack.add_named(self.cleaner_view, "cleaner")
        self.stack.add_named(self.performance_view, "performance")
        self.stack.add_named(self.startup_view, "startup")
        self.stack.add_named(self.automation_view, "automation")
        self.stack.add_named(self.history_view, "history")

        self._switch_page("dashboard")
        self.show_all()

        # Primeira leitura + timer leve (a cada 2s) + varredura inicial
        self._poll_metrics()
        GLib.timeout_add_seconds(2, self._poll_metrics)
        GLib.idle_add(self.start_scan)

    def _build_sidebar(self) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_size_request(216, -1)
        box.get_style_context().add_class("mintboost-sidebar")

        # Brand
        brand = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        brand.set_margin_bottom(14)
        brand.set_margin_start(8)
        brand.set_margin_end(8)

        title = Gtk.Label(label=f"🍃 {__app_name__}", xalign=0)
        title.get_style_context().add_class("mintboost-brand-title")
        sub = Gtk.Label(label=f"Linux Mint • v{__version__}", xalign=0)
        sub.get_style_context().add_class("mintboost-brand-sub")
        brand.pack_start(title, False, False, 0)
        brand.pack_start(sub, False, False, 0)
        box.pack_start(brand, False, False, 0)

        items = [
            ("dashboard", "◉  Visão Geral"),
            ("cleaner", "✦  Limpeza"),
            ("performance", "⚡  Desempenho"),
            ("startup", "↗  Inicialização"),
            ("automation", "⏱  Automação"),
            ("history", "☰  Histórico"),
        ]
        for page_id, label in items:
            btn = Gtk.Button(label=label)
            btn.set_relief(Gtk.ReliefStyle.NONE)
            child = btn.get_child()
            if isinstance(child, Gtk.Label):
                child.set_xalign(0.0)
            btn.get_style_context().add_class("mintboost-nav-row")
            btn.connect("clicked", lambda _w, pid=page_id: self._switch_page(pid))
            self._nav_buttons[page_id] = btn
            box.pack_start(btn, False, False, 0)

        spacer = Gtk.Box()
        box.pack_start(spacer, True, True, 0)

        self.sidebar_status = Gtk.Label(label="● Pronto", xalign=0)
        self.sidebar_status.set_margin_start(10)
        self.sidebar_status.set_margin_bottom(4)
        self.sidebar_status.get_style_context().add_class("mintboost-muted")
        box.pack_end(self.sidebar_status, False, False, 0)
        return box

    def _switch_page(self, page_id: str) -> None:
        self.stack.set_visible_child_name(page_id)
        for pid, btn in self._nav_buttons.items():
            ctx = btn.get_style_context()
            if pid == page_id:
                ctx.add_class("mintboost-nav-active")
            else:
                ctx.remove_class("mintboost-nav-active")
        if page_id == "startup":
            self.startup_view.ensure_loaded()
        elif page_id == "history":
            self.history_view.refresh()
        elif page_id == "automation":
            self.automation_view.refresh_status()

    def _set_busy(self, busy: bool, status_text: str = "") -> None:
        self._busy = busy
        self.dashboard_view.set_busy(busy)
        self.cleaner_view.set_busy(busy)
        if status_text:
            self.sidebar_status.set_text(status_text)
        else:
            self.sidebar_status.set_text("● Ocupado..." if busy else "● Pronto")

    def _poll_metrics(self) -> bool:
        snap = take_snapshot(self._cpu_sampler)
        uptime = get_uptime_seconds()
        freed = total_bytes_freed()
        self.dashboard_view.update_metrics(snap, uptime, freed)
        self.performance_view.update_snapshot(snap)
        return True

    def start_scan(self) -> None:
        if self._busy:
            return
        self._set_busy(True, "● Analisando...")
        self.cleaner_view.log_panel.set_progress(0.3, "Analisando caches, pacotes e logs...")

        def worker() -> None:
            report = run_full_scan()

            def apply() -> bool:
                self._last_report = report
                self.dashboard_view.update_scan(report)
                self.cleaner_view.populate(report)
                self.cleaner_view.log_panel.set_progress(
                    1.0,
                    f"Análise concluída — {format_bytes(report.total_reclaimable_bytes)} estimados.",
                )
                self._set_busy(False, "● Pronto")
                return False

            GLib.idle_add(apply)

        threading.Thread(target=worker, daemon=True).start()

    def start_full_optimization(self, dry_run: bool) -> None:
        selected = self.cleaner_view.get_selected_ids()
        if not selected:
            # Usa os itens seguros padrão caso a varredura ainda não tenha terminado
            selected = [k for k, v in self._settings.clean_selection.items() if v]
        self._switch_page("cleaner")
        self.start_selected_optimization(selected, dry_run=dry_run, mode_label="completa")

    def start_selected_optimization(
        self,
        selected_ids: list[str],
        dry_run: bool = False,
        mode_label: str = "limpeza",
    ) -> None:
        if self._busy:
            return
        if not selected_ids:
            self.cleaner_view.log_panel.append("⚠ Selecione pelo menos um item para limpar.")
            return

        self._set_busy(True, "● Simulando..." if dry_run else "● Otimizando...")
        self.cleaner_view.log_panel.clear()

        def worker() -> None:
            result = run_optimization(
                selected_ids=selected_ids,
                settings=self._settings,
                dry_run=dry_run,
                include_root=True,
                mode_label=mode_label,
                log_cb=self.cleaner_view.log_panel.append,
                progress_cb=self.cleaner_view.log_panel.set_progress,
            )

            def finish() -> bool:
                self._set_busy(False, "● Concluído")
                self.history_view.refresh()
                self._poll_metrics()
                if not dry_run and self._settings.auto_clean_notify:
                    send_notification(
                        "MintBoost — Otimização concluída",
                        f"{format_bytes(result.bytes_freed)} liberados em {result.duration_seconds:.1f}s.",
                    )
                if not dry_run:
                    self.start_scan()
                return False

            GLib.idle_add(finish)

        threading.Thread(target=worker, daemon=True).start()


class MintBoostApp(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(application_id=__app_id__, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self._window: MintBoostWindow | None = None

    def do_activate(self) -> None:
        if self._window is None:
            self._window = MintBoostWindow(self)
        self._window.present()


def run_gui() -> int:
    app = MintBoostApp()
    return app.run(None)
