from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pomodoro.core.updater import (
    ReleaseInfo,
    build_windows_replace_script,
    is_newer_version,
    parse_github_release_payload,
    parse_semver,
    parse_sha256_manifest,
    should_auto_prompt,
    verify_downloaded_exe,
)
from pomodoro.settings import Settings
from pomodoro.theme import THEMES, build_qss
from pomodoro.version import APP_VERSION

try:
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication
    from pomodoro.settings_dialog import SettingsDialog
    from pomodoro.update_dialog import UpdateDialog, UpdateNoticeCard, render_release_notes_html

    HAS_PYQT6 = True
except ImportError:
    HAS_PYQT6 = False


def _sample_release(version: str = "9.9.0", size: int = 2048, sha256: str = None) -> ReleaseInfo:
    return ReleaseInfo(
        tag_name=f"v{version}",
        version=version,
        title=f"v{version} - 新版功能与体验优化",
        notes="## 更新亮点\n- 新增 **联网自动更新**\n- 保持 `~/.workbuddy/` 数据完整",
        html_url=f"https://github.com/mas0829/pomodoro-app/releases/tag/v{version}",
        published_at="2026-12-11T10:00:00Z",
        asset_name="番茄钟.exe",
        asset_url=f"https://example.com/v{version}/pomodoro.exe",
        asset_size=size,
        expected_sha256=sha256,
    )


