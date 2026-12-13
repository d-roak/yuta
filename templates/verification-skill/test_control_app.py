from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


class VerificationContract(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.script = self.directory / "control-app.py"
        shutil.copyfile(Path(__file__).with_name("control-app.py"), self.script)

    def command(self, command: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(self.script), command],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )

    def config(self, origin: str) -> None:
        settings = {
            "origin": origin,
            "devCommand": "dev",
            "testData": "seed",
            "auth": "test user",
        }
        (self.directory / "config.json").write_text(
            json.dumps(settings), encoding="utf-8"
        )

    def test_missing_config(self) -> None:
        self.assertEqual(self.command("doctor").returncode, 1)

    def test_remote_origin(self) -> None:
        self.config("https://example.org")
        self.assertEqual(self.command("doctor").returncode, 1)

    def test_configured_origin(self) -> None:
        self.config("http://localhost:3000")
        result = self.command("doctor")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["origin"], "http://localhost:3000")

    def test_local_runtime(self) -> None:
        class Handler(BaseHTTPRequestHandler):
            status = 200

            def do_GET(self) -> None:
                self.send_response(self.status)
                self.end_headers()
                self.wfile.write(b"ready")

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            self.config(f"http://127.0.0.1:{server.server_port}")
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                self.assertEqual(json.loads(self.command("home").stdout)["status"], 200)
                snapshot = json.loads(self.command("snapshot").stdout)
                self.assertEqual(
                    snapshot["sha256"], hashlib.sha256(b"ready").hexdigest()
                )
                Handler.status = 503
                self.assertEqual(self.command("snapshot").returncode, 1)
            finally:
                server.shutdown()
                thread.join()

    def test_unknown_command(self) -> None:
        self.assertEqual(self.command("unknown").returncode, 2)


if __name__ == "__main__":
    unittest.main(argv=["yuta verify-app test", *sys.argv[1:]])
