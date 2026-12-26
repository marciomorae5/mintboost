"""Testes unitários básicos dos módulos centrais do MintBoost."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mintboost import cleaner, config, metrics, startup


class MintBoostCoreTests(unittest.TestCase):
    def test_format_bytes(self) -> None:
        self.assertEqual(config.format_bytes(0), "0 B")
        self.assertEqual(config.format_bytes(512), "512 B")
        self.assertEqual(config.format_bytes(1024), "1,0 KB")
        self.assertEqual(config.format_bytes(1024 * 1024 * 5), "5,0 MB")
        self.assertEqual(config.format_bytes(int(1.5 * 1024**3)), "1,5 GB")

    def test_health_score_bounds_and_tips(self) -> None:
        snap = metrics.Snapshot(
            mem_total=16 * 1024**3,
            mem_percent=40.0,
            disk_percent=35.0,
            swappiness=60,
            vfs_cache_pressure=100,
            zram_active=False,
            fstrim_timer_enabled=False,
        )
        score, label, tips = metrics.compute_health_score(
            snap, reclaimable_bytes=2000 * 1024 * 1024, orphan_count=4, rc_count=2, is_ssd=True
        )
        self.assertTrue(0 <= score <= 100)
        self.assertIsInstance(label, str)
        self.assertGreaterEqual(len(tips), 3)

    def test_take_snapshot_works(self) -> None:
        snap = metrics.take_snapshot()
        self.assertGreater(snap.mem_total, 0)
        self.assertGreater(snap.disk_total, 0)
        self.assertTrue(0.0 <= snap.mem_percent <= 100.0)
        self.assertTrue(0.0 <= snap.disk_percent <= 100.0)

    def test_remove_contents_dry_run_preserves_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            f = root / "sample.bin"
            f.write_bytes(b"x" * 2048)
            freed, count = cleaner._remove_contents(root, dry_run=True)
            self.assertEqual(freed, 2048)
            self.assertEqual(count, 1)
            self.assertTrue(f.exists())

            freed2, count2 = cleaner._remove_contents(root, dry_run=False)
            self.assertEqual(freed2, 2048)
            self.assertEqual(count2, 1)
            self.assertFalse(f.exists())
            self.assertTrue(root.exists())

    def test_autostart_toggle_creates_safe_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "sys_app.desktop"
            src.write_text(
                "[Desktop Entry]\nType=Application\nName=Teste App\nExec=/bin/true\n",
                encoding="utf-8",
            )
            user_dir = tmp_path / "user_autostart"
            entry = startup.AutostartEntry(
                desktop_id="sys_app.desktop",
                name="Teste App",
                comment="",
                exec_cmd="/bin/true",
                enabled=True,
                user_file=user_dir / "sys_app.desktop",
                source_file=src,
                is_system=True,
            )
            with patch.object(startup, "USER_AUTOSTART_DIR", user_dir):
                ok, _ = startup.set_autostart_enabled(entry, False)
                self.assertTrue(ok)
                txt = entry.user_file.read_text(encoding="utf-8")
                self.assertIn("Hidden=true", txt)
                self.assertIn("X-GNOME-Autostart-enabled=false", txt)

                ok2, _ = startup.set_autostart_enabled(entry, True)
                self.assertTrue(ok2)
                txt2 = entry.user_file.read_text(encoding="utf-8")
                self.assertIn("Hidden=false", txt2)
                self.assertIn("X-GNOME-Autostart-enabled=true", txt2)


if __name__ == "__main__":
    unittest.main()
