"""Jellyfin is told about changed videos, and its problems never fail a job."""

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import logging
import threading

import pytest

from sidecar.jellyfin import Jellyfin
from tests.test_engine import setup


@pytest.fixture
def server():
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append((self.path, self.headers["Authorization"], body))
            self.send_response(204)
            self.end_headers()

        def log_message(self, *args):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, args=(0.02,), daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}", received
    http.shutdown()
    http.server_close()


def connect(engine, url):
    engine.config.jellyfin_url = url
    engine.config.jellyfin_api_key = "key"
    engine.jellyfin = Jellyfin(engine.config)


def test_changed_video_is_reported_once(tmp_path, server):
    """The video path is translated; a replay without changes stays silent."""
    url, received = server
    engine, event, subtitle, api = setup(tmp_path)
    connect(engine, url)
    engine.config.jellyfin_paths = {str(api.library): "/media/anime"}
    engine.process(event)
    engine.process(event)
    update = {"Path": f"/media/anime/{api.video.name}", "UpdateType": "Modified"}
    assert received == [
        ("/Library/Media/Updated", 'MediaBrowser Token="key"', {"Updates": [update]})
    ]


def test_dry_run_does_not_call_jellyfin(tmp_path, server):
    url, received = server
    engine, event, subtitle, api = setup(tmp_path, dry_run=True)
    connect(engine, url)
    engine.process(event)
    assert not received


def test_unavailable_jellyfin_does_not_fail_the_job(tmp_path, caplog):
    engine, event, subtitle, api = setup(tmp_path)
    connect(engine, "http://user:secret@127.0.0.1:1")
    with caplog.at_level(logging.WARNING):
        assert engine.process(event)["linked"]
    assert "jellyfin: refresh failed" in caplog.text and "secret" not in caplog.text
