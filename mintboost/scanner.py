"""Varredura segura de caches, temporários, pacotes e logs recuperáveis."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from .config import HOME

SEVEN_DAYS_SECONDS = 7 * 24 * 3600

# Subpastas de ~/.cache seguras para limpar (nunca inclui sessões/senhas/chaves)
SAFE_USER_CACHE_DIRS = (
    "fontconfig",
    "gstreamer-1.0",
    "mesa_shader_cache",
    "mesa_shader_cache_db",
    "nvidia",
    "pip",
    "tracker",
    "tracker3",
    "vlc",
    "rhythmbox",
    "mintinstall",
    "evolution/cache",
)

# Caches de disco de navegadores (APENAS cache — nunca cookies/senhas/histórico)
BROWSER_PROFILES = {
    "google-chrome": {
        "label": "Google Chrome",
        "procs": ("chrome", "google-chrome"),
        "cache_dirs": (
            HOME / ".cache" / "google-chrome",
        ),
    },
    "chromium": {
        "label": "Chromium",
        "procs": ("chromium", "chromium-browser"),
        "cache_dirs": (
            HOME / ".cache" / "chromium",
        ),
    },
    "brave": {
        "label": "Brave",
        "procs": ("brave", "brave-browser"),
        "cache_dirs": (
            HOME / ".cache" / "BraveSoftware" / "Brave-Browser",
        ),
    },
    "firefox": {
        "label": "Firefox",
        "procs": ("firefox", "firefox-esr"),
        "cache_dirs": (
            HOME / ".cache" / "mozilla" / "firefox",
        ),
    },
    "edge": {
        "label": "Microsoft Edge",
        "procs": ("msedge", "microsoft-edge"),
        "cache_dirs": (
            HOME / ".cache" / "microsoft-edge",
        ),
    },
}


@dataclass
class CleanItem:
    item_id: str
    title: str
    description: str
    category: str  # "usuario" | "sistema" | "desempenho"
    requires_root: bool
    estimated_bytes: int = 0
    count: int = 0
    details: list[str] = field(default_factory=list)
    warning: str = ""
    safe_default: bool = True
    available: bool = True


@dataclass
class ScanReport:
    items: list[CleanItem] = field(default_factory=list)
    orphan_packages: list[str] = field(default_factory=list)
    rc_packages: list[str] = field(default_factory=list)
    installed_kernels: list[str] = field(default_factory=list)
    running_browsers: list[str] = field(default_factory=list)
    total_reclaimable_bytes: int = 0


def dir_size(path: Path) -> tuple[int, int]:
    """Retorna (total_bytes, file_count) de um diretório sem seguir symlinks."""
    if not path.exists():
        return 0, 0
    total = 0
    count = 0
    if path.is_file() and not path.is_symlink():
        try:
            return path.stat().st_size, 1
        except OSError:
            return 0, 0
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                            count += 1
                        elif entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                    except OSError:
                        continue
        except OSError:
            continue
    return total, count


def get_running_browsers() -> list[str]:
    """Detecta navegadores em execução olhando /proc."""
    running: set[str] = set()
    proc_dir = Path("/proc")
    if not proc_dir.exists():
        return []
    for pid_dir in proc_dir.iterdir():
        if not pid_dir.name.isdigit():
            continue
        try:
            comm = (pid_dir / "comm").read_text(encoding="utf-8").strip().lower()
        except OSError:
            continue
        for key, info in BROWSER_PROFILES.items():
            if any(comm == p or comm.startswith(p) for p in info["procs"]):
                running.add(key)
    return sorted(running)


def get_journal_usage_bytes() -> int:
    if not shutil.which("journalctl"):
        return 0
    try:
        res = subprocess.run(
            ["journalctl", "--disk-usage"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        out = res.stdout + res.stderr
        match = re.search(r"([\d.,]+)\s*([KMGTP]?)(?:i?B)?\s", out + " ")
        if not match:
            return 0
        num = float(match.group(1).replace(",", "."))
        unit = match.group(2).upper()
        mult = {"": 1, "K": 1024, "M": 1024**2, "G": 1024**3, "T": 1024**4}.get(unit, 1)
        return int(num * mult)
    except (OSError, subprocess.SubprocessError, ValueError):
        return 0


def get_apt_autoremove_packages() -> list[str]:
    if not shutil.which("apt-get"):
        return []
    try:
        env = os.environ.copy()
        env["LC_ALL"] = "C"
        res = subprocess.run(
            ["apt-get", "-s", "autoremove"],
            capture_output=True,
            text=True,
            timeout=15,
            env=env,
            check=False,
        )
        pkgs: list[str] = []
        for line in res.stdout.splitlines():
            if line.startswith("Remv "):
                parts = line.split()
                if len(parts) >= 2:
                    pkgs.append(parts[1])
        return pkgs
    except (OSError, subprocess.SubprocessError):
        return []


def get_rc_packages() -> list[str]:
    if not shutil.which("dpkg"):
        return []
    try:
        res = subprocess.run(
            ["dpkg", "-l"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        pkgs: list[str] = []
        for line in res.stdout.splitlines():
            if line.startswith("rc "):
                parts = line.split()
                if len(parts) >= 2:
                    pkgs.append(parts[1])
        return pkgs
    except (OSError, subprocess.SubprocessError):
        return []


def get_installed_kernels() -> list[str]:
    if not shutil.which("dpkg"):
        return []
    try:
        res = subprocess.run(
            ["dpkg-query", "-W", "-f=${Status}\t${Package}\n", "linux-image-*"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        kernels: list[str] = []
        for line in res.stdout.splitlines():
            if "\t" not in line:
                continue
            status, pkg = line.split("\t", 1)
            if "install ok installed" in status and re.match(r"^linux-image-\d", pkg):
                kernels.append(pkg)
        return sorted(kernels)
    except (OSError, subprocess.SubprocessError):
        return []


def scan_old_tmp(max_age_seconds: int = SEVEN_DAYS_SECONDS) -> tuple[int, int]:
    tmp_dir = Path("/tmp")
    if not tmp_dir.exists():
        return 0, 0
    now = time.time()
    total = 0
    count = 0
    protected_prefixes = (".X", ".ICE", ".XIM", ".font", "systemd-private", "dbus-", "ssh-", "mintboost")
    try:
        with os.scandir(tmp_dir) as it:
            for entry in it:
                if entry.name.startswith(protected_prefixes):
                    continue
                try:
                    if entry.is_symlink():
                        continue
                    st = entry.stat(follow_symlinks=False)
                    if (now - st.st_mtime) < max_age_seconds:
                        continue
                    if entry.is_file(follow_symlinks=False):
                        total += st.st_size
                        count += 1
                    elif entry.is_dir(follow_symlinks=False):
                        ds, dc = dir_size(Path(entry.path))
                        total += ds
                        count += dc
                except OSError:
                    continue
    except OSError:
        return 0, 0
    return total, count


def check_flatpak_unused() -> list[str]:
    if not shutil.which("flatpak"):
        return []
    try:
        env = os.environ.copy()
        env["LC_ALL"] = "C"
        res = subprocess.run(
            ["flatpak", "uninstall", "--unused", "--assumeno"],
            capture_output=True,
            text=True,
            timeout=10,
            env=env,
            check=False,
        )
        items: list[str] = []
        for line in (res.stdout + "\n" + res.stderr).splitlines():
            m = re.match(r"^\s*\d+\.\s+(\S+)", line)
            if m:
                items.append(m.group(1))
        return items
    except (OSError, subprocess.SubprocessError):
        return []


def run_full_scan() -> ScanReport:
    """Executa uma varredura completa e somente-leitura do sistema."""
    report = ScanReport()
    running = get_running_browsers()
    report.running_browsers = running

    # 1. Miniaturas
    thumb_dir = HOME / ".cache" / "thumbnails"
    tb_size, tb_count = dir_size(thumb_dir)
    report.items.append(
        CleanItem(
            item_id="thumbnails",
            title="Cache de miniaturas",
            description="Miniaturas geradas para imagens, vídeos e PDFs (recriadas automaticamente).",
            category="usuario",
            requires_root=False,
            estimated_bytes=tb_size,
            count=tb_count,
            details=[str(thumb_dir)],
        )
    )

    # 2. Lixeira
    trash_files = HOME / ".local" / "share" / "Trash" / "files"
    trash_info = HOME / ".local" / "share" / "Trash" / "info"
    tr_size, tr_count = dir_size(trash_files)
    tr_info_size, _ = dir_size(trash_info)
    report.items.append(
        CleanItem(
            item_id="trash",
            title="Lixeira do usuário",
            description="Esvazia permanentemente os arquivos que já estão na Lixeira.",
            category="usuario",
            requires_root=False,
            estimated_bytes=tr_size + tr_info_size,
            count=tr_count,
            details=[str(trash_files)],
        )
    )

    # 3. Caches de navegadores
    b_size = 0
    b_count = 0
    b_details: list[str] = []
    b_open: list[str] = []
    for key, info in BROWSER_PROFILES.items():
        found_any = False
        sub_total = 0
        sub_count = 0
        for cdir in info["cache_dirs"]:
            if cdir.exists():
                found_any = True
                s, c = dir_size(cdir)
                sub_total += s
                sub_count += c
        if found_any:
            b_size += sub_total
            b_count += sub_count
            status = " (aberto — será ignorado)" if key in running else ""
            b_details.append(f"{info['label']}{status}")
            if key in running:
                b_open.append(info["label"])
    report.items.append(
        CleanItem(
            item_id="browser_cache",
            title="Cache de navegadores",
            description="Remove apenas cache de disco (nunca senhas, histórico, abas ou cookies).",
            category="usuario",
            requires_root=False,
            estimated_bytes=b_size,
            count=b_count,
            details=b_details,
            warning=f"Em execução: {', '.join(b_open)}. Feche-os para limpar todo o cache." if b_open else "",
            available=bool(b_details),
        )
    )

    # 4. Outros caches temporários seguros do usuário
    uc_size = 0
    uc_count = 0
    uc_details: list[str] = []
    cache_root = HOME / ".cache"
    for rel in SAFE_USER_CACHE_DIRS:
        target = cache_root / rel
        if target.exists():
            s, c = dir_size(target)
            if s > 0:
                uc_size += s
                uc_count += c
                uc_details.append(rel)
    report.items.append(
        CleanItem(
            item_id="user_cache_temp",
            title="Caches temporários de aplicativos",
            description="Shaders Mesa/GPU, fontconfig, GStreamer, pip e cache de mídia.",
            category="usuario",
            requires_root=False,
            estimated_bytes=uc_size,
            count=uc_count,
            details=uc_details,
        )
    )

    # 5. Flatpak não utilizado
    flatpak_available = shutil.which("flatpak") is not None
    fp_unused = check_flatpak_unused() if flatpak_available else []
    report.items.append(
        CleanItem(
            item_id="flatpak_unused",
            title="Runtimes Flatpak não utilizados",
            description="Remove bibliotecas antigas e órfãs instaladas por aplicativos Flatpak.",
            category="usuario",
            requires_root=False,
            estimated_bytes=0,
            count=len(fp_unused),
            details=fp_unused[:10],
            available=flatpak_available,
        )
    )

    # 6. Cache do APT
    apt_archives = Path("/var/cache/apt/archives")
    apt_size, apt_count = dir_size(apt_archives)
    report.items.append(
        CleanItem(
            item_id="apt_cache",
            title="Cache de pacotes APT",
            description="Arquivos .deb baixados e já instalados (apt-get clean).",
            category="sistema",
            requires_root=True,
            estimated_bytes=apt_size,
            count=apt_count,
            details=[str(apt_archives)],
        )
    )

    # 7. Pacotes órfãos (autoremove)
    orphans = get_apt_autoremove_packages()
    report.orphan_packages = orphans
    report.items.append(
        CleanItem(
            item_id="apt_autoremove",
            title="Pacotes e dependências órfãs",
            description="Dependências que não são mais usadas e kernels antigos substituídos.",
            category="sistema",
            requires_root=True,
            estimated_bytes=0,
            count=len(orphans),
            details=orphans[:15],
        )
    )

    # 8. Configurações residuais (dpkg rc)
    rc_pkgs = get_rc_packages()
    report.rc_packages = rc_pkgs
    report.items.append(
        CleanItem(
            item_id="dpkg_rc",
            title="Resíduos de configuração (dpkg)",
            description="Arquivos residuais de pacotes já desinstalados (status 'rc').",
            category="sistema",
            requires_root=True,
            estimated_bytes=0,
            count=len(rc_pkgs),
            details=rc_pkgs[:15],
        )
    )

    # 9. Logs do systemd-journald
    j_size = get_journal_usage_bytes()
    report.items.append(
        CleanItem(
            item_id="journal_logs",
            title="Logs antigos do sistema (journald)",
            description="Mantém apenas os logs mais recentes para evitar acúmulo no disco.",
            category="sistema",
            requires_root=True,
            estimated_bytes=j_size,
            count=1 if j_size > 0 else 0,
            details=["journalctl --vacuum-time / --vacuum-size"],
        )
    )

    # 10. Relatórios de erro (/var/crash)
    crash_dir = Path("/var/crash")
    cr_size, cr_count = dir_size(crash_dir)
    report.items.append(
        CleanItem(
            item_id="crash_reports",
            title="Relatórios de travamento (/var/crash)",
            description="Dumps antigos de aplicativos que travaram anteriormente.",
            category="sistema",
            requires_root=True,
            estimated_bytes=cr_size,
            count=cr_count,
            details=[str(crash_dir)],
        )
    )

    # 11. Temporários antigos em /tmp
    tmp_size, tmp_count = scan_old_tmp()
    report.items.append(
        CleanItem(
            item_id="old_tmp",
            title="Temporários antigos em /tmp (+7 dias)",
            description="Remove arquivos antigos ignorando sockets gráficos e sessões ativas.",
            category="sistema",
            requires_root=True,
            estimated_bytes=tmp_size,
            count=tmp_count,
            details=["/tmp (> 7 dias)"],
        )
    )

    # 12. SSD TRIM
    report.items.append(
        CleanItem(
            item_id="fstrim",
            title="Otimização TRIM de SSD",
            description="Avisa o SSD quais blocos estão livres para preservar velocidade de gravação.",
            category="desempenho",
            requires_root=True,
            estimated_bytes=0,
            count=0,
            details=["fstrim -av"],
            available=shutil.which("fstrim") is not None,
        )
    )

    # 13. Limpeza de cache de RAM (opcional, desmarcada por padrão)
    report.items.append(
        CleanItem(
            item_id="drop_caches",
            title="Liberar cache de páginas da RAM",
            description="Opcional: o cache do Linux ajuda na velocidade; use só se quiser liberar memória.",
            category="desempenho",
            requires_root=True,
            estimated_bytes=0,
            count=0,
            details=["sync && vm.drop_caches=3"],
            safe_default=False,
        )
    )

    report.installed_kernels = get_installed_kernels()

    # Soma estimativa (journal estima apenas o excedente acima de 100 MB)
    journal_reclaim = max(0, j_size - 100 * 1024 * 1024)
    report.total_reclaimable_bytes = (
        tb_size
        + tr_size
        + tr_info_size
        + b_size
        + uc_size
        + apt_size
        + cr_size
        + tmp_size
        + journal_reclaim
    )
    return report
