"""Componentes reutilizáveis de interface (gauges Cairo, cards, badges, log)."""

from __future__ import annotations

import math

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402


class RingGauge(Gtk.DrawingArea):
    """Medidor circular vetorial desenhado em Cairo com suporte automático a tema."""

    def __init__(
        self,
        title: str,
        size: int = 122,
        line_width: float = 9.0,
        invert_colors: bool = False,
    ) -> None:
        super().__init__()
        self.title = title
        self.value = 0.0  # 0..100
        self.center_text = "0%"
        self.sub_text = ""
        self.line_width = line_width
        self.invert_colors = invert_colors
        self.set_size_request(size, size + 24)
        self.connect("draw", self._on_draw)

    def update(self, value: float, center_text: str, sub_text: str = "") -> None:
        self.value = max(0.0, min(100.0, float(value)))
        self.center_text = center_text
        self.sub_text = sub_text
        self.queue_draw()

    def _pick_color(self) -> tuple[float, float, float]:
        if self.invert_colors:
            # Pontuação de saúde: alto = verde
            if self.value >= 80:
                return (0.184, 0.620, 0.400)  # mint
            if self.value >= 55:
                return (0.878, 0.580, 0.118)  # amber
            return (0.840, 0.282, 0.247)  # red
        # Uso de recurso: baixo = verde
        if self.value >= 85:
            return (0.840, 0.282, 0.247)
        if self.value >= 70:
            return (0.878, 0.580, 0.118)
        return (0.184, 0.620, 0.400)

    def _on_draw(self, _widget: Gtk.Widget, cr) -> bool:
        alloc = self.get_allocation()
        w, h = alloc.width, alloc.height
        label_area = 22
        cx = w / 2.0
        cy = (h - label_area) / 2.0
        radius = max(12.0, min(w, h - label_area) / 2.0 - self.line_width)

        ctx = self.get_style_context()
        fg = ctx.get_color(Gtk.StateFlags.NORMAL)

        # Trilha de fundo
        cr.set_line_width(self.line_width)
        cr.set_line_cap(1)  # CAIRO_LINE_CAP_ROUND
        cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.12)
        cr.arc(cx, cy, radius, 0, 2 * math.pi)
        cr.stroke()

        # Arco de progresso
        r, g, b = self._pick_color()
        start_angle = -math.pi / 2.0
        sweep = (self.value / 100.0) * 2 * math.pi
        if sweep > 0.01:
            cr.set_source_rgba(r, g, b, 1.0)
            cr.arc(cx, cy, radius, start_angle, start_angle + sweep)
            cr.stroke()

        # Texto central
        cr.select_font_face("Sans", 0, 1)  # bold
        font_sz = max(14.0, radius * 0.42)
        cr.set_font_size(font_sz)
        cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.94)
        ext = cr.text_extents(self.center_text)
        y_off = -2 if self.sub_text else 0
        cr.move_to(cx - ext.width / 2 - ext.x_bearing, cy + ext.height / 2 + y_off)
        cr.show_text(self.center_text)

        # Subtexto dentro do anel
        if self.sub_text:
            cr.select_font_face("Sans", 0, 0)
            cr.set_font_size(max(9.5, radius * 0.22))
            cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.62)
            sext = cr.text_extents(self.sub_text)
            cr.move_to(cx - sext.width / 2 - sext.x_bearing, cy + ext.height / 2 + 14)
            cr.show_text(self.sub_text)

        # Título abaixo
        if self.title:
            cr.select_font_face("Sans", 0, 1)
            cr.set_font_size(12.0)
            cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.85)
            text = cr.text_extents(self.title)
            cr.move_to(cx - text.width / 2 - text.x_bearing, h - 5)
            cr.show_text(self.title)

        return False


def make_card(css_class: str = "mintboost-card") -> Gtk.Box:
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    box.get_style_context().add_class(css_class)
    return box


def make_header(title: str, subtitle: str) -> Gtk.Box:
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
    lbl = Gtk.Label(label=title, xalign=0)
    lbl.get_style_context().add_class("mintboost-page-title")
    sub = Gtk.Label(label=subtitle, xalign=0)
    sub.set_line_wrap(True)
    sub.get_style_context().add_class("mintboost-page-subtitle")
    box.pack_start(lbl, False, False, 0)
    box.pack_start(sub, False, False, 0)
    return box


def make_badge(text: str, variant: str = "") -> Gtk.Label:
    lbl = Gtk.Label(label=text)
    ctx = lbl.get_style_context()
    ctx.add_class("mintboost-badge")
    if variant:
        ctx.add_class(f"mintboost-badge-{variant}")
    return lbl


def make_section_title(text: str) -> Gtk.Label:
    lbl = Gtk.Label(label=text, xalign=0)
    lbl.get_style_context().add_class("mintboost-section-title")
    return lbl


class LogPanel(Gtk.Box):
    """Painel de saída em tempo real com barra de progresso e rolagem automática."""

    def __init__(self, height: int = 160) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.status_label = Gtk.Label(label="Pronto para executar.", xalign=0)
        self.status_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.status_label.get_style_context().add_class("mintboost-muted")
        header.pack_start(self.status_label, True, True, 0)

        clear_btn = Gtk.Button(label="Limpar log")
        clear_btn.get_style_context().add_class("mintboost-btn-secondary")
        clear_btn.connect("clicked", lambda *_: self.clear())
        header.pack_end(clear_btn, False, False, 0)
        self.pack_start(header, False, False, 0)

        self.progress = Gtk.ProgressBar()
        self.progress.get_style_context().add_class("mintboost-progress")
        self.progress.set_fraction(0.0)
        self.pack_start(self.progress, False, False, 0)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_size_request(-1, height)
        scrolled.get_style_context().add_class("mintboost-log-frame")

        self.text_view = Gtk.TextView()
        self.text_view.set_editable(False)
        self.text_view.set_cursor_visible(False)
        self.text_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.text_view.set_left_margin(10)
        self.text_view.set_right_margin(10)
        self.text_view.set_top_margin(8)
        self.text_view.set_bottom_margin(8)
        self.text_view.get_style_context().add_class("mintboost-log-view")
        self.buffer = self.text_view.get_buffer()

        scrolled.add(self.text_view)
        self.pack_start(scrolled, True, True, 0)

    def clear(self) -> None:
        self.buffer.set_text("")
        self.progress.set_fraction(0.0)
        self.status_label.set_text("Pronto para executar.")

    def set_progress(self, fraction: float, status: str = "") -> None:
        def _apply() -> bool:
            self.progress.set_fraction(max(0.0, min(1.0, fraction)))
            if status:
                self.status_label.set_text(status)
            return False

        GLib.idle_add(_apply)

    def append(self, message: str) -> None:
        def _apply() -> bool:
            end_iter = self.buffer.get_end_iter()
            self.buffer.insert(end_iter, message + "\n")
            mark = self.buffer.create_mark(None, self.buffer.get_end_iter(), False)
            self.text_view.scroll_to_mark(mark, 0.0, True, 0.0, 1.0)
            self.buffer.delete_mark(mark)
            return False

        GLib.idle_add(_apply)
