import contextlib
import io
import json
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
            (root / "escape").symlink_to("/tmp")
            with self.assertRaises(ValueError):
                shivamnex.project_path(root, "escape/file")

    def test_edit_decline_and_accept(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            path = root / "main.py"
            path.write_text("old\n")
            with contextlib.redirect_stdout(io.StringIO()), patch("builtins.input", return_value="n"):
                shivamnex.write_reviewed(path, "old\n", "new\n", root)
            self.assertEqual(path.read_text(), "old\n")
            with contextlib.redirect_stdout(io.StringIO()), patch("builtins.input", return_value="y"):
                shivamnex.write_reviewed(path, "old\n", "new\n", root)
            self.assertEqual(path.read_text(), "new\n")

    def test_rewrite(self):
        self.assertEqual(shivamnex.extract_rewrite("```python\nprint(1)\n```"), "print(1)\n")
        self.assertEqual(shivamnex.terminal_safe("a\x1b[0m\n"), "a[0m\n")

if __name__ == "__main__":
    unittest.main()