class TestUpdaterCore(unittest.TestCase):
    def test_semver_parse_and_compare(self) -> None:
        self.assertEqual(parse_semver("v1.4.0"), (1, 4, 0, 1, ""))
        self.assertEqual(parse_semver("1.4"), (1, 4, 0, 1, ""))
        self.assertEqual(parse_semver("v1.4.0-rc1"), (1, 4, 0, 0, "rc1"))
        self.assertIsNone(parse_semver("invalid"))

        self.assertTrue(is_newer_version("v1.5.0", "1.4.0"))
        self.assertTrue(is_newer_version("1.4.1", "v1.4.0"))
        self.assertFalse(is_newer_version("1.4.0", "1.4.0"))
        self.assertFalse(is_newer_version("1.3.0", "1.4.0"))
        self.assertFalse(is_newer_version("1.4.0-rc1", "1.4.0"))
        self.assertTrue(is_newer_version("1.4.0", "1.4.0-rc1"))

    def test_parse_github_release_and_sha256(self) -> None:
        self.assertIsNone(parse_github_release_payload({"draft": True, "tag_name": "v2.0.0"}))
        self.assertIsNone(parse_github_release_payload({"prerelease": True, "tag_name": "v2.0.0"}))

        payload = {
            "tag_name": "v1.5.0",
            "name": "v1.5.0 - 稳定更新",
            "body": "- 改进提示",
            "html_url": "https://github.com/mas0829/pomodoro-app/releases/tag/v1.5.0",
            "published_at": "2026-12-11T10:00:00Z",
            "assets": [
                {
                    "name": "other-tool.exe",
                    "size": 1234,
                    "browser_download_url": "https://example.com/other.exe",
                },
                {
                    "name": "番茄钟.exe",
                    "size": 67720417,
                    "browser_download_url": "https://example.com/tomato.exe",
                },
                {
                    "name": "SHA256SUMS.txt",
                    "size": 90,
                    "browser_download_url": "https://example.com/SHA256SUMS.txt",
                },
            ],
        }
        info = parse_github_release_payload(payload)
        self.assertIsNotNone(info)
        self.assertEqual(info.version, "1.5.0")
        self.assertEqual(info.asset_name, "番茄钟.exe")
        self.assertEqual(info.asset_size, 67720417)
        self.assertEqual(info.sha256_url, "https://example.com/SHA256SUMS.txt")

        digest = "a" * 64
        other = "b" * 64
        manifest = f"{other} *other-tool.exe\n{digest}  番茄钟.exe\n"
        self.assertEqual(parse_sha256_manifest(manifest, "番茄钟.exe"), digest)

    def test_should_auto_prompt_cooldown_and_skip(self) -> None:
        now = datetime(2026, 12, 11, 10, 0, 0)
        self.assertTrue(should_auto_prompt("1.5.0", "1.4.0", "", "", now=now))
        self.assertFalse(should_auto_prompt("1.4.0", "1.4.0", "", "", now=now))
        self.assertFalse(should_auto_prompt("1.5.0", "1.4.0", "1.5.0", "", now=now))
        self.assertTrue(should_auto_prompt("1.6.0", "1.4.0", "1.5.0", "", now=now))

        recent = (now - timedelta(hours=3)).isoformat(timespec="seconds")
        stale = (now - timedelta(hours=25)).isoformat(timespec="seconds")
        self.assertFalse(should_auto_prompt("1.5.0", "1.4.0", "", recent, now=now))
        self.assertTrue(should_auto_prompt("1.5.0", "1.4.0", "", stale, now=now))

    def test_verify_downloaded_exe_and_replace_script(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            exe_path = Path(td) / "番茄钟.exe"
            content = b"MZ" + (b"\x90" * 2046)
            exe_path.write_bytes(content)
            expected_sha = hashlib.sha256(content).hexdigest()

            ok, _ = verify_downloaded_exe(exe_path, expected_size=len(content), expected_sha256=expected_sha)
            self.assertTrue(ok)

            bad_size, _ = verify_downloaded_exe(exe_path, expected_size=9999)
            self.assertFalse(bad_size)

            bad_sha, _ = verify_downloaded_exe(exe_path, expected_size=len(content), expected_sha256="0" * 64)
            self.assertFalse(bad_sha)

            not_pe = Path(td) / "bad.exe"
            not_pe.write_bytes(b"PK" + (b"\x00" * 2046))
            ok_pe, _ = verify_downloaded_exe(not_pe, expected_size=2048)
            self.assertFalse(ok_pe)

            script = build_windows_replace_script(
                4321,
                Path(td) / "old.exe",
                exe_path,
            )
            self.assertIn("chcp 65001", script)
            self.assertIn("OLD_PID=4321", script)
            self.assertIn(".bak", script)
            self.assertIn('start "" "%TARGET%"', script)


class TestUpdaterSettingsAndThemes(unittest.TestCase):
    def test_update_settings_defaults_and_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "settings.json"
            sec = Path(td) / "secrets.json"
            s = Settings(path=cfg, secrets_path=sec)
            self.assertTrue(s.auto_check_updates)
            self.assertEqual(s.skipped_update_version, "")
            self.assertEqual(s.last_update_prompt_at, "")

            s.update_many(
                {
                    "auto_check_updates": False,
                    "skipped_update_version": "1.5.0",
                    "last_update_prompt_at": "2026-12-11T10:00:00",
                }
            )
            s2 = Settings(path=cfg, secrets_path=sec)
            self.assertFalse(s2.auto_check_updates)
            self.assertEqual(s2.skipped_update_version, "1.5.0")
            self.assertEqual(s2.last_update_prompt_at, "2026-12-11T10:00:00")

    def test_all_themes_contain_update_selectors(self) -> None:
        for key in THEMES:
            qss = build_qss(key)
            self.assertIn("QLabel#updateVersionBadge", qss)
            self.assertIn("QFrame#updateNotesCard", qss)
            self.assertIn("QProgressBar#updateProgressBar", qss)


@unittest.skipUnless(HAS_PYQT6, "PyQt6 required for update UI tests")
class TestUpdaterUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def test_update_notice_card_flags_and_signals(self) -> None:
        rel = _sample_release()
        card = UpdateNoticeCard(auto_hide_ms=0)
        flags = card.windowFlags()
        self.assertTrue(bool(flags & Qt.WindowType.WindowDoesNotAcceptFocus))
        self.assertTrue(bool(flags & Qt.WindowType.WindowStaysOnTopHint))
        self.assertTrue(card.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating))

        viewed = []
        skipped = []
        card.view_update_requested.connect(lambda r: viewed.append(r.version))
        card.skip_version_requested.connect(lambda v: skipped.append(v))

        card.show_release(rel)
        self.assertTrue(card.isVisible())
        self.assertIn("9.9.0", card._title_label.text())
        card._view_btn.click()
        self.assertEqual(viewed, ["9.9.0"])
        self.assertFalse(card.isVisible())

        card.show_release(rel)
        card._skip_btn.click()
        self.assertEqual(skipped, ["9.9.0"])
        card.close()

    def test_update_dialog_markdown_skip_and_busy_hold(self) -> None:
        html_out = render_release_notes_html("## 亮点\n- **更快** `test`")
        self.assertIn("<b>更快</b>", html_out)
        self.assertIn("<code>test</code>", html_out)

        with tempfile.TemporaryDirectory() as td:
            settings = Settings(path=Path(td) / "s.json", secrets_path=Path(td) / "sec.json")
            rel = _sample_release()
            skipped = []
            dlg = UpdateDialog(
                rel,
                settings,
                is_focus_busy_getter=lambda: True,
                on_skip_version=lambda v: skipped.append(v),
            )
            dlg._on_skip_clicked()
            self.assertEqual(skipped, ["9.9.0"])
            dlg.close()

    def test_settings_dialog_about_page_loads_and_saves(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "s.json"
            sec = Path(td) / "sec.json"
            settings = Settings(path=cfg, secrets_path=sec)

            dlg = SettingsDialog(settings)
            dlg.select_page(5)
            self.assertEqual(dlg._pages_stack.currentIndex(), 5)
            self.assertTrue(dlg.auto_update_check.isChecked())

            dlg.auto_update_check.setChecked(False)
            dlg._on_settings_update_checked(_sample_release("9.9.0"), "")
            self.assertFalse(dlg.open_update_btn.isHidden())
            self.assertIn("9.9.0", dlg.update_status_label.text())

            dlg._on_settings_update_checked(_sample_release(APP_VERSION), "")
            self.assertTrue(dlg.open_update_btn.isHidden())
            self.assertIn(APP_VERSION, dlg.update_status_label.text())

            dlg._on_accept()
            reloaded = Settings(path=cfg, secrets_path=sec)
            self.assertFalse(reloaded.auto_check_updates)
            dlg.close()


if __name__ == "__main__":
    unittest.main()
