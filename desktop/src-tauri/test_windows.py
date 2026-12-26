"""Run on Windows with python desktop/src-tauri/test_windows.py."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import windows


class Desktop(unittest.TestCase):
    def test_only_a_new_camera_drive_wakes_the_window(self):
        old = {("D:/", 1)}
        new = old | {("E:/", 2)}
        sources = Mock(return_value=[SimpleNamespace(root="D:/")])
        self.assertFalse(windows.card_inserted(old, old, sources))
        self.assertFalse(windows.card_inserted(new, old, sources))
        sources.assert_not_called()
        self.assertFalse(windows.card_inserted(old, new, sources))
        sources.return_value.append(SimpleNamespace(root="E:/"))
        self.assertTrue(windows.card_inserted(old, new, sources))
        self.assertTrue(windows.card_inserted(new, {("E:/", 3)}, sources))

    def test_failed_launch_removes_the_startup_entry(self):
        with patch.object(windows, "enabled", return_value=False), patch.object(
            windows, "winreg"
        ) as registry, patch.object(windows.subprocess, "Popen", side_effect=OSError):
            with self.assertRaises(OSError):
                windows.configure(True)
            registry.SetValueEx.assert_called_once()
            registry.DeleteValue.assert_called_once()

    def test_newest_stable_windows_installer_only(self):
        def release(tag, name="Muninn_x64-setup.exe", **flags):
            return dict(tag_name=tag, assets=[dict(name=name)],
                        **{"draft": False, "prerelease": False, **flags})

        releases = [release("1.11.0", "Mac.dmg"), release("v1.10.0"), release("1.9.9"),
                    release("1.15.0", draft=True), release("2.0.0", prerelease=True),
                    release("bad-tag")]
        self.assertEqual(windows.newer_windows_release(releases, "1.0.3"), "v1.10.0")
        self.assertEqual(windows.newer_windows_release(releases, "1.10.0"), "")


if __name__ == "__main__":
    unittest.main()
