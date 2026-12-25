"""The small local web server shared by the setup page (start.py) and the app (app.py)."""

import json
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

UI = Path(__file__).resolve().parent / "ui"


class Server(ThreadingHTTPServer):
    # on Windows this option would let a second copy start on the same port
    allow_reuse_address = os.name != "nt"
    # connections that may wait on a busy computer; a browser opens more at once than the usual 5, and Windows refuses the rest
    request_queue_size = 128


class LocalHandler(BaseHTTPRequestHandler):
    server_version = "PhotoEnhancer"

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    def send_bytes(self, body: bytes, content_type: str, status=HTTPStatus.OK, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, data, status=HTTPStatus.OK):
        self.send_bytes(json.dumps(data, ensure_ascii=False).encode(), "application/json", status)

    def send_translation(self, path: str) -> bool:
        """The scripts that translate a page; False if the path is something else."""
        if path == "/i18n.js":
            script = (UI / "i18n.js").read_bytes()
        elif path == "/languages.js":  # every file in ui/lang/ is a language
            files = sorted((UI / "lang").glob("*.json"))
            script = f"const LANGUAGES = {json.dumps({file.stem: json.loads(file.read_text('utf-8')) for file in files})};".encode()
        else:
            return False
        self.send_bytes(script, "text/javascript; charset=utf-8")
        return True

    def fail(self, status, message: str):
        self.send_json({"error": message}, status)

    def route(self):
        url = urlparse(self.path)
        return url.path.rstrip("/") or "/", {k: v[0] for k, v in parse_qs(url.query).items()}

    def from_this_page(self) -> bool:
        """Other websites open in the browser must not read or change the photos."""
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        return (urlparse("//" + host).hostname in ("127.0.0.1", "localhost")
                and origin in (None, "http://" + host)
                # pictures, frames and links on other sites come without an Origin
                and self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin"))
