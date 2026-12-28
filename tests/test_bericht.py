"""The report button must use a known Brave installation and the checked file."""
import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
ui = runpy.run_path(str(ROOT / "RoomEQ-Compare.pyw"))


class Report(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.folder = Path(tmp).resolve() / "Test mit Ü #1 & 100%"
        self.html = self.folder / "Blatt" / "RoomEQ-Compare.html"
        self.html.parent.mkdir(parents=True)
        self.html.write_text("<p>Test</p>", encoding="utf8")
        self.digest = ui["compare"].digest(self.html)
        self.status = Mock()
        self.default = self.enterContext(patch("webbrowser.open", return_value=True))
        self.launch = self.enterContext(patch("subprocess.Popen"))
        self.enterContext(patch.object(Path, "home", return_value=self.folder))
        self.enterContext(patch.dict(os.environ, {
            "LOCALAPPDATA": str(self.folder / "Local"),
            "ProgramFiles": str(self.folder / "Programme"),
            "ProgramFiles(x86)": str(self.folder / "Weitere"),
        }))
        self.app = Path("BraveSoftware/Brave-Browser/Application/brave.exe")

    def check(self):
        ui["bericht_oeffnen"](self.html, self.digest, self.status)

    def install(self, root):
        exe = self.folder / root / self.app
        exe.parent.mkdir(parents=True)
        exe.touch()
        return exe

    def test_prefers_user_install_and_escapes_filename(self):
        expected = self.install("AppData/Local")
        self.install("Programme")
        self.check()
        self.launch.assert_called_once_with([str(expected), self.html.as_uri()])
        self.assertIn("%23", self.launch.call_args.args[0][1])

    def test_machine_install(self):
        exe = self.install("Programme")
        self.check()
        self.launch.assert_called_once_with([str(exe), self.html.as_uri()])

    def test_no_default_or_path_fallback(self):
        self.folder.joinpath("brave.exe").touch()
        with patch.dict(os.environ, {"PATH": str(self.folder), "LOCALAPPDATA": "."}):
            self.check()
        self.launch.assert_not_called()
        self.assertIn("Brave", self.status.set.call_args.args[0])
        self.assertTrue(self.html.is_file())

    def test_changed_or_missing_report(self):
        self.install("Local")
        self.html.write_bytes(b"changed")
        self.check()
        self.assertIn("Bericht", self.status.set.call_args.args[0])
        self.html.unlink()
        self.check()
        self.launch.assert_not_called()

    def test_launch_error_keeps_report(self):
        self.install("Local")
        self.launch.side_effect = PermissionError("denied")
        self.check()
        self.launch.assert_called_once()
        self.assertIn("Brave", self.status.set.call_args.args[0])
        self.assertEqual(self.digest, ui["compare"].digest(self.html))
    def offered(self):
        button = Mock()
        ui["bericht_oeffnen"](self.html, self.digest, self.status, button)
        return button

    def test_missing_brave_requires_a_separate_click(self):
        button = self.offered()
        self.default.assert_not_called()
        self.launch.assert_not_called()
        button.pack.assert_called_once()
        button.configure.call_args.kwargs["command"]()
        self.default.assert_called_once_with(self.html.as_uri())
        self.launch.assert_not_called()

    def test_recheck_on_explicit_click(self):
        button = self.offered()
        self.html.write_bytes(b"changed")
        button.configure.call_args.kwargs["command"]()
        self.default.assert_not_called()
        self.launch.assert_not_called()
        self.assertIn("geändert", self.status.set.call_args.args[0])

    def test_no_offer_when_installed_brave_fails(self):
        self.install("Local")
        self.launch.side_effect = PermissionError("denied")
        button = self.offered()
        button.pack.assert_not_called()
        self.default.assert_not_called()

    def test_installation_changed_before_click(self):
        button = self.offered()
        self.install("Local")
        button.configure.call_args.kwargs["command"]()
        self.launch.assert_not_called()
        self.default.assert_not_called()
        self.assertIn("Brave", self.status.set.call_args.args[0])

    def test_default_failure_keeps_file(self):
        self.default.return_value = False
        self.offered().configure.call_args.kwargs["command"]()
        self.assertIn("gespeichert", self.status.set.call_args.args[0])
        self.assertEqual(self.digest, ui["compare"].digest(self.html))
