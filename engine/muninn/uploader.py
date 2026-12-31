"""Generic cloud upload over HTTP/HTTPS (Python standard library only).

Supports two endpoint styles configured under ``cloud.api`` when
``cloud.method`` is ``"api"``:

* ``presigned``: POST metadata JSON to ``presign_url``, stream the file to the
  returned signed URL (without forwarding API auth headers), and optionally
  POST completion metadata JSON to ``complete_url``.
* ``direct``: stream the file directly to ``upload_url`` as
  ``multipart/form-data`` or as a raw request body with ``X-File-Name`` and
  ``X-File-SHA256`` headers.

Auth tokens are always read from the environment variable named by
``cloud.api.auth_env`` and never written into settings, the ledger, receipts,
or error messages. Cloud uploads never count toward "Safe to format" (decision 8).
"""

from __future__ import annotations

import hashlib
import http.client
import json
import mimetypes
import os
import socket
import ssl
import time
import urllib.parse
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping

from .errors import Cancelled, ConfigError, SourceChanged, SourceGone, UploadAuthError, UploadError
from .hashing import ALGO, Opener, hash_file
from .model import Source, SourceFile

UPLOAD_CHUNK = 256 * 1024
ROLE_CLOUD = "cloud"
MODE_CLOUD_UPLOAD = "cloud_upload"
RETRYABLE_STATUSES = {429, 502, 503, 504}
MAX_RETRY_WAIT_S = 10.0
MAX_RESPONSE_BYTES = 1024 * 1024
_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}

_CONTENT_TYPES = {
    "JPG": "image/jpeg",
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
    "TIF": "image/tiff",
    "TIFF": "image/tiff",
    "HEIC": "image/heic",
    "HEIF": "image/heif",
    "HIF": "image/heif",
    "AVIF": "image/avif",
    "MP4": "video/mp4",
    "MOV": "video/quicktime",
    "M4V": "video/mp4",
}

ProgressFn = Callable[[int], None]
CancelFn = Callable[[], bool]


@dataclass
class UploadItem:
    rel: str
    filename: str
    size: int
    kind: str
    action: str          # "upload" | "skip"
    status: str          # "new" | "already_uploaded" | "not_pick" | "filtered_ext" | "too_large" | "unreadable"
    reason: str = ""
    file: SourceFile | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "rel": self.rel,
            "filename": self.filename,
            "size": self.size,
            "kind": self.kind,
            "action": self.action,
            "status": self.status,
            "reason": self.reason,
        }


@dataclass
class UploadPlan:
    source: Source
    endpoint: str
    target_key: str
    mode: str
    items: list[UploadItem] = field(default_factory=list)
    options: dict[str, Any] = field(default_factory=dict)

    @property
    def to_upload(self) -> list[UploadItem]:
        return [i for i in self.items if i.action == "upload"]

    def summary(self) -> dict[str, Any]:
        counts: dict[str, int] = {
            "total": len(self.items),
            "to_upload": 0,
            "bytes_to_upload": 0,
            "already_uploaded": 0,
            "not_pick": 0,
            "filtered_ext": 0,
            "too_large": 0,
            "unreadable": 0,
        }
        for it in self.items:
            if it.action == "upload":
                counts["to_upload"] += 1
                counts["bytes_to_upload"] += it.size
            elif it.status in counts:
                counts[it.status] += 1
        return {
            "mode": MODE_CLOUD_UPLOAD,
            "api_mode": self.mode,
            "endpoint": self.endpoint,
            "target_key": self.target_key,
            "source": self.source.to_json(),
            "ready": True,
            "options": dict(self.options),
            "summary": counts,
        }

    def to_json(self, with_items: bool = False) -> dict[str, Any]:
        out = self.summary()
        if with_items:
            out["items"] = [i.to_json() for i in self.items]
        return out


@dataclass
class UploadResult:
    remote_key: str
    sha256: str
    bytes_sent: int
    content_type: str
    status_code: int


