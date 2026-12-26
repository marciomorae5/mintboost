"""Aba Desempenho: energia do notebook, sysctl (swappiness/vfs), SSD TRIM e atualizações."""

from __future__ import annotations

import threading
from collections.abc import Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from ..config import Settings
from ..metrics import Snapshot, get_available_power_profiles
from ..optimizer import (
    PROFILE_LABELS,
    apply_sysctl_tuning,
    check_apt_updates,
    drop_ram_caches,
    enable_fstrim_timer,
    refresh_and_upgrade_apt,
    run_fstrim_now,
    set_power_profile,
)
from .widgets import LogPanel, make_badge, make_card, make_header, make_section_title


class PerformanceView(Gtk.ScrolledWindow):
    def __init__(
        self,
        settings: Settings,
        on_refresh_metrics: Callable[[], None],
    ) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._settings = settings
        self._on_refresh_metrics = on_refresh_metrics
        self._available_profiles = get_available_power_profiles()
        self._profile_buttons: dict[str, Gtk.Button] = {}

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        root.set_margin_top(22)
        root.set_margin_bottom(22)
        root.set_margin_start(24)
        root.set_margin_end(24)
        self.add(root)

        root.pack_start(
            make_header(
                "Desempenho & Notebook",
                "Ajustes reais de energia, resposta de memória, saúde do SSD e atualizações do Linux Mint.",
            ),
            False,
            False,
            0,
        )

        # Perfil de energia
        power_card = make_card()
        power_card.pack_start(make_section_title("Perfil de Energia"), False, False, 0)
        p_desc = Gtk.Label(
            label="Alterne instantaneamente entre autonomia de bateria e desempenho máximo.",
            xalign=0,
        )
        p_desc.set_line_wrap(True)
        p_desc.get_style_context().add_class("mintboost-muted")
        power_card.pack_start(p_desc, False, False, 0)

        p_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        if self._available_profiles:
            for prof in self._available_profiles:
                btn = Gtk.Button(label=PROFILE_LABELS.get(prof, prof))
                btn.get_style_context().add_class("mintboost-btn-secondary")
                btn.connect("clicked", lambda _w, p=prof: self._change_power_profile(p))
                self._profile_buttons[prof] = btn
                p_row.pack_start(btn, False, False, 0)
        else:
            p_row.pack_start(
                make_badge("powerprofilesctl indisponível neste dispositivo"), False, False, 0
            )
        power_card.pack_start(p_row, False, False, 0)
        root.pack_start(power_card, False, False, 0)

        # Ajuste de memória (sysctl)
        mem_card = make_card()
        mem_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        mem_header.pack_start(
            make_section_title("Ajuste de Fluidez da Memória (Kernel sysctl)"), True, True, 0
        )
        self.zram_badge = make_badge("ZRAM: verificando")
        mem_header.pack_end(self.zram_badge, False, False, 0)
        mem_card.pack_start(mem_header, False, False, 0)

        mem_desc = Gtk.Label(
            label=(
                "Persistido em /etc/sysctl.d/99-mintboost.conf. Para notebooks com 6 GB+ de RAM "
                "sem ZRAM, swappiness=10 e vfs_cache_pressure=50 costumam deixar o sistema mais ágil."
            ),
            xalign=0,
        )
        mem_desc.set_line_wrap(True)
        mem_desc.get_style_context().add_class("mintboost-muted")
        mem_card.pack_start(mem_desc, False, False, 0)

        grid = Gtk.Grid()
        grid.set_column_spacing(16)
        grid.set_row_spacing(10)

        sw_lbl = Gtk.Label(label="vm.swappiness (atual: —)", xalign=0)
        self._sw_lbl = sw_lbl
        self.sw_spin = Gtk.SpinButton.new_with_range(1, 100, 1)
        self.sw_spin.set_value(settings.target_swappiness)
        grid.attach(sw_lbl, 0, 0, 1, 1)
        grid.attach(self.sw_spin, 1, 0, 1, 1)

        vfs_lbl = Gtk.Label(label="vm.vfs_cache_pressure (atual: —)", xalign=0)
        self._vfs_lbl = vfs_lbl
        self.vfs_spin = Gtk.SpinButton.new_with_range(10, 200, 5)
        self.vfs_spin.set_value(settings.target_vfs_cache_pressure)
        grid.attach(vfs_lbl, 0, 1, 1, 1)
        grid.attach(self.vfs_spin, 1, 1, 1, 1)

        mem_card.pack_start(grid, False, False, 0)

        sysctl_btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        btn_preset = Gtk.Button(label="Usar recomendado (10 / 50)")
        btn_preset.get_style_context().add_class("mintboost-btn-secondary")
        btn_preset.connect("clicked", lambda *_: self._set_sysctl_preset(10, 50))
        sysctl_btns.pack_start(btn_preset, False, False, 0)

        btn_default = Gtk.Button(label="Padrão Linux (60 / 100)")
        btn_default.get_style_context().add_class("mintboost-btn-secondary")
        btn_default.connect("clicked", lambda *_: self._set_sysctl_preset(60, 100))
        sysctl_btns.pack_start(btn_default, False, False, 0)

        self.btn_apply_sysctl = Gtk.Button(label="Aplicar ajustes")
        self.btn_apply_sysctl.get_style_context().add_class("mintboost-btn-primary")
        self.btn_apply_sysctl.connect("clicked", lambda *_: self._apply_sysctl())
        sysctl_btns.pack_end(self.btn_apply_sysctl, False, False, 0)
        mem_card.pack_start(sysctl_btns, False, False, 0)
        root.pack_start(mem_card, False, False, 0)

        # SSD TRIM + RAM Cache
        disk_card = make_card()
        disk_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        disk_header.pack_start(make_section_title("SSD TRIM & Memória"), True, True, 0)
        self.trim_badge = make_badge("fstrim.timer: —")
        disk_header.pack_end(self.trim_badge, False, False, 0)
        disk_card.pack_start(disk_header, False, False, 0)

        disk_btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.btn_trim_timer = Gtk.Button(label="Ativar TRIM semanal")
        self.btn_trim_timer.get_style_context().add_class("mintboost-btn-secondary")
        self.btn_trim_timer.connect("clicked", lambda *_: self._run_async("Ativando fstrim.timer...", enable_fstrim_timer))
        disk_btns.pack_start(self.btn_trim_timer, False, False, 0)

        self.btn_trim_now = Gtk.Button(label="Executar TRIM agora")
        self.btn_trim_now.get_style_context().add_class("mintboost-btn-secondary")
        self.btn_trim_now.connect("clicked", lambda *_: self._run_async("Executando TRIM no SSD...", run_fstrim_now))
        disk_btns.pack_start(self.btn_trim_now, False, False, 0)

        self.btn_drop_cache = Gtk.Button(label="Liberar cache da RAM")
        self.btn_drop_cache.get_style_context().add_class("mintboost-btn-secondary")
        self.btn_drop_cache.connect("clicked", lambda *_: self._run_async("Liberando cache de páginas...", drop_ram_caches))
        disk_btns.pack_start(self.btn_drop_cache, False, False, 0)
        disk_card.pack_start(disk_btns, False, False, 0)
        root.pack_start(disk_card, False, False, 0)

        # Atualizações APT
        upd_card = make_card()
        upd_card.pack_start(make_section_title("Atualizações do Sistema (APT)"), False, False, 0)
        self.upd_label = Gtk.Label(
            label="Verifique atualizações já conhecidas ou atualize o sistema com segurança.",
            xalign=0,
        )
        self.upd_label.set_line_wrap(True)
        self.upd_label.get_style_context().add_class("mintboost-muted")
        upd_card.pack_start(self.upd_label, False, False, 0)

        upd_btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.btn_check_upd = Gtk.Button(label="Verificar pendentes")
        self.btn_check_upd.get_style_context().add_class("mintboost-btn-secondary")
        self.btn_check_upd.connect("clicked", lambda *_: self._check_updates())
        upd_btns.pack_start(self.btn_check_upd, False, False, 0)

        self.btn_upgrade = Gtk.Button(label="Atualizar sistema (apt upgrade)")
        self.btn_upgrade.get_style_context().add_class("mintboost-btn-primary")
        self.btn_upgrade.connect("clicked", lambda *_: self._run_async("Atualizando pacotes...", refresh_and_upgrade_apt))
        upd_btns.pack_start(self.btn_upgrade, False, False, 0)
        upd_card.pack_start(upd_btns, False, False, 0)
        root.pack_start(upd_card, False, False, 0)

        # Log de ajustes
        log_card = make_card()
        log_card.pack_start(make_section_title("Saída dos Ajustes"), False, False, 0)
        self.log_panel = LogPanel(height=130)
        log_card.pack_start(self.log_panel, False, False, 0)
        root.pack_start(log_card, False, False, 0)

    def update_snapshot(self, snap: Snapshot) -> None:
        self._sw_lbl.set_text(f"vm.swappiness (atual: {snap.swappiness})")
        self._vfs_lbl.set_text(f"vm.vfs_cache_pressure (atual: {snap.vfs_cache_pressure})")
        self.zram_badge.set_text("ZRAM: ativo" if snap.zram_active else "ZRAM: inativo")
        z_ctx = self.zram_badge.get_style_context()
        z_ctx.remove_class("mintboost-badge-mint")
        if snap.zram_active:
            z_ctx.add_class("mintboost-badge-mint")

        self.trim_badge.set_text(
            "fstrim.timer: ativo" if snap.fstrim_timer_enabled else "fstrim.timer: desativado"
        )
        t_ctx = self.trim_badge.get_style_context()
        t_ctx.remove_class("mintboost-badge-mint")
        t_ctx.remove_class("mintboost-badge-amber")
        t_ctx.add_class("mintboost-badge-mint" if snap.fstrim_timer_enabled else "mintboost-badge-amber")

        for prof, btn in self._profile_buttons.items():
            ctx = btn.get_style_context()
            ctx.remove_class("mintboost-btn-primary")
            ctx.remove_class("mintboost-btn-secondary")
            ctx.add_class(
                "mintboost-btn-primary" if prof == snap.power_profile else "mintboost-btn-secondary"
            )

    def _set_sysctl_preset(self, sw: int, vfs: int) -> None:
        self.sw_spin.set_value(sw)
        self.vfs_spin.set_value(vfs)

    def _change_power_profile(self, profile: str) -> None:
        ok, msg = set_power_profile(profile)
        self.log_panel.append(("✔ " if ok else "✖ ") + msg)
        self._on_refresh_metrics()

    def _apply_sysctl(self) -> None:
        sw = int(self.sw_spin.get_value())
        vfs = int(self.vfs_spin.get_value())
        self._settings.target_swappiness = sw
        self._settings.target_vfs_cache_pressure = vfs
        self._settings.save()
        self._run_async(
            f"Aplicando swappiness={sw}, vfs_cache_pressure={vfs}...",
            lambda log_cb: apply_sysctl_tuning(sw, vfs, log_cb=log_cb),
        )

    def _check_updates(self) -> None:
        self.upd_label.set_text("Verificando cache local de pacotes...")

        def worker() -> None:
            count, pkgs, err = check_apt_updates()

            def done() -> bool:
                if err:
                    self.upd_label.set_text(f"Erro ao verificar: {err}")
                elif count == 0:
                    self.upd_label.set_text(
                        "Nenhum pacote pendente no cache local. Use 'Atualizar sistema' para sincronizar."
                    )
                else:
                    preview = ", ".join(pkgs[:6])
                    more = f" (+{count - 6})" if count > 6 else ""
                    self.upd_label.set_text(f"{count} atualização(ões) pendente(s): {preview}{more}")
                return False

            GLib.idle_add(done)

        threading.Thread(target=worker, daemon=True).start()

    def _run_async(
        self,
        status: str,
        fn: Callable[[Callable[[str], None]], tuple[bool, str]],
    ) -> None:
        self.log_panel.set_progress(0.25, status)
        self.log_panel.append(f"• {status}")

        def worker() -> None:
            ok, msg = fn(self.log_panel.append)

            def done() -> bool:
                self.log_panel.set_progress(1.0 if ok else 0.0, msg)
                self.log_panel.append(("✔ " if ok else "✖ ") + msg)
                self._on_refresh_metrics()
                return False

            GLib.idle_add(done)

        threading.Thread(target=worker, daemon=True).start()
