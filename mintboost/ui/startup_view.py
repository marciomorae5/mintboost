"""Aba Inicialização: análise de tempo de boot (systemd-analyze) e gerenciador de autostart."""

from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from ..startup import AutostartEntry, analyze_boot, list_autostart_entries, set_autostart_enabled
from .widgets import make_badge, make_card, make_header, make_section_title


class StartupView(Gtk.ScrolledWindow):
    def __init__(self) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        root.set_margin_top(22)
        root.set_margin_bottom(22)
        root.set_margin_start(24)
        root.set_margin_end(24)
        self.add(root)

        root.pack_start(
            make_header(
                "Inicialização",
                "Descubra quais serviços deixam o boot lento e controle aplicativos que abrem ao entrar.",
            ),
            False,
            False,
            0,
        )

        # Tempo de boot
        boot_card = make_card()
        boot_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        boot_top.pack_start(make_section_title("Diagnóstico do Boot (systemd-analyze)"), True, True, 0)
        btn_refresh = Gtk.Button(label="↻ Atualizar")
        btn_refresh.get_style_context().add_class("mintboost-btn-secondary")
        btn_refresh.connect("clicked", lambda *_: self.refresh())
        boot_top.pack_end(btn_refresh, False, False, 0)
        boot_card.pack_start(boot_top, False, False, 0)

        self.boot_summary = Gtk.Label(label="Carregando tempo de inicialização...", xalign=0)
        self.boot_summary.set_line_wrap(True)
        self.boot_summary.get_style_context().add_class("mintboost-muted")
        boot_card.pack_start(self.boot_summary, False, False, 0)

        self.services_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        boot_card.pack_start(self.services_box, False, False, 0)
        root.pack_start(boot_card, False, False, 0)

        # Autostart do usuário
        auto_card = make_card()
        auto_card.pack_start(make_section_title("Aplicativos na Inicialização da Sessão"), False, False, 0)
        auto_desc = Gtk.Label(
            label="Desativar um item não apaga o aplicativo — ele apenas deixa de abrir automaticamente no login.",
            xalign=0,
        )
        auto_desc.set_line_wrap(True)
        auto_desc.get_style_context().add_class("mintboost-muted")
        auto_card.pack_start(auto_desc, False, False, 0)

        self.auto_status = Gtk.Label(label="", xalign=0)
        self.auto_status.get_style_context().add_class("mintboost-muted")
        auto_card.pack_start(self.auto_status, False, False, 0)

        self.autostart_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        auto_card.pack_start(self.autostart_box, False, False, 0)
        root.pack_start(auto_card, False, False, 0)

        self._loaded = False

    def ensure_loaded(self) -> None:
        if not self._loaded:
            self._loaded = True
            self.refresh()

    def refresh(self) -> None:
        self.boot_summary.set_text("Analisando serviços de inicialização...")

        def worker() -> None:
            boot = analyze_boot(limit=12)
            entries = list_autostart_entries()

            def apply() -> bool:
                self._render_boot(boot.summary, boot.services)
                self._render_autostart(entries)
                return False

            GLib.idle_add(apply)

        threading.Thread(target=worker, daemon=True).start()

    def _render_boot(self, summary: str, services: list) -> None:
        self.boot_summary.set_text(summary)
        for child in self.services_box.get_children():
            self.services_box.remove(child)

        if not services:
            lbl = Gtk.Label(label="Nenhum detalhe de serviço disponível.", xalign=0)
            lbl.get_style_context().add_class("mintboost-muted")
            self.services_box.pack_start(lbl, False, False, 0)
        else:
            max_sec = max((s.seconds for s in services), default=1.0) or 1.0
            for svc in services:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                name_lbl = Gtk.Label(label=svc.name, xalign=0)
                name_lbl.set_ellipsize(3)
                name_lbl.set_size_request(280, -1)
                row.pack_start(name_lbl, True, True, 0)

                bar = Gtk.ProgressBar()
                bar.get_style_context().add_class("mintboost-progress")
                bar.set_fraction(min(1.0, svc.seconds / max_sec))
                bar.set_size_request(140, -1)
                bar.set_valign(Gtk.Align.CENTER)
                row.pack_start(bar, False, False, 0)

                variant = "red" if svc.seconds >= 3.0 else ("amber" if svc.seconds >= 1.0 else "mint")
                badge = make_badge(svc.time_text, variant)
                badge.set_size_request(78, -1)
                row.pack_end(badge, False, False, 0)
                self.services_box.pack_start(row, False, False, 0)
        self.services_box.show_all()

    def _render_autostart(self, entries: list[AutostartEntry]) -> None:
        for child in self.autostart_box.get_children():
            self.autostart_box.remove(child)

        if not entries:
            lbl = Gtk.Label(label="Nenhum aplicativo encontrado na inicialização.", xalign=0)
            lbl.get_style_context().add_class("mintboost-muted")
            self.autostart_box.pack_start(lbl, False, False, 0)
        else:
            for entry in entries:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
                row.get_style_context().add_class("mintboost-item-row")

                col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                t_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                t_lbl = Gtk.Label(xalign=0)
                t_lbl.set_markup(f"<b>{GLib.markup_escape_text(entry.name)}</b>")
                t_row.pack_start(t_lbl, False, False, 0)
                if entry.is_system:
                    t_row.pack_start(make_badge("Sistema"), False, False, 0)
                col.pack_start(t_row, False, False, 0)

                desc_text = entry.comment or entry.exec_cmd
                if desc_text:
                    d_lbl = Gtk.Label(label=desc_text, xalign=0)
                    d_lbl.set_ellipsize(3)
                    d_lbl.get_style_context().add_class("mintboost-muted")
                    col.pack_start(d_lbl, False, False, 0)
                row.pack_start(col, True, True, 0)

                sw = Gtk.Switch()
                sw.set_active(entry.enabled)
                sw.set_valign(Gtk.Align.CENTER)
                sw.connect("state-set", self._on_toggle, entry)
                row.pack_end(sw, False, False, 0)
                self.autostart_box.pack_start(row, False, False, 0)

        self.autostart_box.show_all()

    def _on_toggle(self, _switch: Gtk.Switch, state: bool, entry: AutostartEntry) -> bool:
        ok, msg = set_autostart_enabled(entry, state)
        self.auto_status.set_text(("✔ " if ok else "✖ ") + msg)
        return not ok