def _check_header_safe(name: str, value: str, *, label: str) -> None:
    if "\r" in name or "\n" in name or "\r" in value or "\n" in value:
        raise ConfigError(f"{label} must not contain line breaks", ui_reason="cloud_header")


def validate_url(url: str, *, allow_insecure_http: bool = False) -> str:
    """Ensure an endpoint URL uses https (or loopback http, unless opted in)."""
    cleaned = str(url or "").strip()
    if not cleaned:
        raise ConfigError("Endpoint URL is empty", ui_reason="cloud_url")
    parsed = urllib.parse.urlsplit(cleaned)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    if not host or parsed.username is not None or parsed.password is not None:
        raise ConfigError("Endpoint URL must include a host and no embedded credentials",
                          ui_reason="cloud_url")
    if scheme == "https":
        return cleaned
    if scheme == "http" and (host in _LOOPBACK_HOSTS or allow_insecure_http):
        return cleaned
    raise ConfigError(
        "Endpoint URL must use https:// (plain http:// is allowed only for localhost "
        "or when cloud.api.allow_insecure_http is true)",
        ui_reason="cloud_url",
    )


def endpoint_url(api_cfg: Mapping[str, Any]) -> str:
    """Primary API URL for the configured upload mode."""
    mode = str(api_cfg.get("mode") or "presigned")
    key = "upload_url" if mode == "direct" else "presign_url"
    return str(api_cfg.get(key) or "").strip()


def target_key(api_cfg: Mapping[str, Any]) -> str:
    """Normalized ledger key scoping cloud deduplication to one endpoint."""
    raw = endpoint_url(api_cfg)
    if not raw:
        return ""
    parsed = urllib.parse.urlsplit(raw)
    path = parsed.path.rstrip("/") or "/"
    return f"api:{parsed.scheme.lower()}://{parsed.netloc.lower()}{path}"


def resolve_auth(api_cfg: Mapping[str, Any],
                 environ: Mapping[str, str] | None = None) -> tuple[str, str] | None:
    """Return ``(header_name, header_value)`` from ``auth_env``, or ``None``."""
    env_name = str(api_cfg.get("auth_env") or "").strip()
    if not env_name:
        return None
    env = os.environ if environ is None else environ
    token = env.get(env_name, "").strip()
    if not token:
        raise ConfigError(
            f"Environment variable {env_name!r} is not set for cloud upload authentication",
            ui_reason="cloud_auth_env",
            env=env_name,
        )
    header_name = str(api_cfg.get("auth_header") or "Authorization").strip()
    prefix = str(api_cfg.get("auth_prefix") if api_cfg.get("auth_prefix") is not None else "Bearer ")
    value = f"{prefix}{token}"
    _check_header_safe(header_name, value, label="cloud.api auth header")
    return header_name, value


def api_headers(api_cfg: Mapping[str, Any],
                environ: Mapping[str, str] | None = None) -> dict[str, str]:
    """Static headers plus optional auth header for API control endpoints only."""
    out: dict[str, str] = {}
    extra = api_cfg.get("headers") or {}
    if isinstance(extra, Mapping):
        for k, v in extra.items():
            ks, vs = str(k), str(v)
            _check_header_safe(ks, vs, label=f"cloud.api.headers[{ks!r}]")
            out[ks] = vs
    auth = resolve_auth(api_cfg, environ)
    if auth is not None:
        out[auth[0]] = auth[1]
    return out


def guess_content_type(name: str) -> str:
    ext = name.rsplit(".", 1)[1].upper() if "." in name.strip(".") else ""
    if ext in _CONTENT_TYPES:
        return _CONTENT_TYPES[ext]
    guessed, _ = mimetypes.guess_type(name)
    return guessed or "application/octet-stream"


