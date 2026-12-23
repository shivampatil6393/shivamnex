import contextlib
import io
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import shivamnex

class MockHandler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"data":[{"id":"test-model"}]}')
    def do_POST(self):
        self.server.payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(b'data: {"choices":[{"delta":{"content":"Hello"}}]}\n\ndata: {"choices":[{"delta":{"content":" world"}}]}\n\ndata: [DONE]\n\n')

class Tests(unittest.TestCase):
    def test_api(self):
        server = HTTPServer(("127.0.0.1", 0), MockHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            api = shivamnex.API(f"http://127.0.0.1:{server.server_port}", "test-model")
            self.assertEqual(api.models(), ["test-model"])
            self.assertEqual("".join(api.stream([{"role":"user","content":"hello"}])), "Hello world")
            self.assertEqual(server.payload["model"], "test-model")
            self.assertTrue(server.payload["stream"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_paths(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            self.assertEqual(shivamnex.project_path(root, "main.py"), root / "main.py")
            for path in ("../file", "/etc/passwd", ".env", ".git/config", "private.key"):
                with self.assertRaises(ValueError):
                    shivamnex.project_path(root, path)
            try:
                (root / "escape").symlink_to(Path(tempfile.gettempdir()), target_is_directory=True)
            except OSError:
                pass  # Windows developer mode / symlink privilege may be unavailable.
            else:
                with self.assertRaises(ValueError):
                    shivamnex.project_path(root, "escape/file")

    def test_edit_decline_and_accept(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            path = root / "main.py"
            path.write_bytes(b"old\n")
            with contextlib.redirect_stdout(io.StringIO()), patch("builtins.input", return_value="n"):
                shivamnex.write_reviewed(path, "old\n", "new\n", root)
            self.assertEqual(path.read_text(), "old\n")
            with contextlib.redirect_stdout(io.StringIO()), patch("builtins.input", return_value="y"):
                shivamnex.write_reviewed(path, "old\n", "new\n", root)
            self.assertEqual(path.read_text(), "new\n")

    def test_context_budget(self):
        history = [{"role":"user","content":"x"*1000}, {"role":"assistant","content":"y"*1000},
                   {"role":"user","content":"recent"}, {"role":"assistant","content":"answer"}]
        result = shivamnex.build_request("current", history, {"a.py": "z"*1000}, {}, 300)
        self.assertIn("current", result[-1]["content"])
        self.assertIn("File excerpt truncated", result[-1]["content"])
        self.assertEqual(result[1]["content"], "recent")
        self.assertLessEqual(sum(len(m["content"]) for m in result[1:]), 300)
        with self.assertRaises(ValueError):
            shivamnex.build_request("x"*301, [], {}, {}, 300)

    def test_local_search(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            (root / "main.py").write_text("hello\nNeedle\n")
            (root / ".env").write_text("needle secret")
            (root / "binary.dat").write_bytes(b"\x00needle")
            self.assertEqual(shivamnex.search_project(root, "needle"), ["main.py:2: Needle"])

    def test_sessions(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "memory.sqlite3"
            messages = [{"role":"user","content":"hello"}, {"role":"assistant","content":"hi"}]
            m = shivamnex.Memory(db, "/a")
            m.save_session("work", messages)
            m.close()
            m = shivamnex.Memory(db, "/a")
            self.assertEqual(m.session_names(), ["work"])
            self.assertEqual(m.load_session("work"), messages)
            other = shivamnex.Memory(db, "/b")
            self.assertEqual(other.session_names(), [])
            other.close()
            m.delete_session("work")
            self.assertEqual(m.session_names(), [])
            m.close()

    def test_identity(self):
        self.assertEqual(shivamnex.identity_answer("Who is your founder?"), "The founder of Raghunex AI is Shivam Raghunath Patil.")
        self.assertIn("ShivamNex", shivamnex.identity_answer("Who are you?"))
        self.assertIn("Raghunex AI", shivamnex.identity_answer("What is Raghunex AI?"))
        self.assertIsNone(shivamnex.identity_answer("Who founded Google?"))

    def test_memory_persistence_and_scope(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "memory.sqlite3"
            m = shivamnex.Memory(db, "/project-a")
            m.remember("language", "Python")
            m.close()
            m = shivamnex.Memory(db, "/project-a")
            self.assertEqual(m.all(), {"language": "Python"})
            other = shivamnex.Memory(db, "/project-b")
            self.assertEqual(other.all(), {})
            other.close()
            m.forget("language")
            self.assertEqual(m.all(), {})
            m.close()
            if os.name != "nt":
                self.assertEqual(db.stat().st_mode & 0o777, 0o600)

    def test_repetition(self):
        self.assertTrue(shivamnex.is_repeating("Develop the chatbot. Develop the chatbot. Develop the chatbot."))
        self.assertFalse(shivamnex.is_repeating("Plan the app. Build the backend. Test the chatbot."))
        class FakeAPI:
            def stream(self, messages):
                yield "Develop the chatbot. "
                yield "Develop the chatbot. "
                yield "Develop the chatbot. "
                yield "This must not appear"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            ans = shivamnex.display_stream(FakeAPI(), [])
        self.assertNotIn("must not appear", out.getvalue())
        self.assertIn("Stopped repeated output", out.getvalue())
        self.assertEqual(ans.count("Develop the chatbot"), 2)

    def test_rewrite(self):
        self.assertEqual(shivamnex.extract_rewrite("```python\nprint(1)\n```"), "print(1)\n")
        self.assertEqual(shivamnex.terminal_safe("a\x1b[0m\n"), "a[0m\n")

if __name__ == "__main__":
    unittest.main()
