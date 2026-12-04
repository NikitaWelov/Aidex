import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from aidex import bootstrap
from aidex.config import Config


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("AIDEX_HOME", str(tmp_path / "home"))


def test_install_engine(tmp_path):
    archive = tmp_path / "e.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("ollama.exe", "x")
    log = []
    bootstrap.install_engine(log.append, lambda: False, archive.as_uri())
    assert bootstrap.engine_exe().exists() and any("100%" in l for l in log)
    bootstrap.install_engine(log.append, lambda: False, "file:///нет")   # уже стоит


def test_broken_archive_is_not_installed(tmp_path):
    archive = tmp_path / "e.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("readme", "x")
    with pytest.raises(bootstrap.SetupError):
        bootstrap.install_engine(lambda _: None, lambda: False, archive.as_uri())
    assert not bootstrap.engine_exe().exists()


@pytest.fixture
def server():
    state = {"models": [], "events": []}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"models": state["models"]}).encode())

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.end_headers()
            for event in state["events"]:
                self.wfile.write((json.dumps(event) + "\n").encode())

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    state["handler"] = Handler
    state["config"] = Config(ollama_url=f"http://127.0.0.1:{httpd.server_port}")
    yield state
    httpd.shutdown()


def test_pull(server):
    server["events"] = [{"status": "pulling", "total": 100, "completed": 50},
                        {"status": "success"}]
    log = []
    bootstrap.pull_model(server["config"], log.append, lambda: False)
    assert "50%" in log[0]


def test_pull_errors(server):
    server["events"] = [{"error": "нет такой модели"}]
    with pytest.raises(bootstrap.SetupError, match="нет такой"):
        bootstrap.pull_model(server["config"], lambda _: None, lambda: False)
    server["events"] = [{"status": "pulling"}]
    with pytest.raises(bootstrap.SetupError, match="прервалось"):
        bootstrap.pull_model(server["config"], lambda _: None, lambda: False)


def test_present_model_is_not_pulled(server):
    server["models"] = [{"name": "qwen3.5:4b"}]
    server["events"] = [{"error": "не должно вызываться"}]
    bootstrap.pull_model(server["config"], lambda _: None, lambda: False)


def test_delete_unused(server):
    deleted = []
    handler = server["handler"]

    def do_delete(self):
        deleted.append(json.loads(self.rfile.read(int(self.headers["Content-Length"])))["model"])
        self.send_response(200)
        self.end_headers()

    handler.do_DELETE = do_delete
    server["models"] = [{"name": "old:1b"}]
    with pytest.raises(bootstrap.SetupError):
        bootstrap.delete_unused_models(server["config"])
    server["models"] = [{"name": "qwen3.5:4b"}, {"name": "old:1b"}]
    assert bootstrap.delete_unused_models(server["config"]) == ["old:1b"] == deleted
