import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ultra_services import Router, CloudAPI, Voice, cosine, desktop_command, desktop_action
from hardware import frame


class TestAPI:
    max_tokens = 256
    truncated = False
    def __init__(self, values):
        self.values = values
        self.calls = 0
    def stream(self, messages):
        self.calls += 1
        for item in self.values:
            if isinstance(item, Exception):
                raise item
            yield item


class ServicesTests(unittest.TestCase):
    def test_cloud_default_off(self):
        local, cloud = TestAPI(["local"]), TestAPI(["cloud"])
        r = Router(local, cloud)
        self.assertEqual(list(r.stream([])), ["local"])
        self.assertEqual(cloud.calls, 0)
        r.enabled = True
        self.assertEqual(list(r.stream([])), ["cloud"])

    def test_fallback_before_text(self):
        local, cloud = TestAPI(["local"]), TestAPI([RuntimeError("failed")])
        r = Router(local, cloud)
        r.enabled = True
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(list(r.stream([])), ["local"])
        self.assertEqual(r.last_provider, "local")

    def test_no_mix_after_partial(self):
        local, cloud = TestAPI(["local"]), TestAPI(["cloud", RuntimeError("failed")])
        r = Router(local, cloud)
        r.enabled = True
        it = r.stream([])
        self.assertEqual(next(it), "cloud")
        with self.assertRaises(RuntimeError):
            next(it)
        self.assertEqual(local.calls, 0)

    def test_cloud_requires_https_and_credentials(self):
        for url in ("http://example.com/v1", "https://user:pass@example.com/v1", "https://example.com/v1?secret=1"):
            with self.assertRaises(ValueError):
                CloudAPI(url, "model", "key")
        with self.assertRaises(ValueError):
            CloudAPI("https://example.com/v1", "model", "")

    def test_desktop_allowlist(self):
        fake = lambda name: "/safe/" + name
        self.assertEqual(desktop_command("open calculator", "linux", fake), ["/safe/gnome-calculator"])
        self.assertIsNone(desktop_command("open calculator; arbitrary", "linux", fake))
        self.assertIsNone(desktop_command("run terminal", "linux", fake))
        with patch("ultra_services.desktop_command", return_value=["/fake/app"]), patch("ultra_services.subprocess.Popen") as launch:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertFalse(desktop_action("open calculator", confirm=lambda _: "no"))
            launch.assert_not_called()
            self.assertTrue(desktop_action("open calculator", confirm=lambda _: "YES"))
            self.assertFalse(launch.call_args.kwargs["shell"])

    def test_voice_profile_matching(self):
        self.assertAlmostEqual(cosine([1,0], [1,0]), 1)
        self.assertAlmostEqual(cosine([1,0], [0,1]), 0)
        with tempfile.TemporaryDirectory() as d:
            v = Voice(profile=Path(d)/"voice.json")
            with patch.object(v, "record", return_value=None), patch.object(v, "embedding", return_value=[1, 0]):
                v.enroll(lambda _: None)
                self.assertTrue(v.verify(None))
            with patch.object(v, "embedding", return_value=[0, 1]):
                self.assertFalse(v.verify(None))
            v.remove()
            self.assertFalse(v.profile.exists())

    def test_new_oled_states(self):
        self.assertEqual(frame("LISTENING", "fast"), b"STATE|LISTENING|FAST|0\n")
        self.assertEqual(frame("VERIFY", "fast"), b"STATE|VERIFY|FAST|0\n")
        self.assertEqual(frame("SPEAKING", "fast"), b"STATE|SPEAKING|FAST|0\n")


if __name__ == "__main__":
    unittest.main()
