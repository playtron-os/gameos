"""Offline checks using only the Python standard library."""
import ctypes
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.store_default = Mock()
        self.options = SimpleNamespace(enable_global_fixes=True)
        stubs = {
            "protonfixes": SimpleNamespace(),
            "protonfixes.config": SimpleNamespace(config=SimpleNamespace(main=self.options)),
            "protonfixes.fix": SimpleNamespace(_run_fix=self.store_default),
            "protonfixes.logger": SimpleNamespace(log=Mock()),
        }
        spec = importlib.util.spec_from_file_location("local_default", Path(__file__).with_name("default.py"))
        self.profile = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, stubs):
            spec.loader.exec_module(self.profile)
        self.use(patch.dict(os.environ, {
            "DISPLAY": ":1", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/mock", "LD_PRELOAD": "unused"
        }, clear=True))
        self.use(patch("os.geteuid", return_value=1000))
        self.run = self.use(patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, "ok")))
        self.size = self.use(patch("subprocess.check_output"))
        self.read = self.use(patch.object(Path, "read_text"))
        self.gio = self.use(patch.object(ctypes, "CDLL")).return_value
        self.use(patch.object(ctypes, "string_at", side_effect=lambda value: value))
        self.use(patch("time.sleep"))
        self.gio.g_variant_print.side_effect = [b"(<false>,)", b"(<':1'>,)", b"()"]

    def use(self, patcher):
        result = patcher.start()
        self.addCleanup(patcher.stop)
        return result

    def test_preserve_store_defaults_and_only_select_once(self):
        for store_id in ("100", "umu-example"):
            with self.subTest(game=store_id):
                self.store_default.reset_mock()
                self.run.reset_mock()
                self.profile.early_with_id(store_id)
                self.run.assert_not_called()
                self.profile.main_with_id(store_id)
                self.assertEqual(self.store_default.call_args_list, [
                    call(store_id, "early", default=True, local=False),
                    call(store_id, "main", default=True, local=False),
                ])
                self.run.assert_called_once()
                args, kwargs = self.run.call_args
                self.assertEqual(args[0][:3], ["/usr/bin/python3", "-I", "-B"])
                self.assertNotIn("LD_PRELOAD", kwargs["env"])
                self.assertFalse(kwargs.get("shell"))
                self.assertLessEqual(kwargs["timeout"], 4)

    def test_disabled_defaults_and_timeout(self):
        self.options.enable_global_fixes = False
        self.run.side_effect = subprocess.TimeoutExpired("test", 4)
        self.profile.main_with_id("100")
        self.run.assert_called_once()
        self.store_default.assert_not_called()

    def test_wrong_display_and_setup_tool(self):
        self.profile.main_with_id("winetricks-gui")
        os.environ["DISPLAY"] = ":0"
        self.profile.main_with_id("100")
        self.run.assert_not_called()

    def test_unknown_hardware_or_power(self):
        for values in (["Other"], ["SuiPlay0X1", "?"]):
            self.read.side_effect = values
            self.profile.select_mode()
        self.gio.g_bus_get_sync.assert_not_called()
        self.size.assert_not_called()

    def test_remote_bus_is_ignored(self):
        self.read.side_effect = ["SuiPlay0X1", "1"]
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = "tcp:invalid"
        self.assertIn("no local", self.profile.select_mode())
        self.gio.g_bus_get_sync.assert_not_called()

    def test_already_active(self):
        self.read.side_effect = ["SuiPlay0X1", "0"]
        self.size.return_value = b"gamescope connected 1280x800+0+0"
        self.assertIn("already active", self.profile.select_mode())
        self.gio.g_bus_get_sync.assert_not_called()

    def test_external_display_or_unknown_server(self):
        for replies in ([b"(<true>,)"], [b"(<false>,)", b"(<':2'>,)"]):
            self.read.side_effect = ["SuiPlay0X1", "1"]
            self.size.return_value = b"gamescope connected 1280x800+0+0"
            self.gio.g_variant_print.side_effect = replies
            self.assertIn("no override", self.profile.select_mode())
        calls = self.gio.g_dbus_connection_call_sync.call_args_list
        self.assertFalse(any(c.args[4] == b"SetModeControl" for c in calls))

    def check_request(self, power, width, height):
        self.read.side_effect = ["SuiPlay0X1", power]
        self.size.side_effect = [b"gamescope connected other", f"gamescope connected {width}x{height}+0+0".encode()]
        self.assertIn("applied", self.profile.select_mode())
        self.gio.g_variant_new.assert_called_with(b"(uuuu)", 1, width, height, 0)
        method = self.gio.g_dbus_connection_call_sync.call_args.args
        self.assertEqual(method[1:5], (
            b"org.shadowblip.Gamescope", b"/org/shadowblip/Gamescope/XWayland0",
            b"org.shadowblip.Gamescope.XWayland.Primary", b"SetModeControl",
        ))

    def test_external_power(self):
        self.check_request("1", 1920, 1200)

    def test_battery(self):
        self.check_request("0", 1280, 800)

    def test_do_not_report_success_without_readback(self):
        self.read.side_effect = ["SuiPlay0X1", "1"]
        self.size.return_value = b"gamescope connected 1280x800+0+0"
        self.assertIn("not confirmed", self.profile.select_mode())


if __name__ == "__main__":
    unittest.main()
