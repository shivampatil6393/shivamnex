import unittest
import hashlib
from unittest.mock import patch
from pathlib import Path
import tempfile
import sys

from portable import select_port, client_command, server_command, cached_assets, CACHED_MODEL
from ultra_services import desktop_command
from hardware import DesktopPort, Console
from test_services import TestAPI


class TestPortable(unittest.TestCase):
    def test_unique_usb_port(self):
        for name in ("COM22", "/dev/ttyUSB0", "/dev/cu.usbserial-123"):
            self.assertEqual(select_port([{"port": name, "description": "CH340 USB serial", "usb": True}]), name)
        with self.assertRaises(ValueError):
            select_port([])
        with self.assertRaises(ValueError):
            select_port([{"port": "COM22", "usb": True}, {"port": "COM23", "usb": True}])

    def test_mac_duplicate_ports(self):
        ports = [{"port": "/dev/tty.usbserial-123", "usb": True}, {"port": "/dev/cu.usbserial-123", "usb": True}]
        self.assertEqual(select_port(ports), "/dev/cu.usbserial-123")

    def test_command_paths(self):
        cmd = client_command("hardware", "http://127.0.0.1:11434/v1", "my-model", "COM22")
        self.assertEqual(cmd[0], sys.executable)
        self.assertIn("COM22", cmd)
        self.assertIn("--no-esp", client_command("desktop", "http://localhost:11434/v1", "custom"))
        self.assertTrue(client_command("cli", "http://localhost:11434/v1", "custom")[1].endswith("shivamnex.py"))

    def test_engine_argv(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"model with spaces.gguf"
            p.write_text("mock")
            with patch("portable.shutil.which", return_value="/trusted/llama-server"):
                cmd = server_command("llama-server", str(p), 8081, 4, 4096, 0)
                self.assertEqual(cmd[cmd.index("--host")+1], "127.0.0.1")
                self.assertEqual(cmd[cmd.index("-m")+1], str(p.resolve()))
                with self.assertRaises(ValueError):
                    server_command("llama-server", str(p), 80, 4, 4096, 0)

    def test_cached_model_migration(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                cached_assets(d)
            model = Path(d)/CACHED_MODEL
            model.write_bytes(b"test_model")
            with patch("portable.shutil.which", return_value="/trusted/llama-server"):
                with self.assertRaises(ValueError):
                    cached_assets(d)
                with patch("portable.CACHED_SHA256", hashlib.sha256(b"test_model").hexdigest()):
                    engine, path = cached_assets(d)
                    self.assertEqual(engine, "/trusted/llama-server")
                    self.assertEqual(Path(path), model)

    def test_desktop_no_hardware(self):
        c = Console(DesktopPort(), TestAPI(["answer"]))
        self.assertTrue(c.link_ready())
        c.arm("ask", "hello")
        self.assertEqual(c.state, "ARMED")

    def test_mac_controls(self):
        self.assertEqual(desktop_command("open text editor", "darwin", lambda x: x), ["/usr/bin/open", "-a", "TextEdit"])
        self.assertEqual(desktop_command("media next", "darwin", lambda x: x)[0], "/usr/bin/osascript")
        self.assertIsNone(desktop_command("run arbitrary code", "darwin", lambda x: x))

    def test_windows_controls(self):
        self.assertEqual(desktop_command("volume down", "win32", lambda x: x), ["__windows_media_key__", "174"])
        self.assertIsNone(desktop_command("open powershell", "win32", lambda x: x))


if __name__ == "__main__":
    unittest.main()
