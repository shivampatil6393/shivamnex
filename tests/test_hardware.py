import contextlib
import io
import threading
import unittest
from hardware import Console, frame, parse_event


class FakePort:
    def __init__(self):
        self.writes = []
    def write(self, data):
        self.writes.append(data)


class FakeAPI:
    truncated = False
    def __init__(self):
        self.calls = 0
    def stream(self, messages):
        self.calls += 1
        yield "Hello "
        yield "world"


class Tests(unittest.TestCase):
    def test_protocol(self):
        self.assertEqual(parse_event(b"PRESS\r\n"), "PRESS")
        self.assertIsNone(parse_event(b"EXEC whatever\n"))
        self.assertIsNone(parse_event(b"PRESS"))
        self.assertIsNone(parse_event(b"x" * 33 + b"\n"))
        self.assertEqual(frame("DONE", "fast", 11), b"STATE|DONE|FAST|11\n")

    def test_one_shot_task(self):
        api = FakeAPI()
        port = FakePort()
        c = Console(port, api)
        c.action("PRESS")
        self.assertEqual(api.calls, 0)
        c.arm("plan", "make a study timetable")
        self.assertEqual(c.state, "ARMED")
        with contextlib.redirect_stdout(io.StringIO()):
            c.action("PRESS")
            c.worker.join(2)
        self.assertEqual(c.state, "DONE")
        self.assertEqual(c.result, "Hello world")
        self.assertEqual(api.calls, 1)
        c.action("PRESS")
        self.assertEqual(api.calls, 1)
        self.assertEqual(c.count, 11)

    def test_hold_mode_and_disarm(self):
        c = Console(FakePort(), FakeAPI())
        c.action("HOLD")
        self.assertEqual(c.mode, "balanced")
        c.arm("ask", "hello")
        c.action("HOLD")
        self.assertIsNone(c.pending)
        self.assertEqual(c.state, "READY")

    def test_cancel(self):
        started = threading.Event()
        release = threading.Event()
        class SlowAPI(FakeAPI):
            def stream(self, messages):
                started.set()
                release.wait(2)
                yield "not printed"
        c = Console(FakePort(), SlowAPI())
        c.arm("ask", "hello")
        with contextlib.redirect_stdout(io.StringIO()):
            c.action("PRESS")
            self.assertTrue(started.wait(1))
            c.action("HOLD")
            release.set()
            c.worker.join(2)
        self.assertEqual(c.state, "CANCELLED")
        self.assertEqual(c.result, "")

if __name__ == "__main__":
    unittest.main()