def extract_dotted(data: Any, path: str) -> Any:
    """Walk dotted keys (e.g. ``"data.uploadUrl"``) across nested JSON objects."""
    cur = data
    for part in str(path or "").split("."):
        if not part:
            continue
        if isinstance(cur, Mapping) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def _has_placeholder(template: Mapping[str, Any], name: str) -> bool:
    token = "{" + name + "}"
    for val in template.values():
        if isinstance(val, str) and token in val:
            return True
    return False


def render_fields(template: Mapping[str, Any], values: Mapping[str, Any]) -> dict[str, Any]:
    """Render a JSON/form field map, preserving native types for exact placeholders."""
    out: dict[str, Any] = {}
    for key, val in template.items():
        if isinstance(val, str):
            stripped = val.strip()
            if (stripped.startswith("{") and stripped.endswith("}")
                    and stripped.count("{") == 1 and stripped.count("}") == 1
                    and stripped[1:-1] in values):
                out[str(key)] = values[stripped[1:-1]]
            else:
                try:
                    out[str(key)] = val.format(**values)
                except (KeyError, ValueError) as exc:
                    raise ConfigError(
                        f"Unknown placeholder in cloud.api field {key!r}: {exc}",
                        ui_reason="cloud_template",
                    ) from exc
        else:
            out[str(key)] = val
    return out


def _open_connection(url: str, timeout: float,
                     allow_insecure_http: bool) -> tuple[http.client.HTTPConnection, str]:
    safe = validate_url(url, allow_insecure_http=allow_insecure_http)
    parsed = urllib.parse.urlsplit(safe)
    host = parsed.hostname or ""
    port = parsed.port
    target = parsed.path or "/"
    if parsed.query:
        target = f"{target}?{parsed.query}"
    if parsed.scheme.lower() == "https":
        ctx = ssl.create_default_context()
        conn: http.client.HTTPConnection = http.client.HTTPSConnection(
            host, port or 443, timeout=timeout, context=ctx)
    else:
        conn = http.client.HTTPConnection(host, port or 80, timeout=timeout)
    return conn, target


def _retry_after(resp: http.client.HTTPResponse) -> float:
    raw = resp.getheader("Retry-After")
    if not raw:
        return 0.5
    try:
        return min(max(float(raw.strip()), 0.0), MAX_RETRY_WAIT_S)
    except ValueError:
        return 0.5


def _safe_body_snippet(data: bytes, secret: str) -> str:
    text = data[:512].decode("utf-8", errors="replace").strip()
    if secret:
        text = text.replace(secret, "[redacted]")
    return text.replace("\r", " ").replace("\n", " ")[:240]


def _check_status(status: int, body: bytes, label: str, secret: str) -> None:
    if 200 <= status < 300:
        return
    snippet = _safe_body_snippet(body, secret)
    detail = f": {snippet}" if snippet else ""
    if status in (401, 403):
        raise UploadAuthError(
            f"{label} rejected authentication (HTTP {status}){detail}",
            status=status,
        )
    raise UploadError(f"{label} failed (HTTP {status}){detail}", status=status)


def _secret_value(api_cfg: Mapping[str, Any], environ: Mapping[str, str] | None) -> str:
    env_name = str(api_cfg.get("auth_env") or "").strip()
    if not env_name:
        return ""
    env = os.environ if environ is None else environ
    return env.get(env_name, "").strip()


def _request_json(method: str, url: str, *, payload: Mapping[str, Any],
                  headers: Mapping[str, str], timeout: float,
                  allow_insecure_http: bool, label: str, secret: str) -> Any:
    encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req_headers = {
        **headers,
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Content-Length": str(len(encoded)),
    }
    for attempt in range(2):
        conn: http.client.HTTPConnection | None = None
        try:
            conn, target = _open_connection(url, timeout, allow_insecure_http)
            conn.request(method, target, body=encoded, headers=req_headers)
            resp = conn.getresponse()
            body = resp.read(MAX_RESPONSE_BYTES)
            if resp.status in RETRYABLE_STATUSES and attempt == 0:
                delay = _retry_after(resp)
                time.sleep(delay)
                continue
            _check_status(resp.status, body, label, secret)
            if not body.strip():
                return {}
            try:
                return json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise UploadError(f"{label} returned invalid JSON: {exc}") from exc
        except (UploadError, ConfigError):
            raise
        except (OSError, http.client.HTTPException, socket.timeout) as exc:
            if attempt == 0:
                time.sleep(0.5)
                continue
            raise UploadError(f"{label} connection failed: {exc}") from exc
        finally:
            if conn is not None:
                conn.close()
    raise UploadError(f"{label} failed after retry")


