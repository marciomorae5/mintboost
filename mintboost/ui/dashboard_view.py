"""Aba Visão Geral (Dashboard) com gauges ao vivo, saúde do sistema e ação 1-clique."""

from __future__ import annotations

from collections.abc import Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from ..config import format_bytes
from ..metrics import Snapshot, SystemInfo, compute_health_score, format_uptime
from ..optimizer import PROFILE_LABELS
from ..scanner import ScanReport
from .widgets import RingGauge, make_badge, make_card, make_header, make_section_title


class DashboardView(Gtk.ScrolledWindow):
    def __init__(
        self,
        sys_info: SystemInfo,
        on_scan: Callable[[], None],
        on_optimize: Callable[[bool], None],
    ) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._sys_info = sys_info

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        root.set_margin_top(22)
        root.set_margin_bottom(22)
        root.set_margin_start(24)
        root.set_margin_end(24)
        self.add(root)

        root.pack_start(
            make_header(
                "Visão Geral",
                f"{sys_info.os_name} • Kernel {sys_info.kernel} • {sys_info.desktop}",
            ),
            False,
            False,
            0,
        )

        # Hero Card: Pontuação de Saúde + Ação Rápida
        hero = make_card("mintboost-hero-card")
        hero_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=20)

        self.health_gauge = RingGauge("Saúde", size=128, line_width=10.0, invert_colors=True)
        hero_row.pack_start(self.health_gauge, False, False, 0)

        hero_info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        hero_info.set_valign(Gtk.Align.CENTER)

        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.health_title = Gtk.Label(label="Analisando o notebook...", xalign=0)
        self.health_title.get_style_context().add_class("mintboost-health-score")
        title_row.pack_start(self.health_title, False, False, 0)
        self.health_badge = make_badge("Aguardando", "mint")
        self.health_badge.set_valign(Gtk.Align.CENTER)
        title_row.pack_start(self.health_badge, False, False, 0)
        hero_info.pack_start(title_row, False, False, 0)

        self.reclaim_label = Gtk.Label(
            label="Clique em Analisar para calcular espaço recuperável e diagnósticos.",
            xalign=0,
        )
        self.reclaim_label.set_line_wrap(True)
        self.reclaim_label.get_style_context().add_class("mintboost-page-subtitle")
        hero_info.pack_start(self.reclaim_label, False, False, 0)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        btn_row.set_margin_top(6)

        self.btn_optimize = Gtk.Button(label="⚡ Otimização Completa")
        self.btn_optimize.get_style_context().add_class("mintboost-btn-primary")
        self.btn_optimize.connect("clicked", lambda *_: on_optimize(False))
        btn_row.pack_start(self.btn_optimize, False, False, 0)

        self.btn_dryrun = Gtk.Button(label="Simular (Dry-Run)")
        self.btn_dryrun.get_style_context().add_class("mintboost-btn-secondary")
        self.btn_dryrun.connect("clicked", lambda *_: on_optimize(True))
        btn_row.pack_start(self.btn_dryrun, False, False, 0)

        self.btn_scan = Gtk.Button(label="↻ Analisar novamente")
        self.btn_scan.get_style_context().add_class("mintboost-btn-secondary")
        self.btn_scan.connect("clicked", lambda *_: on_scan())
        btn_row.pack_start(self.btn_scan, False, False, 0)

        hero_info.pack_start(btn_row, False, False, 0)
        hero_row.pack_start(hero_info, True, True, 0)
        hero.pack_start(hero_row, False, False, 0)
        root.pack_start(hero, False, False, 0)

        # Linha de Gauges em tempo real
        gauges_card = make_card()
        gauges_card.pack_start(make_section_title("Monitoramento em Tempo Real"), False, False, 0)
        gauges_grid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        gauges_grid.set_homogeneous(True)

        self.cpu_gauge = RingGauge("CPU", size=112)
        self.ram_gauge = RingGauge("Memória RAM", size=112)
        self.disk_gauge = RingGauge("Disco /", size=112)
        self.swap_gauge = RingGauge("Swap", size=112)

        for g in (self.cpu_gauge, self.ram_gauge, self.disk_gauge, self.swap_gauge):
            gauges_grid.pack_start(g, True, True, 0)

        gauges_card.pack_start(gauges_grid, False, False, 0)
        root.pack_start(gauges_card, False, False, 0)

        # Cards de hardware / notebook + recomendações
        bottom_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        bottom_row.set_homogeneous(True)

        hw_card = make_card()
        hw_card.pack_start(make_section_title("Status do Notebook"), False, False, 0)
        hw_grid = Gtk.Grid()
        hw_grid.set_column_spacing(12)
        hw_grid.set_row_spacing(8)

        self._hw_values: dict[str, Gtk.Label] = {}
        fields = [
            ("cpu_model", "Processador"),
            ("temp", "Temperatura CPU"),
            ("battery", "Bateria"),
            ("power", "Perfil de energia"),
            ("disk_type", "Armazenamento"),
            ("uptime", "Tempo ligado"),
            ("load", "Carga média"),
            ("freed_total", "Total já liberado"),
        ]
        for idx, (key, title) in enumerate(fields):
            k_lbl = Gtk.Label(label=title, xalign=0)
            k_lbl.get_style_context().add_class("mintboost-muted")
            v_lbl = Gtk.Label(label="—", xalign=0)
            v_lbl.set_ellipsize(3)  # END
            hw_grid.attach(k_lbl, 0, idx, 1, 1)
            hw_grid.attach(v_lbl, 1, idx, 1, 1)
            self._hw_values[key] = v_lbl
        self._hw_values["cpu_model"].set_text(
            f"{sys_info.cpu_model} ({sys_info.cpu_cores} núcleos)"
        )
        self._hw_values["disk_type"].set_text("SSD / NVMe" if sys_info.is_ssd else "HDD / Outro")
        hw_card.pack_start(hw_grid, False, False, 0)
        bottom_row.pack_start(hw_card, True, True, 0)

        tips_card = make_card()
        tips_card.pack_start(make_section_title("Recomendações Inteligentes"), False, False, 0)
        self.tips_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        placeholder = Gtk.Label(label="Aguardando análise do sistema...", xalign=0)
        placeholder.get_style_context().add_class("mintboost-muted")
        self.tips_box.pack_start(placeholder, False, False, 0)
        tips_card.pack_start(self.tips_box, False, False, 0)
        bottom_row.pack_start(tips_card, True, True, 0)

        root.pack_start(bottom_row, False, False, 0)

        self._last_snap: Snapshot | None = None
        self._last_report: ScanReport | None = None

    def set_busy(self, busy: bool) -> None:
        self.btn_optimize.set_sensitive(not busy)
        self.btn_dryrun.set_sensitive(not busy)
        self.btn_scan.set_sensitive(not busy)

    def update_metrics(self, snap: Snapshot, uptime_secs: int, total_freed: int) -> None:
        self._last_snap = snap
        self.cpu_gauge.update(snap.cpu_percent, f"{snap.cpu_percent:.0f}%", "uso")
        self.ram_gauge.update(
            snap.mem_percent,
            f"{snap.mem_percent:.0f}%",
            f"{format_bytes(snap.mem_used)} / {format_bytes(snap.mem_total)}",
        )
        self.disk_gauge.update(
            snap.disk_percent,
            f"{snap.disk_percent:.0f}%",
            f"livre: {format_bytes(snap.disk_free)}",
        )
        if snap.swap_total > 0:
            self.swap_gauge.update(
                snap.swap_percent,
                f"{snap.swap_percent:.0f}%",
                format_bytes(snap.swap_used),
            )
        else:
            self.swap_gauge.update(0, "N/A", "sem swap")

        self._hw_values["temp"].set_text(
            f"{snap.cpu_temp_c:.1f} °C" if snap.cpu_temp_c is not None else "Indisponível"
        )
        if snap.battery.present:
            status_map = {
                "Charging": "Carregando",
                "Discharging": "Na bateria",
                "Full": "Completa",
                "Not charging": "Conectada",
            }
            st = status_map.get(snap.battery.status, snap.battery.status)
            health = f" • saúde {snap.battery.health_percent}%" if snap.battery.health_percent else ""
            self._hw_values["battery"].set_text(f"{snap.battery.percent}% ({st}){health}")
        else:
            self._hw_values["battery"].set_text("Energia elétrica / Desktop")

        self._hw_values["power"].set_text(
            PROFILE_LABELS.get(snap.power_profile, snap.power_profile or "Não disponível")
        )
        self._hw_values["uptime"].set_text(format_uptime(uptime_secs))
        self._hw_values["load"].set_text(
            f"{snap.load_avg[0]:.2f} / {snap.load_avg[1]:.2f} / {snap.load_avg[2]:.2f}"
        )
        self._hw_values["freed_total"].set_text(format_bytes(total_freed))
        self._refresh_health()

    def update_scan(self, report: ScanReport) -> None:
        self._last_report = report
        reclaim = format_bytes(report.total_reclaimable_bytes)
        orphans = len(report.orphan_packages)
        rc = len(report.rc_packages)
        extra: list[str] = []
        if orphans:
            extra.append(f"{orphans} órfão(s)")
        if rc:
            extra.append(f"{rc} resíduo(s) dpkg")
        extra_str = (" • " + ", ".join(extra)) if extra else ""
        self.reclaim_label.set_text(
            f"Espaço estimado recuperável: {reclaim}{extra_str}"
        )
        self._refresh_health()

    def _refresh_health(self) -> None:
        if not self._last_snap:
            return
        reclaim = self._last_report.total_reclaimable_bytes if self._last_report else 0
        orphans = len(self._last_report.orphan_packages) if self._last_report else 0
        rc = len(self._last_report.rc_packages) if self._last_report else 0
        score, label, tips = compute_health_score(
            self._last_snap,
            reclaimable_bytes=reclaim,
            orphan_count=orphans,
            rc_count=rc,
            is_ssd=self._sys_info.is_ssd,
        )
        self.health_gauge.update(score, str(score), "/ 100")
        self.health_title.set_text(label)

        ctx = self.health_badge.get_style_context()
        for cls in ("mintboost-badge-mint", "mintboost-badge-amber", "mintboost-badge-red"):
            ctx.remove_class(cls)
        if score >= 80:
            ctx.add_class("mintboost-badge-mint")
            self.health_badge.set_text("Fluido")
        elif score >= 55:
            ctx.add_class("mintboost-badge-amber")
            self.health_badge.set_text("Otimizável")
        else:
            ctx.add_class("mintboost-badge-red")
            self.health_badge.set_text("Ação sugerida")

        for child in self.tips_box.get_children():
            self.tips_box.remove(child)
        for tip in tips[:6]:
            row = Gtk.Label(label=f"• {tip}", xalign=0)
            row.set_line_wrap(True)
            row.get_style_context().add_class("mintboost-tip-row")
            self.tips_box.pack_start(row, False, False, 0)
        self.tips_box.show_all()
