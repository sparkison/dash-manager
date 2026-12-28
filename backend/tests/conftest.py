import io
import json
import os
import socket
import tarfile
import tempfile
import uuid

os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["ADMIN_PASSWORD"] = "letmein"

import pytest  # noqa: E402

# A tiny app that needs no packages. It counts its starts in its data folder, like a migration would change it.
SERVER = """
import http.server, json, os, pathlib, sys
data = pathlib.Path(os.environ["DATA_DIR"])
file = data / "starts.txt"
file.write_text((file.read_text() if file.exists() else "") + "VERSION ")
if BROKEN:
    print("cannot start", flush=True)
    sys.exit(3)
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/api/summary":
            allowed = self.headers["Authorization"] == "Bearer " + os.environ["SUMMARY_TOKEN"]
            file = data / "summary.json"
            self.send_response((200 if file.exists() else 404) if allowed else 401); self.end_headers()
            self.wfile.write(file.read_bytes() if file.exists() else b"")
            return
        self.send_response(200); self.end_headers()
        self.wfile.write(json.dumps({"version": "VERSION", **os.environ}).encode())
    def log_message(self, *a): pass
print("ready", flush=True)
http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
"""


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def make_bundle(tmp_path):
    port = free_port()

    def make(version="v1", broken=False, extra=None, **manifest):
        files = {
            "dash-app.json": json.dumps({
                "schema": 1, "id": "tiny", "name": "Tiny", "version": version, "port": port,
                "command": ["python", "server.py", "{port}"], "private": True, **manifest}),
            "requirements.txt": "",
            "server.py": SERVER.replace("VERSION", version).replace("BROKEN", str(broken)),
            "static/favicon.svg": "<svg/>",
            **(extra or {}),
        }
        path = tmp_path / f"{uuid.uuid4().hex}.tar.gz"
        with tarfile.open(path, "w:gz") as tar:
            for name, text in files.items():
                info = tarfile.TarInfo(name)
                info.size = len(text.encode())
                tar.addfile(info, io.BytesIO(text.encode()))
        return path

    return make
