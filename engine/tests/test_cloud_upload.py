"""Tests for generic HTTP/HTTPS cloud uploads (cloud.method = "api").

Every test talks only to a local loopback server inside the test process and
reads only temporary folders. Nothing touches a real card, drive, or service.
"""

from __future__ import annotations

import hashlib
import http.server
import json
import os
import random
import sqlite3
import threading
from pathlib import Path
from typing import Any

import pytest

from helpers import FakeAdapter, FakeReader
from muninn import cli
from muninn.config import Settings, unknown_keys
from muninn.engine import Engine
from muninn.errors import ConfigError
from muninn.model import Meta

SECRET = "tok-super-secret-value-for-tests-98765"


class _MockCloudServer:
    """Thread-safe loopback HTTP server supporting presigned and direct uploads."""

    def __init__(self, *, require_auth: bool = True):
        self.require_auth = require_auth
        self.lock = threading.Lock()
        self.presign_calls: list[dict[str, Any]] = []
        self.put_calls: list[dict[str, Any]] = []
        self.complete_calls: list[dict[str, Any]] = []
        self.direct_calls: list[dict[str, Any]] = []
        self.objects: dict[str, bytes] = {}
        self.fail_presign_status: int | None = None
        self.fail_put_status: int | None = None
        self.fail_put_on_call: set[int] = set()
        self.return_put_headers: dict[str, str] = {}
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), self._make_handler())
        self.port = self.httpd.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def _authorized(self, headers) -> bool:
        if not self.require_auth:
            return True
        return headers.get("Authorization") == f"Bearer {SECRET}"

    def _send_json(self, handler, status: int, body: dict[str, Any]) -> None:
        raw = json.dumps(body).encode("utf-8")
        handler.send_response(status)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(raw)))
        handler.end_headers()
        handler.wfile.write(raw)

    def _make_handler(self):
        srv = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002 - silence test logs
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                if self.path == "/api/upload/presign":
                    if srv.fail_presign_status is not None:
                        srv._send_json(self, srv.fail_presign_status,
                                       {"error": f"bad token {SECRET}"})
                        return
                    if not srv._authorized(self.headers):
                        srv._send_json(self, 401, {"error": "unauthorized"})
                        return
                    payload = json.loads(body.decode("utf-8"))
                    key = f"uploads/{payload['filename']}"
                    with srv.lock:
                        srv.presign_calls.append({"headers": dict(self.headers), "payload": payload})
                    resp: dict[str, Any] = {
                        "uploadUrl": f"{srv.base}/storage/{payload['filename']}",
                        "key": key,
                    }
                    if srv.return_put_headers:
                        resp["headers"] = dict(srv.return_put_headers)
                    srv._send_json(self, 200, resp)
                    return
                if self.path == "/api/upload/complete":
                    if not srv._authorized(self.headers):
                        srv._send_json(self, 401, {"error": "unauthorized"})
                        return
                    payload = json.loads(body.decode("utf-8"))
                    with srv.lock:
                        srv.complete_calls.append({"headers": dict(self.headers), "payload": payload})
                    srv._send_json(self, 200, {"ok": True, "key": payload.get("key")})
                    return
                if self.path == "/api/upload/direct":
                    if not srv._authorized(self.headers):
                        srv._send_json(self, 401, {"error": "unauthorized"})
                        return
                    with srv.lock:
                        srv.direct_calls.append({
                            "headers": dict(self.headers),
                            "body": body,
                        })
                        n = len(srv.direct_calls)
                    srv._send_json(self, 200, {"key": f"direct/file-{n}"})
                    return
                srv._send_json(self, 404, {"error": "not found"})

            def do_PUT(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                if self.path.startswith("/storage/"):
                    with srv.lock:
                        call_num = len(srv.put_calls) + 1
                        srv.put_calls.append({
                            "path": self.path,
                            "headers": dict(self.headers),
                            "size": len(body),
                        })
                        if srv.fail_put_status is not None or call_num in srv.fail_put_on_call:
                            status = srv.fail_put_status or 500
                        else:
                            status = 200
                            srv.objects[self.path] = body
                    if status != 200:
                        srv._send_json(self, status, {"error": "storage error"})
                        return
                    self.send_response(200)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if self.path == "/api/upload/direct":
                    if not srv._authorized(self.headers):
                        srv._send_json(self, 401, {"error": "unauthorized"})
                        return
                    with srv.lock:
                        srv.direct_calls.append({
                            "headers": dict(self.headers),
                            "body": body,
                        })
                    srv._send_json(self, 200, {"key": f"raw/{self.headers.get('X-File-Name')}"})
                    return
                srv._send_json(self, 404, {"error": "not found"})

        return Handler


@pytest.fixture
def cloud_srv():
    srv = _MockCloudServer()
    yield srv
    srv.close()


def _make_card(root: Path, files: dict[str, bytes]) -> Path:
    dcim = root / "DCIM" / "100TEST"
    dcim.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (dcim / name).write_bytes(content)
    return root


def _sample_files(seed: int = 7) -> dict[str, bytes]:
    rng = random.Random(seed)
    return {
        "IMG_0001.JPG": rng.randbytes(40_000),
        "IMG_0002.JPG": rng.randbytes(55_000),
        "IMG_0003.ARW": rng.randbytes(80_000),
    }


def _presigned_settings(work: Path, srv: _MockCloudServer, **api_overrides) -> Settings:
    api: dict[str, Any] = {
        "mode": "presigned",
        "presign_url": f"{srv.base}/api/upload/presign",
        "complete_url": f"{srv.base}/api/upload/complete",
        "auth_env": "TEST_CLOUD_TOKEN",
    }
    api.update(api_overrides)
    return Settings({
        "working_drive": {"path": str(work)},
        "cloud": {"method": "api", "api": api},
    })


def _make_engine(tmp_path: Path, settings: Settings, reader=None) -> tuple[Engine, FakeAdapter]:
    adapter = FakeAdapter()
    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    adapter.add("WORK", work, "vol-work-1")
    engine = Engine(data_dir=tmp_path / "data", adapter=adapter, settings=settings,
                    reader=reader or FakeReader())
    return engine, adapter


def test_presigned_three_step_upload_and_no_auth_leak_to_storage(tmp_path, cloud_srv):
    files = _sample_files()
    card = _make_card(tmp_path / "card", files)
    settings = _presigned_settings(tmp_path / "work", cloud_srv)
    assert unknown_keys(settings.to_json()) == []
    assert settings.issues() == []
    cloud_srv.return_put_headers = {"x-amz-acl": "private"}

    engine, _ = _make_engine(tmp_path, settings)
    try:
        scan = engine.scan(card)
        plan = engine.plan_upload(scan)
        assert plan.summary()["summary"]["to_upload"] == 3
        assert cloud_srv.presign_calls == []            # dry run makes zero HTTP calls

        before_mtimes = {n: (card / "DCIM/100TEST" / n).stat().st_mtime_ns for n in files}
        result = engine.run_upload(plan, environ={"TEST_CLOUD_TOKEN": SECRET})
        assert result["state"] == "completed" and result["done"] == 3 and result["failed"] == 0
        assert result["card_copy"] is None

        # Presign payloads preserve integer fileSize and receive auth header.
        for call in cloud_srv.presign_calls:
            assert call["headers"]["Authorization"] == f"Bearer {SECRET}"
            assert isinstance(call["payload"]["fileSize"], int)
            assert call["payload"]["contentType"] in ("image/jpeg", "application/octet-stream")

        # Storage PUT receives exact bytes and presign headers, NEVER API Authorization.
        for call in cloud_srv.put_calls:
            assert "Authorization" not in call["headers"]
            assert call["headers"].get("x-amz-acl") == "private"
        for name, raw in files.items():
            assert cloud_srv.objects[f"/storage/{name}"] == raw

        # Complete receives exact remote key, sha256, and API Authorization.
        by_name = {c["payload"]["filename"]: c for c in cloud_srv.complete_calls}
        for name, raw in files.items():
            assert by_name[name]["headers"]["Authorization"] == f"Bearer {SECRET}"
            assert by_name[name]["payload"]["key"] == f"uploads/{name}"
            assert by_name[name]["payload"]["sha256"] == hashlib.sha256(raw).hexdigest()

        # Source card files were never modified.
        after_mtimes = {n: (card / "DCIM/100TEST" / n).stat().st_mtime_ns for n in files}
        assert after_mtimes == before_mtimes

        # Secret token never appears in settings, ledger, or receipt CSV.
        for path in [tmp_path / "data" / "ledger.sqlite", Path(result["receipt"])]:
            assert SECRET.encode() not in path.read_bytes()
    finally:
        engine.close()


def test_direct_multipart_and_raw_uploads(tmp_path, cloud_srv):
    files = {"IMG_0001.JPG": b"jpeg-bytes-" * 500}
    card = _make_card(tmp_path / "card", files)
    settings = Settings({
        "working_drive": {"path": str(tmp_path / "work")},
        "cloud": {
            "method": "api",
            "api": {
                "mode": "direct",
                "method": "POST",
                "body": "multipart",
                "file_field": "photo",
                "upload_url": f"{cloud_srv.base}/api/upload/direct",
                "auth_env": "TEST_CLOUD_TOKEN",
                "extra_fields": {"sha256": "{sha256}", "size": "{size}"},
            },
        },
    })
    engine, _ = _make_engine(tmp_path, settings)
    try:
        scan = engine.scan(card)
        res = engine.run_upload(engine.plan_upload(scan), environ={"TEST_CLOUD_TOKEN": SECRET})
        assert res["state"] == "completed" and res["done"] == 1
        call = cloud_srv.direct_calls[0]
        assert call["headers"]["Authorization"] == f"Bearer {SECRET}"
        assert "multipart/form-data; boundary=" in call["headers"]["Content-Type"]
        assert files["IMG_0001.JPG"] in call["body"]
        assert hashlib.sha256(files["IMG_0001.JPG"]).hexdigest().encode() in call["body"]
        assert b'name="photo"; filename="IMG_0001.JPG"' in call["body"]
    finally:
        engine.close()

    # Direct raw PUT mode sends X-File-Name and X-File-SHA256.
    cloud_srv.direct_calls.clear()
    raw_settings = Settings({
        "working_drive": {"path": str(tmp_path / "work2")},
        "cloud": {
            "method": "api",
            "api": {
                "mode": "direct",
                "method": "PUT",
                "body": "raw",
                "upload_url": f"{cloud_srv.base}/api/upload/direct",
                "auth_env": "TEST_CLOUD_TOKEN",
            },
        },
    })
    engine2, _ = _make_engine(tmp_path / "e2", raw_settings)
    (tmp_path / "e2").mkdir(exist_ok=True)
    try:
        scan = engine2.scan(card)
        res = engine2.run_upload(engine2.plan_upload(scan), environ={"TEST_CLOUD_TOKEN": SECRET})
        assert res["state"] == "completed" and res["done"] == 1
        call = cloud_srv.direct_calls[0]
        assert call["body"] == files["IMG_0001.JPG"]
        assert call["headers"]["X-File-Name"] == "IMG_0001.JPG"
        assert call["headers"]["X-File-SHA256"] == hashlib.sha256(files["IMG_0001.JPG"]).hexdigest()
    finally:
        engine2.close()


def test_dedup_is_scoped_per_endpoint_and_supports_all_override(tmp_path, cloud_srv):
    files = _sample_files()
    card = _make_card(tmp_path / "card", files)
    settings = _presigned_settings(tmp_path / "work", cloud_srv)
    engine, _ = _make_engine(tmp_path, settings)
    try:
        scan = engine.scan(card)
        first = engine.run_upload(engine.plan_upload(scan), environ={"TEST_CLOUD_TOKEN": SECRET})
        assert first["done"] == 3

        second_plan = engine.plan_upload(scan)
        assert second_plan.summary()["summary"]["to_upload"] == 0
        assert second_plan.summary()["summary"]["already_uploaded"] == 3

        override = engine.plan_upload(scan, include_all=True)
        assert override.summary()["summary"]["to_upload"] == 3

        # Different endpoint URL gets its own dedup namespace.
        other_srv = _MockCloudServer()
        try:
            engine.settings = _presigned_settings(tmp_path / "work", other_srv)
            other_plan = engine.plan_upload(scan)
            assert other_plan.summary()["summary"]["to_upload"] == 3
        finally:
            other_srv.close()
    finally:
        engine.close()


def test_filters_picks_extensions_and_max_size(tmp_path, cloud_srv):
    files = {
        "PICK.JPG": b"HDR-PICK-0000001" + b"a" * 20_000,
        "UNRATED.JPG": b"HDR-UNRATED-0002" + b"b" * 20_000,
        "REJECTED.JPG": b"HDR-REJECTED-003" + b"c" * 20_000,
        "RAW.ARW": b"HDR-RAW-00000004" + b"d" * 20_000,
        "HUGE.JPG": b"HDR-HUGE-0000005" + b"e" * 300_000,
    }
    card = _make_card(tmp_path / "card", files)
    reader = FakeReader()
    reader.by_header = {
        b"HDR-PICK-0000001": Meta(rating=5),
        b"HDR-UNRATED-0002": Meta(rating=0),
        b"HDR-REJECTED-003": Meta(rating=-1),
        b"HDR-RAW-00000004": Meta(rating=5),
        b"HDR-HUGE-0000005": Meta(rating=5),
    }
    settings = _presigned_settings(
        tmp_path / "work",
        cloud_srv,
        picks_only=True,
        extensions=["JPG", "PNG"],
        max_file_mb=0.1,
    )
    engine, _ = _make_engine(tmp_path, settings, reader=reader)
    try:
        plan = engine.plan_upload(engine.scan(card))
        by_name = {i.filename: i for i in plan.items}
        assert by_name["PICK.JPG"].action == "upload"
        assert by_name["UNRATED.JPG"].status == "not_pick"
        assert by_name["REJECTED.JPG"].status == "not_pick"
        assert by_name["RAW.ARW"].status == "filtered_ext"
        assert by_name["HUGE.JPG"].status == "too_large"
        res = engine.run_upload(plan, environ={"TEST_CLOUD_TOKEN": SECRET})
        assert res["done"] == 1 and list(cloud_srv.objects) == ["/storage/PICK.JPG"]
    finally:
        engine.close()


def test_interrupted_upload_resumes_only_remaining_files(tmp_path, cloud_srv):
    files = _sample_files()
    card = _make_card(tmp_path / "card", files)
    settings = _presigned_settings(tmp_path / "work", cloud_srv)
    cloud_srv.fail_put_on_call = {2}
    engine, _ = _make_engine(tmp_path, settings)
    try:
        scan = engine.scan(card)
        first = engine.run_upload(engine.plan_upload(scan), environ={"TEST_CLOUD_TOKEN": SECRET})
        assert first["state"] == "completed_with_errors"
        assert first["done"] == 2 and first["failed"] == 1

        # Resume retries only the failed item and never re-uploads the 2 completed ones.
        cloud_srv.fail_put_on_call.clear()
        calls_before = len(cloud_srv.complete_calls)
        resumed = engine.resume(first["id"], environ={"TEST_CLOUD_TOKEN": SECRET})
        assert resumed["state"] == "completed" and resumed["done"] == 3 and resumed["failed"] == 0
        assert len(cloud_srv.complete_calls) == calls_before + 1
    finally:
        engine.close()


def test_auth_failure_stops_immediately_without_hammering_or_leaking_secret(tmp_path, cloud_srv):
    files = _sample_files()
    card = _make_card(tmp_path / "card", files)
    settings = _presigned_settings(tmp_path / "work", cloud_srv)
    cloud_srv.fail_presign_status = 401
    engine, _ = _make_engine(tmp_path, settings)
    try:
        res = engine.run_upload(engine.plan_upload(engine.scan(card)),
                                environ={"TEST_CLOUD_TOKEN": SECRET})
        assert res["state"] == "interrupted" and res["reason_code"] == "upload_auth"
        assert res["done"] == 0 and res["failed"] == 1
        assert SECRET not in res["reason"]
        assert SECRET not in res["failures"][0]["reason"]
        assert len(cloud_srv.complete_calls) == 0
        assert len(cloud_srv.put_calls) == 0
    finally:
        engine.close()


def test_config_and_url_security_guards(tmp_path):
    bad_http = Settings({
        "working_drive": {"path": str(tmp_path)},
        "cloud": {"method": "api", "api": {"presign_url": "http://example.com/presign"}},
    })
    assert any(i["field"] == "cloud.api.presign_url" for i in bad_http.issues())

    allowed_http = Settings({
        "working_drive": {"path": str(tmp_path)},
        "cloud": {"method": "api", "api": {
            "presign_url": "http://example.com/presign",
            "allow_insecure_http": True,
        }},
    })
    assert allowed_http.issues() == []

    crlf = Settings({
        "working_drive": {"path": str(tmp_path)},
        "cloud": {"method": "api", "api": {
            "presign_url": "https://example.com/presign",
            "headers": {"X-Bad": "ok\r\nInjected: 1"},
        }},
    })
    assert any(i["code"] == "header" for i in crlf.issues())

    # Missing auth env var fails fast before creating any session in the ledger.
    srv = _MockCloudServer()
    try:
        card = _make_card(tmp_path / "card", {"A.JPG": b"123456"})
        settings = _presigned_settings(tmp_path / "work", srv)
        engine, _ = _make_engine(tmp_path, settings)
        try:
            with pytest.raises(ConfigError, match="TEST_CLOUD_TOKEN"):
                engine.run_upload(engine.plan_upload(engine.scan(card)), environ={})
            assert engine.ledger.sessions() == []
        finally:
            engine.close()
    finally:
        srv.close()


def test_cloud_upload_never_makes_card_safe_to_format(tmp_path, cloud_srv):
    files = _sample_files()
    card = _make_card(tmp_path / "card", files)
    settings = _presigned_settings(tmp_path / "work", cloud_srv)
    engine, _ = _make_engine(tmp_path, settings)
    try:
        scan = engine.scan(card)
        res = engine.run_upload(engine.plan_upload(scan), environ={"TEST_CLOUD_TOKEN": SECRET})
        assert res["state"] == "completed" and res["done"] == 3
        report = engine.safe_to_format(scan)
        assert report["safe"] is False
        assert report["counts"]["covered"] == 0
        assert report["counts"]["never_imported"] == 3
    finally:
        engine.close()


def test_cli_upload_dry_run_and_execute(tmp_path, cloud_srv, monkeypatch, capsys):
    files = {
        "A.JPG": b"x" * 10_000,
        "B.JPG": b"y" * 10_000,
    }
    card = _make_card(tmp_path / "card", files)
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    settings = _presigned_settings(tmp_path / "work", cloud_srv)
    (data_dir / "settings.json").write_text(json.dumps(settings.to_json()), encoding="utf-8")
    monkeypatch.setenv("TEST_CLOUD_TOKEN", SECRET)

    rc = cli.main(["--data-dir", str(data_dir), "upload", str(card), "--json"])
    assert rc == 0
    plan_out = json.loads(capsys.readouterr().out)
    assert plan_out["summary"]["to_upload"] == 2
    assert cloud_srv.presign_calls == []

    rc = cli.main(["--data-dir", str(data_dir), "upload", str(card), "--yes"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "do not count toward Safe to format" in out
    assert len(cloud_srv.objects) == 2

    # Ensure settings.json and ledger contain no secret bytes.
    assert SECRET not in (data_dir / "settings.json").read_text(encoding="utf-8")
    db = sqlite3.connect(data_dir / "ledger.sqlite")
    dump = "\n".join(db.iterdump())
    db.close()
    assert SECRET not in dump
