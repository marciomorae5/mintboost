"""Aba Histórico: registro de execuções e espaço acumulado liberado."""

from __future__ import annotations

from datetime import datetime

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from ..config import format_bytes
from ..history import clear_history, load_history, total_bytes_freed
from .widgets import make_badge, make_card, make_header, make_section_title

MODE_LABELS = {
    "completa": "Completa",
    "limpeza": "Limpeza",
    "automatica": "Automática",
    "desempenho": "Desempenho",
    "simulacao": "Simulação",
}


def _fmt_date(iso: str) -> str:
    try:
        dt = datetime.fromisoformat(iso)
        return dt.strftime("%d/%m/%Y às %H:%M")
    except ValueError:
        return iso


class HistoryView(Gtk.ScrolledWindow):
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
                "Histórico",
                "Acompanhe todas as limpezas, otimizações e o total de espaço liberado.",
            ),
            False,
            False,
            0,
        )

        top_card = make_card()
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.total_lbl = Gtk.Label(label="Total liberado: 0 B", xalign=0)
        self.total_lbl.get_style_context().add_class("mintboost-stat-value")
        row.pack_start(self.total_lbl, True, True, 0)

        btn_refresh = Gtk.Button(label="↻ Atualizar")
        btn_refresh.get_style_context().add_class("mintboost-btn-secondary")
        btn_refresh.connect("clicked", lambda *_: self.refresh())
        row.pack_start(btn_refresh, False, False, 0)

        btn_clear = Gtk.Button(label="Limpar histórico")
        btn_clear.get_style_context().add_class("mintboost-btn-danger")
        btn_clear.connect("clicked", lambda *_: self._clear())
        row.pack_start(btn_clear, False, False, 0)
        top_card.pack_start(row, False, False, 0)
        root.pack_start(top_card, False, False, 0)

        list_card = make_card()
        list_card.pack_start(make_section_title("Execuções Recentes"), False, False, 0)
        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        list_card.pack_start(self.list_box, False, False, 0)
        root.pack_start(list_card, False, False, 0)

        self.refresh()

    def _clear(self) -> None:
        clear_history()
        self.refresh()

    def refresh(self) -> None:
        entries = load_history()
        self.total_lbl.set_text(f"Total já liberado: {format_bytes(total_bytes_freed())}")

        for child in self.list_box.get_children():
            self.list_box.remove(child)

        if not entries:
            empty = Gtk.Label(
                label="Nenhuma execução registrada ainda. Rode uma otimização na Visão Geral!",
                xalign=0,
            )
            empty.get_style_context().add_class("mintboost-muted")
            self.list_box.pack_start(empty, False, False, 0)
        else:
            for e in entries[:40]:
                item = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                item.get_style_context().add_class("mintboost-item-row")

                col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
                head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                dt_lbl = Gtk.Label(xalign=0)
                dt_lbl.set_markup(f"<b>{GLib.markup_escape_text(_fmt_date(e.timestamp))}</b>")
                head.pack_start(dt_lbl, False, False, 0)
                variant = "mint" if e.mode in ("completa", "limpeza", "automatica") else ""
                head.pack_start(make_badge(MODE_LABELS.get(e.mode, e.mode), variant), False, False, 0)
                if e.tasks_failed > 0:
                    head.pack_start(make_badge(f"{e.tasks_failed} aviso(s)", "amber"), False, False, 0)
                col.pack_start(head, False, False, 0)

                sum_lbl = Gtk.Label(label=e.summary, xalign=0)
                sum_lbl.set_line_wrap(True)
                sum_lbl.get_style_context().add_class("mintboost-muted")
                col.pack_start(sum_lbl, False, False, 0)
                item.pack_start(col, True, True, 0)

                size_badge = make_badge(format_bytes(e.bytes_freed), "mint" if e.bytes_freed > 0 else "")
                size_badge.set_valign(Gtk.Align.CENTER)
                item.pack_end(size_badge, False, False, 0)
                self.list_box.pack_start(item, False, False, 0)

        self.list_box.show_all()
