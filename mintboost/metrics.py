"""Coleta de métricas reais do sistema (zero dependências externas)."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class BatteryInfo:
    present: bool = False
    percent: int = 0
    status: str = ""  # Charging, Discharging, Full, Not charging
    health_percent: int | None = None
    power_watts: float | None = None
    ac_online: bool | None = None


@dataclass
class SystemInfo:
    os_name: str = "Linux Mint"
    kernel: str = ""
    desktop: str = ""
    hostname: str = ""
    cpu_model: str = ""
    cpu_cores: int = 1
    uptime_seconds: int = 0
    is_ssd: bool = False
    power_profile: str = ""


@dataclass
class Snapshot:
    cpu_percent: float = 0.0
    mem_total: int = 0
    mem_used: int = 0
    mem_available: int = 0
    mem_cached: int = 0
    mem_percent: float = 0.0
    swap_total: int = 0
    swap_used: int = 0
    swap_percent: float = 0.0
    disk_total: int = 0
    disk_used: int = 0
    disk_free: int = 0
    disk_percent: float = 0.0
    load_avg: tuple[float, float, float] = (0.0, 0.0, 0.0)
    cpu_temp_c: float | None = None
    battery: BatteryInfo = field(default_factory=BatteryInfo)
    swappiness: int = 60
    vfs_cache_pressure: int = 100
    zram_active: bool = False
    fstrim_timer_enabled: bool = False
    power_profile: str = ""


class CpuSampler:
    """Calcula uso de CPU real a partir do delta entre leituras de /proc/stat."""

    def __init__(self) -> None:
        self._prev_idle = 0
        self._prev_total = 0
        self._read()

    @staticmethod
    def _read() -> tuple[int, int]:
        try:
            with open("/proc/stat", "r", encoding="utf-8") as fh:
                line = fh.readline()
            parts = line.split()
            if len(parts) < 5 or parts[0] != "cpu":
                return 0, 0
            vals = [int(x) for x in parts[1:]]
            idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
            total = sum(vals)
            return idle, total
        except (OSError, ValueError):
            return 0, 0

    def sample(self) -> float:
        idle, total = self._read()
        delta_idle = idle - self._prev_idle
        delta_total = total - self._prev_total
        self._prev_idle = idle
        self._prev_total = total
        if delta_total <= 0:
            return 0.0
        usage = (1.0 - (delta_idle / delta_total)) * 100.0
        return round(max(0.0, min(100.0, usage)), 1)


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _read_int(path: Path, default: int = 0) -> int:
    raw = _read_text(path)
    try:
        return int(raw)
    except ValueError:
        return default


def get_os_name() -> str:
    os_release = Path("/etc/os-release")
    if os_release.exists():
        data: dict[str, str] = {}
        for line in _read_text(os_release).splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                data[k] = v.strip().strip('"')
        pretty = data.get("PRETTY_NAME") or data.get("NAME")
        if pretty:
            return pretty
    return "Linux Mint"


def get_cpu_model() -> str:
    try:
        with open("/proc/cpuinfo", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "Processador Desconhecido"


def get_uptime_seconds() -> int:
    raw = _read_text(Path("/proc/uptime"))
    if not raw:
        return 0
    try:
        return int(float(raw.split()[0]))
    except (ValueError, IndexError):
        return 0


def format_uptime(seconds: int) -> str:
    days, rem = divmod(max(0, seconds), 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    parts: list[str] = []
    if days > 0:
        parts.append(f"{days}d")
    if hours > 0 or days > 0:
        parts.append(f"{hours}h")
    parts.append(f"{minutes}min")
    return " ".join(parts)


def detect_ssd() -> bool:
    """Detecta se o disco principal é SSD/NVMe."""
    block_dir = Path("/sys/block")
    if not block_dir.exists():
        return False
    for dev in block_dir.iterdir():
        name = dev.name
        if name.startswith(("loop", "ram", "zram", "sr")):
            continue
        rot = _read_text(dev / "queue" / "rotational")
        if rot == "0":
            return True
    return False


def get_power_profile() -> str:
    if not shutil.which("powerprofilesctl"):
        return ""
    try:
        res = subprocess.run(
            ["powerprofilesctl", "get"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if res.returncode == 0:
            return res.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return ""


def get_available_power_profiles() -> list[str]:
    if not shutil.which("powerprofilesctl"):
        return []
    try:
        res = subprocess.run(
            ["powerprofilesctl", "list"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if res.returncode != 0:
            return []
        profiles: list[str] = []
        for line in res.stdout.splitlines():
            clean = line.strip().lstrip("*").strip()
            if clean.endswith(":") and " " not in clean:
                profiles.append(clean[:-1])
        return profiles
    except (OSError, subprocess.SubprocessError):
        return []


def is_fstrim_timer_enabled() -> bool:
    if not shutil.which("systemctl"):
        return False
    try:
        res = subprocess.run(
            ["systemctl", "is-enabled", "fstrim.timer"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        return res.returncode == 0 and "enabled" in res.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return False


def is_zram_active() -> bool:
    swaps = _read_text(Path("/proc/swaps"))
    return "zram" in swaps.lower()


def get_cpu_temp_c() -> float | None:
    """Lê temperatura de CPU a partir de hwmon ou thermal_zone."""
    temps: list[float] = []
    hwmon = Path("/sys/class/hwmon")
    if hwmon.exists():
        for chip in hwmon.iterdir():
            name = _read_text(chip / "name").lower()
            if name in ("coretemp", "k10temp", "zenpower", "acpitz", "cpu_thermal", "x86_pkg_temp"):
                for inp in chip.glob("temp*_input"):
                    val = _read_int(inp, -1)
                    if 0 < val < 130000:
                        temps.append(val / 1000.0)
    if not temps:
        tz = Path("/sys/class/thermal")
        if tz.exists():
            for zone in tz.glob("thermal_zone*"):
                ztype = _read_text(zone / "type").lower()
                if any(k in ztype for k in ("x86_pkg", "cpu", "acpitz", "soc", "tctl")):
                    val = _read_int(zone / "temp", -1)
                    if 0 < val < 130000:
                        temps.append(val / 1000.0)
    if not temps:
        return None
    return round(max(temps), 1)


def get_battery_info() -> BatteryInfo:
    info = BatteryInfo()
    ps_dir = Path("/sys/class/power_supply")
    if not ps_dir.exists():
        return info

    for item in ps_dir.iterdir():
        ptype = _read_text(item / "type").lower()
        if ptype == "mains" and info.ac_online is None:
            online = _read_text(item / "online")
            if online in ("0", "1"):
                info.ac_online = online == "1"
        elif ptype == "battery" and not info.present:
            info.present = True
            info.percent = max(0, min(100, _read_int(item / "capacity", 0)))
            info.status = _read_text(item / "status")

            full = _read_int(item / "energy_full", 0) or _read_int(item / "charge_full", 0)
            design = _read_int(item / "energy_full_design", 0) or _read_int(item / "charge_full_design", 0)
            if full > 0 and design > 0:
                info.health_percent = max(0, min(100, round((full / design) * 100)))

            power_uw = _read_int(item / "power_now", 0)
            if power_uw > 0:
                info.power_watts = round(power_uw / 1_000_000.0, 1)
            else:
                curr_ua = _read_int(item / "current_now", 0)
                volt_uv = _read_int(item / "voltage_now", 0)
                if curr_ua > 0 and volt_uv > 0:
                    info.power_watts = round((curr_ua * volt_uv) / 1_000_000_000_000.0, 1)
    return info


def get_memory_info() -> tuple[int, int, int, int, int, int]:
    """Retorna (mem_total, mem_used, mem_avail, mem_cached, swap_total, swap_used) em bytes."""
    values: dict[str, int] = {}
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as fh:
            for line in fh:
                parts = line.split()
                if len(parts) >= 2:
                    key = parts[0].rstrip(":")
                    values[key] = int(parts[1]) * 1024
    except (OSError, ValueError):
        return 0, 0, 0, 0, 0, 0

    mem_total = values.get("MemTotal", 0)
    mem_avail = values.get("MemAvailable", values.get("MemFree", 0))
    mem_used = max(0, mem_total - mem_avail)
    mem_cached = values.get("Cached", 0) + values.get("Buffers", 0) + values.get("SReclaimable", 0)
    swap_total = values.get("SwapTotal", 0)
    swap_free = values.get("SwapFree", 0)
    swap_used = max(0, swap_total - swap_free)
    return mem_total, mem_used, mem_avail, mem_cached, swap_total, swap_used


def get_system_info() -> SystemInfo:
    desktop = (
        os.environ.get("XDG_CURRENT_DESKTOP")
        or os.environ.get("DESKTOP_SESSION")
        or "Linux"
    )
    return SystemInfo(
        os_name=get_os_name(),
        kernel=platform.release(),
        desktop=desktop,
        hostname=platform.node(),
        cpu_model=get_cpu_model(),
        cpu_cores=os.cpu_count() or 1,
        uptime_seconds=get_uptime_seconds(),
        is_ssd=detect_ssd(),
        power_profile=get_power_profile(),
    )


def take_snapshot(cpu_sampler: CpuSampler | None = None) -> Snapshot:
    cpu_pct = cpu_sampler.sample() if cpu_sampler else 0.0
    if cpu_sampler is None:
        s = CpuSampler()
        time.sleep(0.1)
        cpu_pct = s.sample()

    mem_total, mem_used, mem_avail, mem_cached, swap_total, swap_used = get_memory_info()
    mem_pct = round((mem_used / mem_total) * 100.0, 1) if mem_total > 0 else 0.0
    swap_pct = round((swap_used / swap_total) * 100.0, 1) if swap_total > 0 else 0.0

    try:
        du = shutil.disk_usage("/")
        disk_total, disk_used, disk_free = du.total, du.used, du.free
        disk_pct = round((disk_used / disk_total) * 100.0, 1) if disk_total > 0 else 0.0
    except OSError:
        disk_total = disk_used = disk_free = 0
        disk_pct = 0.0

    try:
        load_avg = os.getloadavg()
    except OSError:
        load_avg = (0.0, 0.0, 0.0)

    return Snapshot(
        cpu_percent=cpu_pct,
        mem_total=mem_total,
        mem_used=mem_used,
        mem_available=mem_avail,
        mem_cached=mem_cached,
        mem_percent=mem_pct,
        swap_total=swap_total,
        swap_used=swap_used,
        swap_percent=swap_pct,
        disk_total=disk_total,
        disk_used=disk_used,
        disk_free=disk_free,
        disk_percent=disk_pct,
        load_avg=(round(load_avg[0], 2), round(load_avg[1], 2), round(load_avg[2], 2)),
        cpu_temp_c=get_cpu_temp_c(),
        battery=get_battery_info(),
        swappiness=_read_int(Path("/proc/sys/vm/swappiness"), 60),
        vfs_cache_pressure=_read_int(Path("/proc/sys/vm/vfs_cache_pressure"), 100),
        zram_active=is_zram_active(),
        fstrim_timer_enabled=is_fstrim_timer_enabled(),
        power_profile=get_power_profile(),
    )


def compute_health_score(
    snap: Snapshot,
    reclaimable_bytes: int = 0,
    orphan_count: int = 0,
    rc_count: int = 0,
    is_ssd: bool = False,
) -> tuple[int, str, list[str]]:
    """Calcula pontuação de saúde do notebook (0-100) com dicas práticas."""
    score = 100
    tips: list[str] = []

    if snap.disk_percent >= 90:
        score -= 25
        tips.append("Disco acima de 90% de uso — execute uma limpeza imediatamente.")
    elif snap.disk_percent >= 80:
        score -= 12
        tips.append("Disco acima de 80% de uso — liberar espaço ajuda na fluidez.")

    if snap.mem_percent >= 85:
        score -= 15
        tips.append("Uso de RAM elevado — feche abas/apps em segundo plano.")
    elif snap.mem_percent >= 70:
        score -= 5

    mb_reclaim = reclaimable_bytes / (1024 * 1024)
    if mb_reclaim >= 1500:
        score -= 18
        tips.append("Há mais de 1,5 GB de arquivos temporários/cache para limpar.")
    elif mb_reclaim >= 500:
        score -= 10
        tips.append("Há mais de 500 MB de cache acumulando no sistema.")
    elif mb_reclaim >= 150:
        score -= 4

    if orphan_count > 0:
        score -= min(10, 3 + orphan_count // 3)
        tips.append(f"{orphan_count} pacote(s) órfão(s) podem ser removidos com segurança.")

    if rc_count > 0:
        score -= min(6, 2 + rc_count // 2)
        tips.append(f"{rc_count} resíduo(s) de configuração de pacotes antigos.")

    if is_ssd and not snap.fstrim_timer_enabled:
        score -= 8
        tips.append("SSD detectado sem fstrim.timer ativo — habilite para manter a velocidade.")

    if snap.mem_total >= 6 * 1024**3 and snap.swappiness > 20 and not snap.zram_active:
        score -= 6
        tips.append(f"Swappiness está em {snap.swappiness} — ajustar para 10 melhora a resposta.")

    if snap.vfs_cache_pressure > 75:
        score -= 3
        tips.append("Ajustar vfs_cache_pressure para 50 acelera a navegação em arquivos.")

    score = max(0, min(100, score))
    if score >= 88:
        label = "Excelente"
    elif score >= 70:
        label = "Bom"
    elif score >= 50:
        label = "Atenção"
    else:
        label = "Precisa de limpeza"

    if not tips:
        tips.append("Seu notebook está limpo, leve e bem configurado!")

    return score, label, tips