def _send_chunks(conn: http.client.HTTPConnection, path: Path, *, expected_size: int,
                 opener: Opener | None, progress: ProgressFn | None,
                 cancel: CancelFn | None) -> tuple[str, int]:
    digest = hashlib.new(ALGO)
    sent = 0
    try:
        fh = opener(path) if opener else open(path, "rb", buffering=0)
    except FileNotFoundError as exc:
        raise SourceGone(f"Source file disappeared: {path}") from exc
    try:
        while True:
            if cancel and cancel():
                raise Cancelled("stopped")
            buf = fh.read(UPLOAD_CHUNK)
            if not buf:
                break
            sent += len(buf)
            if sent > expected_size:
                raise SourceChanged(f"{path.name} grew while uploading")
            digest.update(buf)
            conn.send(buf)
            if progress:
                progress(len(buf))
    finally:
        fh.close()
    if sent != expected_size:
        raise SourceChanged(f"{path.name} changed size while uploading "
                            f"(expected {expected_size}, read {sent})")
    return digest.hexdigest(), sent


def _stream_raw(method: str, url: str, path: Path, *, size: int, content_type: str,
                headers: Mapping[str, str], timeout: float, allow_insecure_http: bool,
                opener: Opener | None, progress: ProgressFn | None, cancel: CancelFn | None,
                label: str, secret: str) -> tuple[str, int, int, bytes]:
    conn: http.client.HTTPConnection | None = None
    try:
        conn, target = _open_connection(url, timeout, allow_insecure_http)
        conn.putrequest(method, target)
        sent_header_keys: set[str] = set()
        for k, v in headers.items():
            _check_header_safe(str(k), str(v), label="upload header")
            conn.putheader(str(k), str(v))
            sent_header_keys.add(str(k).lower())
        if "content-type" not in sent_header_keys:
            conn.putheader("Content-Type", content_type)
        if "content-length" not in sent_header_keys:
            conn.putheader("Content-Length", str(size))
        conn.endheaders()
        sha, sent = _send_chunks(conn, path, expected_size=size, opener=opener,
                                 progress=progress, cancel=cancel)
        resp = conn.getresponse()
        body = resp.read(MAX_RESPONSE_BYTES)
        _check_status(resp.status, body, label, secret)
        return sha, sent, resp.status, body
    except (UploadError, ConfigError, Cancelled, SourceChanged, SourceGone):
        raise
    except (OSError, http.client.HTTPException, socket.timeout) as exc:
        raise UploadError(f"{label} connection failed: {exc}") from exc
    finally:
        if conn is not None:
            conn.close()


