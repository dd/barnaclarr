from io import BytesIO
import json
import sqlite3

import pytest

from sidecar.config import Config
from sidecar.server import describe_error, handler_class
from sidecar.state import MAX_ATTEMPTS, State


class FakeSocket:
    """Exercise HTTP parsing in memory, without opening sockets or making requests."""

    def __init__(self, content):
        self.input = BytesIO(content)
        self.output = b""

    def makefile(self, mode, *args):
        return self.input

    def sendall(self, data):
        self.output += data

    def settimeout(self, timeout):
        pass


def request(
    tmp_path, payload, authorization="Bearer " + "x" * 32, length=None, path="/webhook/sonarr"
):
    token = tmp_path / "token"
    token.write_text("x" * 32)
    config = Config(
        [tmp_path / "downloads"],
        [tmp_path / "library"],
        tmp_path / "fonts",
        tmp_path / "db",
        webhook_token_file=token,
    )
    body = json.dumps(payload).encode()
    headers = f"POST {path} HTTP/1.0\r\nAuthorization: {authorization}\r\nContent-Length: {length if length is not None else len(body)}\r\n\r\n".encode()
    sock = FakeSocket(headers + body)
    handler_class(config)(sock, ("127.0.0.1", 0), None)
    return config, sock.output


def test_authentication_before_queue(tmp_path):
    """Unauthorized events receive 401 and never create the database."""
    config, output = request(tmp_path, {"eventType": "Test"}, authorization="wrong")
    assert b"401" in output
    assert not config.database.exists()


def test_test_event_no_database(tmp_path):
    """Sonarr's Test webhook succeeds without paths or filesystem mutation."""
    config, output = request(tmp_path, {"eventType": "Test"})
    assert b"200" in output
    assert not config.database.exists()


def test_event_persisted_before_accepted(tmp_path):
    """202 means the import event has already been committed to SQLite."""
    config, output = request(tmp_path, {"eventType": "Rename", "series": {"id": 1}})
    assert b"202" in output
    state = State(config.database)
    assert json.loads(state.next_job()["payload"])["series"]["id"] == 1
    state.close()


@pytest.mark.parametrize(
    "payload,length,status",
    [
        ([], None, b"400"),
        ({"eventType": "Download"}, None, b"400"),
        ({"eventType": "Test"}, 1024 * 1024 + 1, b"413"),
    ],
)
def test_invalid_request(tmp_path, payload, length, status):
    """Malformed event envelopes and oversized bodies fail before persistence."""
    config, output = request(tmp_path, payload, length=length)
    assert status in output
    assert not config.database.exists()


def test_failed_job_retry_and_recovery(tmp_path):
    """Interrupted jobs recover, and retry exhaustion retains a failed event."""
    state = State(tmp_path / "db")
    state.enqueue({"eventType": "Rename"})
    job = state.next_job()
    state.recover()
    assert state.next_job()["id"] == job["id"]
    job["attempts"] = MAX_ATTEMPTS - 1
    state.finish(job, "PermissionError")
    assert state.next_job() is None
    row = state.db.execute("SELECT status,error FROM jobs").fetchone()
    assert tuple(row) == ("failed", "PermissionError")
    state.close()


def test_requeue_by_id_failed_and_dry_run(tmp_path):
    """Retry picks chosen ids, every failed job or every dry-run job, never live ones."""
    state = State(tmp_path / "db")
    for _ in range(5):
        state.enqueue({"eventType": "Download"})
    outcomes = [("failed", False), ("done", True), ("done", False), ("done", True)]
    for error, dry_run in outcomes:
        job = state.next_job()
        job["attempts"] = MAX_ATTEMPTS - 1
        state.finish(job, "OSError" if error == "failed" else None, dry_run=dry_run)
    assert state.requeue(failed=True) == [1]
    assert state.requeue(dry_run=True) == [2, 4]
    assert state.requeue([3, 5]) == [3, 5]  # 5 waits for an attempt, now it runs at once
    assert state.requeue(dry_run=True) == []
    rows = state.db.execute("SELECT status,attempts,dry_run,error FROM jobs").fetchall()
    assert {tuple(row) for row in rows} == {("queued", 0, 0, None)}
    state.next_job()
    assert state.requeue([1]) == []  # a running job is left alone
    state.close()


