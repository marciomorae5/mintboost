"""Aba Automação: agendamento de limpeza automática via systemd --user timer."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from ..config import Settings
from ..scheduler import (
    FREQUENCY_LABELS,
    disable_auto_clean,
    enable_auto_clean,
    get_timer_status,
)
from .widgets import make_badge, make_card, make_header, make_section_title


class AutomationView(Gtk.ScrolledWindow):
    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._settings = settings

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        root.set_margin_top(22)
        root.set_margin_bottom(22)
        root.set_margin_start(24)
        root.set_margin_end(24)
        self.add(root)

        root.pack_start(
            make_header(
                "Manutenção Automática",
                "Mantenha o notebook sempre limpo sem precisar lembrar de abrir o aplicativo.",
            ),
            False,
            False,
            0,
        )

        card = make_card()
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        head.pack_start(make_section_title("Agendamento do Usuário (systemd --user)"), True, True, 0)
        self.status_badge = make_badge("Desativado")
        head.pack_end(self.status_badge, False, False, 0)
        card.pack_start(head, False, False, 0)

        desc = Gtk.Label(
            label=(
                "Executa automaticamente em segundo plano com baixa prioridade (Nice=19 / idle I/O) "
                "a limpeza segura de usuário: miniaturas, caches temporários, runtimes Flatpak não usados "
                "e caches de navegadores fechados. Nenhuma senha é solicitada."
            ),
            xalign=0,
        )
        desc.set_line_wrap(True)
        desc.get_style_context().add_class("mintboost-muted")
        card.pack_start(desc, False, False, 0)

        grid = Gtk.Grid()
        grid.set_column_spacing(16)
        grid.set_row_spacing(12)

        lbl_en = Gtk.Label(label="Ativar limpeza automática", xalign=0)
        self.enable_switch = Gtk.Switch()
        self.enable_switch.set_halign(Gtk.Align.START)
        grid.attach(lbl_en, 0, 0, 1, 1)
        grid.attach(self.enable_switch, 1, 0, 1, 1)

        lbl_freq = Gtk.Label(label="Frequência", xalign=0)
        self.freq_combo = Gtk.ComboBoxText()
        for key in ("daily", "weekly", "biweekly"):
            self.freq_combo.append(key, FREQUENCY_LABELS[key])
        self.freq_combo.set_active_id(settings.auto_clean_frequency)
        grid.attach(lbl_freq, 0, 1, 1, 1)
        grid.attach(self.freq_combo, 1, 1, 1, 1)

        lbl_notify = Gtk.Label(label="Mostrar notificação ao concluir", xalign=0)
        self.notify_switch = Gtk.Switch()
        self.notify_switch.set_active(settings.auto_clean_notify)
        self.notify_switch.set_halign(Gtk.Align.START)
        grid.attach(lbl_notify, 0, 2, 1, 1)
        grid.attach(self.notify_switch, 1, 2, 1, 1)

        card.pack_start(grid, False, False, 0)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        btn_save = Gtk.Button(label="Salvar agendamento")
        btn_save.get_style_context().add_class("mintboost-btn-primary")
        btn_save.connect("clicked", lambda *_: self._save())
        btn_row.pack_start(btn_save, False, False, 0)
        card.pack_start(btn_row, False, False, 0)

        self.feedback_lbl = Gtk.Label(label="", xalign=0)
        self.feedback_lbl.set_line_wrap(True)
        self.feedback_lbl.get_style_context().add_class("mintboost-muted")
        card.pack_start(self.feedback_lbl, False, False, 0)
        root.pack_start(card, False, False, 0)

        # Limite de logs do journald
        j_card = make_card()
        j_card.pack_start(make_section_title("Política de Logs do Sistema (journald)"), False, False, 0)
        j_grid = Gtk.Grid()
        j_grid.set_column_spacing(16)
        j_grid.set_row_spacing(10)

        j_grid.attach(Gtk.Label(label="Manter logs dos últimos", xalign=0), 0, 0, 1, 1)
        self.age_combo = Gtk.ComboBoxText()
        for val, text in (("3d", "3 dias"), ("7d", "7 dias"), ("14d", "14 dias"), ("30d", "30 dias")):
            self.age_combo.append(val, text)
        self.age_combo.set_active_id(settings.journal_max_age)
        j_grid.attach(self.age_combo, 1, 0, 1, 1)

        j_grid.attach(Gtk.Label(label="Tamanho máximo de logs", xalign=0), 0, 1, 1, 1)
        self.size_combo = Gtk.ComboBoxText()
        for val in ("50M", "100M", "250M", "500M"):
            self.size_combo.append(val, val.replace("M", " MB"))
        self.size_combo.set_active_id(settings.journal_max_size)
        j_grid.attach(self.size_combo, 1, 1, 1, 1)

        j_card.pack_start(j_grid, False, False, 0)
        btn_j = Gtk.Button(label="Salvar política de logs")
        btn_j.get_style_context().add_class("mintboost-btn-secondary")
        btn_j.set_halign(Gtk.Align.START)
        btn_j.connect("clicked", lambda *_: self._save_journal_policy())
        j_card.pack_start(btn_j, False, False, 0)
        root.pack_start(j_card, False, False, 0)

        self.refresh_status()

    def refresh_status(self) -> None:
        active, text = get_timer_status()
        self.enable_switch.set_active(active)
        self.status_badge.set_text(text)
        ctx = self.status_badge.get_style_context()
        ctx.remove_class("mintboost-badge-mint")
        ctx.remove_class("mintboost-badge-amber")
        ctx.add_class("mintboost-badge-mint" if active else "")

    def _save(self) -> None:
        freq = self.freq_combo.get_active_id() or "weekly"
        enabled = self.enable_switch.get_active()
        self._settings.auto_clean_enabled = enabled
        self._settings.auto_clean_frequency = freq
        self._settings.auto_clean_notify = self.notify_switch.get_active()
        self._settings.save()

        if enabled:
            ok, msg = enable_auto_clean(freq)
        else:
            ok, msg = disable_auto_clean()
        self.feedback_lbl.set_text(("✔ " if ok else "⚠ ") + msg)
        self.refresh_status()

    def _save_journal_policy(self) -> None:
        self._settings.journal_max_age = self.age_combo.get_active_id() or "7d"
        self._settings.journal_max_size = self.size_combo.get_active_id() or "100M"
        self._settings.save()
        self.feedback_lbl.set_text(
            f"✔ Política de logs salva: máx. {self._settings.journal_max_age} / {self._settings.journal_max_size}."
        )