def _escape_form_param(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\r", " ").replace("\n", " ")


def _stream_multipart(method: str, url: str, path: Path, *, filename: str, size: int,
                      content_type: str, file_field: str, extra_fields: Mapping[str, Any],
                      headers: Mapping[str, str], timeout: float, allow_insecure_http: bool,
                      opener: Opener | None, progress: ProgressFn | None,
                      cancel: CancelFn | None, label: str,
                      secret: str) -> tuple[str, int, int, bytes]:
    boundary = f"----muninn-{uuid.uuid4().hex}"
    prefix_parts: list[bytes] = []
    for k, v in extra_fields.items():
        field_name = _escape_form_param(str(k))
        value_bytes = ("" if v is None else str(v)).encode("utf-8")
        prefix_parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{field_name}"\r\n\r\n'.encode("utf-8")
            + value_bytes
            + b"\r\n"
        )
    safe_field = _escape_form_param(file_field or "file")
    safe_name = _escape_form_param(filename)
    prefix_parts.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{safe_field}"; filename="{safe_name}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n".encode("utf-8")
    )
    prefix = b"".join(prefix_parts)
    suffix = f"\r\n--{boundary}--\r\n".encode("utf-8")
    total_len = len(prefix) + size + len(suffix)

    conn: http.client.HTTPConnection | None = None
    try:
        conn, target = _open_connection(url, timeout, allow_insecure_http)
        conn.putrequest(method, target)
        for k, v in headers.items():
            if str(k).lower() in ("content-type", "content-length"):
                continue
            _check_header_safe(str(k), str(v), label="upload header")
            conn.putheader(str(k), str(v))
        conn.putheader("Content-Type", f"multipart/form-data; boundary={boundary}")
        conn.putheader("Content-Length", str(total_len))
        conn.endheaders()
        conn.send(prefix)
        sha, sent = _send_chunks(conn, path, expected_size=size, opener=opener,
                                 progress=progress, cancel=cancel)
        conn.send(suffix)
        resp = conn.getresponse()
        body = resp.read(MAX_RESPONSE_BYTES)
        _check_status(resp.status, body, label, secret)
        return sha, sent, resp.status, body
    except (UploadError, ConfigError, Cancelled, SourceChanged, SourceGone):
        raise
    except (OSError, http.client.HTTPException, socket.timeout) as exc:
        raise UploadError(f"{label} connection failed: {exc}") from exc
    finally:
        if conn is not None:
            conn.close()


def _parse_json_optional(body: bytes) -> Mapping[str, Any]:
    if not body.strip():
        return {}
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, Mapping) else {}