def test_jobs_list_names_app_and_event(tmp_path):
    from sidecar.__main__ import list_jobs

    state = State(tmp_path / "db")
    state.enqueue(
        {"eventType": "Download", "_app": "radarr", "movie": {"title": "Akira", "year": 1988}}
    )
    state.enqueue({"eventType": "Rename", "series": {"title": "Pluto"}})
    assert list_jobs(state) == [
        {
            "id": 2,
            "app": "sonarr",
            "event": "Rename Pluto",
            "status": "queued",
            "attempts": 0,
            "dry_run": 0,
            "error": None,
        },
        {
            "id": 1,
            "app": "radarr",
            "event": "Download Akira (1988)",
            "status": "queued",
            "attempts": 0,
            "dry_run": 0,
            "error": None,
        },
    ]
    job = state.next_job()
    job["attempts"] = MAX_ATTEMPTS - 1
    state.finish(job, "OSError")
    assert [j["id"] for j in list_jobs(state, statuses=["queued"])] == [2]
    assert [j["id"] for j in list_jobs(state, statuses=["queued", "failed"])] == [2, 1]
    assert [j["id"] for j in list_jobs(state, app="radarr")] == [1]
    assert [j["id"] for j in list_jobs(state, limit=1)] == [2]
    state.close()


def test_job_error_keeps_message_and_masks_url_credentials():
    """Failed jobs say what went wrong without leaking URL credentials."""
    from urllib.error import URLError

    from sidecar.config import UnsafePath

    error = describe_error(UnsafePath("Outside allowed roots: /mnt/media/x"))
    assert error == "UnsafePath: Outside allowed roots: /mnt/media/x"
    masked = describe_error(URLError("http://user:secret@sonarr:8989/api refused"))
    assert "secret" not in masked and "***@sonarr" in masked


def test_queued_event_is_logged_instead_of_http_status(tmp_path, caplog):
    """The log says what was queued; the access log stays at DEBUG."""
    import logging

    with caplog.at_level(logging.INFO):
        request(
            tmp_path,
            {"eventType": "Download", "series": {"id": 1, "title": "Kaiba"}, "episodes": []},
        )
        request(tmp_path, {"eventType": "Test"}, authorization="wrong")
    messages = [r.getMessage() for r in caplog.records]
    assert messages == [
        "[sonarr] job=1 queued: Download Kaiba",
        "[sonarr] webhook rejected: missing or wrong Authorization header",
    ]


@pytest.mark.parametrize(
    "payload,app",
    [
        ({"_app": "radarr", "movie": {"id": 1}}, "radarr"),
        ({"_app": "sonarr", "series": {"id": 1}}, "sonarr"),
        ({"movie": {"id": 1}}, "radarr"),
        ({"series": {"id": 1}}, "sonarr"),
    ],
)
def test_event_app_for_new_and_older_jobs(payload, app):
    """Queued jobs carry their sender; jobs queued before Radarr support are Sonarr's."""
    from sidecar.engine import event_app

    assert event_app(payload) == app


def test_worker_failure_is_tagged_with_app(tmp_path, caplog):
    import logging
    import threading

    from sidecar.server import worker

    config, _ = request(
        tmp_path, {"eventType": "Download", "movie": {"id": 7}}, path="/webhook/radarr"
    )
    stop = threading.Event()

    class StopAfterOne(logging.Handler):
        def emit(self, record):
            if "failed" in record.getMessage():
                stop.set()

    handler = StopAfterOne()
    logging.getLogger("sidecar.server").addHandler(handler)
    try:
        with caplog.at_level(logging.ERROR, logger="sidecar.server"):
            worker(config, stop)
    finally:
        logging.getLogger("sidecar.server").removeHandler(handler)
    assert (
        caplog.records[0]
        .getMessage()
        .startswith("[radarr] job=1 attempt=1 failed: ValueError: Radarr event received")
    )


def get_health(config, health):
    sock = FakeSocket(b"GET /health HTTP/1.0\r\n\r\n")
    handler_class(config, health)(sock, ("127.0.0.1", 0), None)
    return sock.output


def test_worker_survives_database_error_and_health_reports_it(tmp_path, monkeypatch):
    """A failing database turns /health 503; the worker recovers and runs the queue."""
    import threading

    from sidecar.server import Health, worker

    config, _ = request(tmp_path, {"eventType": "Rename", "series": {"id": 1}})
    stop, health, during = threading.Event(), Health(), []
    original, wait = State.next_job, stop.wait
    calls = []

    def next_job(self):
        calls.append(1)
        if len(calls) == 1:
            raise sqlite3.OperationalError("disk I/O error")
        if len(calls) == 3:
            stop.set()
        return original(self)

    def record(timeout):
        during.append(get_health(config, health))
        return wait(0)

    monkeypatch.setattr(State, "next_job", next_job)
    monkeypatch.setattr(stop, "wait", record)
    worker(config, stop, health)
    assert b"503" in during[0]
    assert b"200" in get_health(config, health)
    state = State(config.database)
    assert state.db.execute("SELECT attempts FROM jobs").fetchone()[0] == 1
    state.close()


