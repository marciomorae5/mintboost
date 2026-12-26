"""Aba Limpeza: seleção granular com tamanhos reais, simulação e log ao vivo."""

from __future__ import annotations

from collections.abc import Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from ..config import Settings, format_bytes
from ..scanner import CleanItem, ScanReport
from .widgets import LogPanel, make_badge, make_card, make_header, make_section_title


class CleanerView(Gtk.ScrolledWindow):
    def __init__(
        self,
        settings: Settings,
        on_scan: Callable[[], None],
        on_run: Callable[[list[str], bool], None],
    ) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._settings = settings
        self._checks: dict[str, Gtk.CheckButton] = {}
        self._size_labels: dict[str, Gtk.Label] = {}
        self._meta_labels: dict[str, Gtk.Label] = {}
        self._items_by_id: dict[str, CleanItem] = {}

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        root.set_margin_top(22)
        root.set_margin_bottom(22)
        root.set_margin_start(24)
        root.set_margin_end(24)
        self.add(root)

        root.pack_start(
            make_header(
                "Limpeza Inteligente",
                "Selecione exatamente o que deseja limpar. Caches pessoais nunca removem senhas ou logins.",
            ),
            False,
            False,
            0,
        )

        # Barra de resumo + ações
        bar = make_card()
        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.summary_label = Gtk.Label(label="Clique em Analisar para verificar o sistema.", xalign=0)
        self.summary_label.get_style_context().add_class("mintboost-section-title")
        top_row.pack_start(self.summary_label, True, True, 0)

        self.btn_select_safe = Gtk.Button(label="Seguros")
        self.btn_select_safe.get_style_context().add_class("mintboost-btn-secondary")
        self.btn_select_safe.connect("clicked", lambda *_: self._select_safe())
        top_row.pack_start(self.btn_select_safe, False, False, 0)

        self.btn_scan = Gtk.Button(label="↻ Analisar")
        self.btn_scan.get_style_context().add_class("mintboost-btn-secondary")
        self.btn_scan.connect("clicked", lambda *_: on_scan())
        top_row.pack_start(self.btn_scan, False, False, 0)

        self.btn_dryrun = Gtk.Button(label="Simular")
        self.btn_dryrun.get_style_context().add_class("mintboost-btn-secondary")
        self.btn_dryrun.connect("clicked", lambda *_: on_run(self.get_selected_ids(), True))
        top_row.pack_start(self.btn_dryrun, False, False, 0)

        self.btn_clean = Gtk.Button(label="Limpar selecionados")
        self.btn_clean.get_style_context().add_class("mintboost-btn-primary")
        self.btn_clean.connect("clicked", lambda *_: on_run(self.get_selected_ids(), False))
        top_row.pack_start(self.btn_clean, False, False, 0)
        bar.pack_start(top_row, False, False, 0)
        root.pack_start(bar, False, False, 0)

        # Lista de categorias
        self.list_card = make_card()
        self.list_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        placeholder = Gtk.Label(label="Aguardando primeira análise...", xalign=0)
        placeholder.get_style_context().add_class("mintboost-muted")
        self.list_container.pack_start(placeholder, False, False, 0)
        self.list_card.pack_start(self.list_container, False, False, 0)
        root.pack_start(self.list_card, False, False, 0)

        # Painel de log em tempo real
        log_card = make_card()
        log_card.pack_start(make_section_title("Execução e Registro"), False, False, 0)
        self.log_panel = LogPanel(height=165)
        log_card.pack_start(self.log_panel, False, False, 0)
        root.pack_start(log_card, False, False, 0)

    def set_busy(self, busy: bool) -> None:
        self.btn_clean.set_sensitive(not busy)
        self.btn_dryrun.set_sensitive(not busy)
        self.btn_scan.set_sensitive(not busy)
        self.btn_select_safe.set_sensitive(not busy)

    def get_selected_ids(self) -> list[str]:
        return [item_id for item_id, cb in self._checks.items() if cb.get_active()]

    def _select_safe(self) -> None:
        for item_id, cb in self._checks.items():
            item = self._items_by_id.get(item_id)
            active = bool(item and item.safe_default and item.available)
            cb.set_active(active)
            self._settings.clean_selection[item_id] = active
        self._settings.save()
        self._update_selected_summary()

    def _on_toggled(self, item_id: str, cb: Gtk.CheckButton) -> None:
        self._settings.clean_selection[item_id] = cb.get_active()
        self._settings.save()
        self._update_selected_summary()

    def _update_selected_summary(self) -> None:
        total = 0
        count = 0
        for item_id, cb in self._checks.items():
            if not cb.get_active():
                continue
            count += 1
            item = self._items_by_id.get(item_id)
            if item:
                total += item.estimated_bytes
        self.summary_label.set_text(
            f"{count} item(ns) selecionado(s) • até {format_bytes(total)} estimados"
        )

    def populate(self, report: ScanReport) -> None:
        for child in self.list_container.get_children():
            self.list_container.remove(child)
        self._checks.clear()
        self._items_by_id.clear()

        groups = [
            ("usuario", "Limpeza do Usuário (sem senha)"),
            ("sistema", "Limpeza do Sistema (1 única senha via pkexec)"),
            ("desempenho", "Manutenção Avançada"),
        ]
        for cat_key, cat_title in groups:
            cat_items = [i for i in report.items if i.category == cat_key]
            if not cat_items:
                continue
            self.list_container.pack_start(make_section_title(cat_title), False, False, 0)
            for item in cat_items:
                self._items_by_id[item.item_id] = item
                row = self._build_item_row(item)
                self.list_container.pack_start(row, False, False, 0)

        self.list_container.show_all()
        self._update_selected_summary()

    def _build_item_row(self, item: CleanItem) -> Gtk.Box:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        row.get_style_context().add_class("mintboost-item-row")

        cb = Gtk.CheckButton()
        saved = self._settings.clean_selection.get(item.item_id, item.safe_default)
        cb.set_active(bool(saved and item.available))
        cb.set_sensitive(item.available)
        cb.set_valign(Gtk.Align.START)
        cb.set_margin_top(2)
        cb.connect("toggled", lambda widget, iid=item.item_id: self._on_toggled(iid, widget))
        self._checks[item.item_id] = cb
        row.pack_start(cb, False, False, 0)

        text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        t_lbl = Gtk.Label(label=item.title, xalign=0)
        t_lbl.set_markup(f"<b>{GLib.markup_escape_text(item.title)}</b>")
        title_row.pack_start(t_lbl, False, False, 0)
        if item.requires_root:
            title_row.pack_start(make_badge("Admin", "amber"), False, False, 0)
        if not item.safe_default:
            title_row.pack_start(make_badge("Opcional", ""), False, False, 0)
        if not item.available:
            title_row.pack_start(make_badge("Indisponível", ""), False, False, 0)
        text_col.pack_start(title_row, False, False, 0)

        d_lbl = Gtk.Label(label=item.description, xalign=0)
        d_lbl.set_line_wrap(True)
        d_lbl.get_style_context().add_class("mintboost-muted")
        text_col.pack_start(d_lbl, False, False, 0)

        if item.warning:
            w_lbl = Gtk.Label(label=f"⚠ {item.warning}", xalign=0)
            w_lbl.set_line_wrap(True)
            w_lbl.get_style_context().add_class("mintboost-muted")
            text_col.pack_start(w_lbl, False, False, 0)
        elif item.details:
            preview = ", ".join(item.details[:5])
            if len(item.details) > 5:
                preview += f" (+{len(item.details) - 5})"
            det_lbl = Gtk.Label(label=preview, xalign=0)
            det_lbl.set_line_wrap(True)
            det_lbl.get_style_context().add_class("mintboost-muted")
            text_col.pack_start(det_lbl, False, False, 0)

        row.pack_start(text_col, True, True, 0)

        right_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        right_col.set_valign(Gtk.Align.CENTER)
        if item.estimated_bytes > 0:
            sz_text = format_bytes(item.estimated_bytes)
            variant = "mint" if item.estimated_bytes > 100 * 1024 * 1024 else ""
        elif item.count > 0:
            sz_text = f"{item.count} item(ns)"
            variant = "amber"
        else:
            sz_text = "Pronto" if item.available else "—"
            variant = ""
        right_col.pack_start(make_badge(sz_text, variant), False, False, 0)
        row.pack_end(right_col, False, False, 0)
        return row