def upload_file(path: Path, *, filename: str, size: int, api_cfg: Mapping[str, Any],
                meta: Mapping[str, Any] | None = None,
                opener: Opener | None = None,
                progress: ProgressFn | None = None,
                cancel: CancelFn | None = None,
                environ: Mapping[str, str] | None = None) -> UploadResult:
    """Upload one file using ``cloud.api`` settings and return its verified metadata."""
    mode = str(api_cfg.get("mode") or "presigned")
    method = str(api_cfg.get("method") or "PUT").upper()
    timeout = float(api_cfg.get("timeout_seconds") or 120)
    allow_http = bool(api_cfg.get("allow_insecure_http"))
    content_type = guess_content_type(filename)
    ctrl_headers = api_headers(api_cfg, environ)
    secret = _secret_value(api_cfg, environ)

    values: dict[str, Any] = {
        "filename": filename,
        "content_type": content_type,
        "size": size,
        "sha256": "",
        "remote_key": "",
        "capture": "",
        "make": "",
        "model": "",
        "rating": None,
        "label": "",
    }
    if meta:
        values.update(meta)

    if mode == "presigned":
        presign_url = validate_url(str(api_cfg.get("presign_url") or ""),
                                   allow_insecure_http=allow_http)
        presign_tpl = api_cfg.get("presign_fields") or {}
        if _has_placeholder(presign_tpl, "sha256"):
            digest, read_size = hash_file(path, opener=opener, cancel=cancel)
            if read_size != size:
                raise SourceChanged(f"{path.name} changed size before upload")
            values["sha256"] = digest
        presign_payload = render_fields(presign_tpl, values)
        presign_resp = _request_json(
            "POST", presign_url, payload=presign_payload, headers=ctrl_headers,
            timeout=timeout, allow_insecure_http=allow_http, label="presign request",
            secret=secret,
        )
        signed_field = str(api_cfg.get("upload_url_field") or "uploadUrl")
        signed_url = extract_dotted(presign_resp, signed_field)
        if not isinstance(signed_url, str) or not signed_url.strip():
            raise UploadError(f"presign response missing {signed_field!r}")
        signed_url = validate_url(signed_url, allow_insecure_http=allow_http)

        key_field = str(api_cfg.get("remote_key_field") or "key")
        remote_key = extract_dotted(presign_resp, key_field)
        remote_key_str = str(remote_key).strip() if remote_key else filename

        # Only forward headers explicitly returned by the presign response, never API auth.
        put_headers: dict[str, str] = {}
        resp_headers = presign_resp.get("headers") if isinstance(presign_resp, Mapping) else None
        if isinstance(resp_headers, Mapping):
            for k, v in resp_headers.items():
                put_headers[str(k)] = str(v)

        sha, sent, status, _ = _stream_raw(
            method, signed_url, path, size=size, content_type=content_type,
            headers=put_headers, timeout=timeout, allow_insecure_http=allow_http,
            opener=opener, progress=progress, cancel=cancel, label="signed upload",
            secret=secret,
        )
        if values["sha256"] and sha != values["sha256"]:
            raise SourceChanged(f"{path.name} changed while uploading")
        values["sha256"] = sha
        values["remote_key"] = remote_key_str

        complete_url = str(api_cfg.get("complete_url") or "").strip()
        if complete_url:
            complete_url = validate_url(complete_url, allow_insecure_http=allow_http)
            complete_tpl = api_cfg.get("complete_fields") or {}
            complete_payload = render_fields(complete_tpl, values)
            _request_json(
                "POST", complete_url, payload=complete_payload, headers=ctrl_headers,
                timeout=timeout, allow_insecure_http=allow_http, label="complete request",
                secret=secret,
            )
        return UploadResult(
            remote_key=remote_key_str,
            sha256=sha,
            bytes_sent=sent,
            content_type=content_type,
            status_code=status,
        )

    if mode == "direct":
        dest_url = validate_url(str(api_cfg.get("upload_url") or ""),
                                allow_insecure_http=allow_http)
        body_mode = str(api_cfg.get("body") or "multipart")
        if body_mode == "multipart":
            extra = render_fields(api_cfg.get("extra_fields") or {}, values)
            if _has_placeholder(api_cfg.get("extra_fields") or {}, "sha256"):
                digest, read_size = hash_file(path, opener=opener, cancel=cancel)
                if read_size != size:
                    raise SourceChanged(f"{path.name} changed size before upload")
                values["sha256"] = digest
                extra = render_fields(api_cfg.get("extra_fields") or {}, values)
            sha, sent, status, body = _stream_multipart(
                method, dest_url, path, filename=filename, size=size,
                content_type=content_type,
                file_field=str(api_cfg.get("file_field") or "file"),
                extra_fields=extra, headers=ctrl_headers, timeout=timeout,
                allow_insecure_http=allow_http, opener=opener, progress=progress,
                cancel=cancel, label="direct upload", secret=secret,
            )
        else:
            pre_sha, read_size = hash_file(path, opener=opener, cancel=cancel)
            if read_size != size:
                raise SourceChanged(f"{path.name} changed size before upload")
            raw_headers = {
                **ctrl_headers,
                "X-File-Name": filename.replace("\r", " ").replace("\n", " "),
                "X-File-SHA256": pre_sha,
            }
            sha, sent, status, body = _stream_raw(
                method, dest_url, path, size=size, content_type=content_type,
                headers=raw_headers, timeout=timeout, allow_insecure_http=allow_http,
                opener=opener, progress=progress, cancel=cancel, label="direct upload",
                secret=secret,
            )
            if sha != pre_sha:
                raise SourceChanged(f"{path.name} changed while uploading")
        parsed_resp = _parse_json_optional(body)
        key_field = str(api_cfg.get("remote_key_field") or "key")
        remote_key = extract_dotted(parsed_resp, key_field)
        return UploadResult(
            remote_key=str(remote_key).strip() if remote_key else filename,
            sha256=sha,
            bytes_sent=sent,
            content_type=content_type,
            status_code=status,
        )

    raise ConfigError(f"Unsupported cloud.api.mode: {mode!r}", ui_reason="choice")