def test_corrupt_queued_payload_fails_only_its_job(tmp_path):
    """An unreadable payload is a failed attempt, not a crash of the worker."""
    import threading

    from sidecar.server import Health, _work

    config, _ = request(tmp_path, {"eventType": "Rename", "series": {"id": 1}})
    state = State(config.database)
    state.db.execute("UPDATE jobs SET payload='{'")
    state.db.commit()
    stop = threading.Event()
    stop.wait = lambda timeout: stop.set()
    _work(config, stop, Health())
    assert "JSONDecodeError" in state.db.execute("SELECT error FROM jobs").fetchone()[0]
    state.close()


def test_health_command_uses_configured_port(tmp_path, monkeypatch, capsys):
    """`barnaclarr health` asks the port the server listens on and fails on 503."""
    from http.server import HTTPServer
    import sys
    import threading

    from sidecar.__main__ import main
    from sidecar.server import Health

    config, _ = request(tmp_path, {"eventType": "Test"})
    health = Health()
    server = HTTPServer(("127.0.0.1", 0), handler_class(config, health))
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    for name, value in {
        "DOWNLOAD_ROOTS": tmp_path / "downloads",
        "LIBRARY_ROOTS": tmp_path / "library",
        "FONT_ROOT": tmp_path / "fonts",
        "SONARR_URL": "http://sonarr:8989",
        "PORT": server.server_port,
        "LOG_LEVEL": "",  # Compose passes unset variables as empty.
    }.items():
        monkeypatch.setenv("BARNACLARR_" + name, str(value))
    monkeypatch.setattr(sys, "argv", ["barnaclarr", "health"])
    try:
        with pytest.raises(SystemExit) as healthy:
            main()
        health.ok = False
        with pytest.raises(SystemExit) as failing:
            main()
    finally:
        server.shutdown()
        server.server_close()
    assert (healthy.value.code, failing.value.code) == (0, 1)
    assert "503" in capsys.readouterr().out


def test_sigterm_stops_the_server_cleanly(tmp_path):
    """`docker stop` ends the server with code 0 instead of a kill after the timeout."""
    import os
    from pathlib import Path
    import socket
    import subprocess
    import sys
    import time
    from urllib.request import urlopen

    root = tmp_path.resolve()
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    env = {
        **os.environ,
        "BARNACLARR_DOWNLOAD_ROOTS": str(root / "downloads"),
        "BARNACLARR_LIBRARY_ROOTS": str(root / "library"),
        "BARNACLARR_FONT_ROOT": str(root / "fonts"),
        "BARNACLARR_DATABASE": str(root / "state.db"),
        "BARNACLARR_SONARR_URL": "http://127.0.0.1:1",
        "BARNACLARR_WEBHOOK_TOKEN": "x" * 32,
        "BARNACLARR_PORT": str(port),
    }
    process = subprocess.Popen(
        [sys.executable, "-m", "sidecar", "serve"], env=env, cwd=Path(__file__).parent.parent
    )
    try:
        for _ in range(100):
            try:
                urlopen(f"http://127.0.0.1:{port}/health", timeout=1).close()
                break
            except OSError:
                time.sleep(0.1)
        process.terminate()
        assert process.wait(timeout=10) == 0
    finally:
        process.kill()


def test_retries_outlast_a_long_restart(tmp_path, monkeypatch):
    """Attempts are spread over about four hours before the job is given up."""
    clock = [1000.0]
    monkeypatch.setattr("sidecar.state.time.time", lambda: clock[0])
    state = State(tmp_path / "db")
    state.enqueue({"eventType": "Rename"})
    attempts = 0
    while job := state.next_job():
        attempts += 1
        state.finish(job, "URLError")
        clock[0] = state.db.execute("SELECT next_attempt FROM jobs").fetchone()[0]
    assert attempts == MAX_ATTEMPTS
    assert 4 * 3600 < clock[0] - 1000 < 6 * 3600
    state.close()
