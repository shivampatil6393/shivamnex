import contextlib
import io
import unittest
from unittest.mock import patch
from hardware import Console
from diagnostics import local_health
from serial_link import SerialLink
from ultra_services import LocalAPI, Router, Voice, desktop_command
from wakeword import WakeGate
from test_services import TestAPI
from test_hardware import FakePort


class Tests(unittest.TestCase):
    def test_wake_gate(self):
        g = WakeGate(0.65, 2)
        self.assertFalse(g.accept([0.9]))
        self.assertFalse(g.accept([0.2]))
        self.assertFalse(g.accept([0.9]))
        self.assertTrue(g.accept([0.8]))
        self.assertFalse(g.accept([float("nan")]))

    def test_local_backup(self):
        primary = TestAPI([RuntimeError("failed")])
        backup = TestAPI(["backup"])
        router = Router(primary, backup=backup)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(list(router.stream([])), ["backup"])
        self.assertEqual(router.last_provider, "backup")

    def test_local_url_validation(self):
        for base in ("https://example.org/v1", "http://example.org/v1",
                     "http://localhost/v1?x=y", "http://user@localhost/v1"):
            with self.assertRaises(ValueError):
                LocalAPI(base, "model")
        self.assertFalse(local_health("https://example.org/v1")["ok"])

    def test_handshake_disarm(self):
        port = FakePort()
        port.require_handshake = True
        c = Console(port, TestAPI(["answer"]))
        with self.assertRaises(ValueError):
            c.arm("ask", "hello")
        c.action("HELLO")
        c.arm("ask", "hello")
        c.link_lost()
        self.assertIsNone(c.pending)
        c.action("PRESS")
        self.assertIsNone(c.worker)
        c.action("HELLO")
        self.assertTrue(c.link_ready())
        self.assertIsNone(c.pending)

    def test_reconnect_selected_port(self):
        class Port:
            def __init__(self, broken=False):
                self.broken = broken
                self.closed = False
            def read_until(self, expected, size):
                if self.broken:
                    raise OSError("disconnected")
                return b"HELLO\n"
            def close(self):
                self.closed = True
        first, second = Port(True), Port()
        ports = [first, second]
        calls = []
        def factory(name, baud, **kwargs):
            calls.append(name)
            return ports.pop(0)
        link = SerialLink(factory, "COM22")
        with self.assertRaises(OSError):
            link.read_until(b"\n", 33)
        self.assertTrue(first.closed)
        link.reconnect()
        self.assertEqual(link.read_until(b"\n", 33), b"HELLO\n")
        self.assertEqual(calls, ["COM22", "COM22"])
        link.close()

    def test_challenge_exact(self):
        voice = Voice()
        with patch("ultra_services.secrets.SystemRandom") as random, patch.object(voice, "record", return_value=None), patch.object(voice, "verify", return_value=True), patch.object(voice, "transcribe", return_value="River apple cloud!"):
            random.return_value.sample.return_value = ["river", "apple", "cloud"]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertTrue(voice.challenge())

    def test_media_allowlist(self):
        self.assertEqual(desktop_command("media next", "linux", lambda x: "/safe/"+x), ["/safe/playerctl", "next"])
        self.assertIsNone(desktop_command("media next; anything", "linux", lambda x: x))


if __name__ == "__main__":
    unittest.main()
