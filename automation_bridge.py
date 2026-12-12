# SPDX-License-Identifier: GPL-3.0-or-later
"""Authenticated loopback transport. The dispatcher owns every UI operation."""
from concurrent.futures import CancelledError, Future, TimeoutError
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import re
import secrets
import threading
import time

MAX_BODY = 8192
MAX_RESPONSE = 256 * 1024
REQUEST_TIMEOUT = 2.0
REQUEST_ID = re.compile(r"[a-zA-Z0-9_-]{8,64}\Z")


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_key")
        result[key] = value
    return result


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    request_queue_size = 8

    def __init__(self, address, handler, owner):
        self.owner = owner
        self.slots = threading.BoundedSemaphore(8)
        super().__init__(address, handler)

    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(3)
        return sock, address

    def process_request(self, request, client_address):
        if not self.slots.acquire(False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address):
        pass  # Never log credentials, arbitrary request content or private state.


class AutomationServer:
    def __init__(self, dispatch, *, token=None, port=0, clock=time.monotonic):
        self.dispatch, self.clock = dispatch, clock
        self.token = token or secrets.token_urlsafe(32)
        if not isinstance(self.token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", self.token):
            raise ValueError("invalid_pairing_key")
        if type(port) is not int or not 0 <= port <= 65535:
            raise ValueError("invalid_port")
        self.lock = threading.Lock()
        self.receipts = {}
        self.closed = False
        self.last_client_at = None
        self.server = _Server(("127.0.0.1", port), _Handler, self)
        self.endpoint = "http://127.0.0.1:" + str(self.server.server_port)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={"poll_interval": .1}, daemon=True)
        self.thread.start()

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(1)

    def submit(self, kind, payload):
        with self.lock:
            if self.closed:
                return None, "disabled"
            self.last_client_at = self.clock()
            if kind != "action":
                return self.dispatch(kind, payload, self.clock() + REQUEST_TIMEOUT), None
            request_id = payload.get("id")
            if not isinstance(request_id, str) or not REQUEST_ID.fullmatch(request_id):
                return None, "invalid_request_id"
            fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True,
                ensure_ascii=True, allow_nan=False).encode()).hexdigest()
            for key, entry in list(self.receipts.items()):
                if entry[2].done() and self.clock() - entry[0] > 600:
                    del self.receipts[key]
            old = self.receipts.get(request_id)
            if old is not None:
                return (old[2], None) if hmac.compare_digest(old[1], fingerprint) else (None, "request_id_conflict")
            if len(self.receipts) >= 256:
                return None, "receipt_capacity"
            future = self.dispatch(kind, payload, self.clock() + REQUEST_TIMEOUT)
            self.receipts[request_id] = (self.clock(), fingerprint, future)
            return future, None


class _Handler(BaseHTTPRequestHandler):
    server_version = "MyScreenDraw-Automation/1"
    sys_version = ""
    protocol_version = "HTTP/1.0"

    def log_message(self, *_):
        pass

    def _send(self, code, value):
        raw = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
        if len(raw) > MAX_RESPONSE:
            code, raw = 500, b'{"ok":false,"error":"response_too_large"}'
        try:
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(raw)
        except (ConnectionError, OSError):
            pass

    def _authorized(self):
        owner = self.server.owner
        expected_host = "127.0.0.1:" + str(self.server.server_port)
        if (self.client_address[0] != "127.0.0.1" or self.headers.get_all("Origin")
                or self.headers.get_all("Host") != [expected_host]):
            self._send(403, {"ok": False, "error": "local_client_required"})
            return False
        headers = self.headers.get_all("Authorization") or []
        if len(headers) != 1 or not hmac.compare_digest(headers[0].encode("utf-8"), ("Bearer " + owner.token).encode("ascii")):
            self._send(401, {"ok": False, "error": "pairing_required"})
            return False
        return True

    def _wait(self, kind, payload):
        future, error = self.server.owner.submit(kind, payload)
        if error:
            self._send(409 if error == "request_id_conflict" else 400, {"ok": False, "error": error})
            return
        try:
            value = future.result(timeout=REQUEST_TIMEOUT)
        except TimeoutError:
            # Queued UI work may be cancelled. Running work is never blindly retried.
            cancelled = future.cancel()
            self._send(504, {"ok": False, "error": "expired" if cancelled else "pending",
                             "id": payload.get("id")})
        except CancelledError:
            self._send(504, {"ok": False, "error": "expired", "id": payload.get("id")})
        except Exception:
            self._send(500, {"ok": False, "error": "request_failed"})
        else:
            self._send(200, value)

    def do_GET(self):
        if not self._authorized():
            return
        routes = {"/api/v1/state": "state", "/api/v1/catalog": "catalog"}
        if self.path in routes:
            self._wait(routes[self.path], {})
        elif self.path.startswith("/api/v1/receipts/"):
            key = self.path.removeprefix("/api/v1/receipts/")
            with self.server.owner.lock:
                entry = self.server.owner.receipts.get(key)
            if entry is None:
                self._send(404, {"ok": False, "error": "receipt_not_found"})
            elif entry[2].cancelled():
                self._send(200, {"ok": False, "error": "expired", "id": key})
            elif not entry[2].done():
                self._send(200, {"ok": False, "error": "pending", "id": key})
            else:
                try:
                    self._send(200, entry[2].result())
                except Exception:
                    self._send(500, {"ok": False, "error": "request_failed"})
        else:
            self._send(404, {"ok": False, "error": "not_found"})

    def do_POST(self):
        if not self._authorized():
            return
        if self.path != "/api/v1/action":
            self._send(404, {"ok": False, "error": "not_found"})
            return
        lengths = self.headers.get_all("Content-Length") or []
        if (len(lengths) != 1 or len(lengths[0]) > 5 or not lengths[0].isascii() or not lengths[0].isdigit()
                or not 0 < int(lengths[0]) <= MAX_BODY
                or self.headers.get_all("Transfer-Encoding")):
            self._send(413, {"ok": False, "error": "invalid_size"})
            return
        if self.headers.get_content_type() != "application/json":
            self._send(415, {"ok": False, "error": "json_required"})
            return
        try:
            size = int(lengths[0])
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError()
            value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs,
                               parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
            if (not isinstance(value, dict) or set(value) != {"id", "action", "arguments"}
                    or not isinstance(value["action"], str) or len(value["action"]) > 80
                    or not isinstance(value["arguments"], dict)):
                raise ValueError()
        except (OSError, ValueError, UnicodeError, RecursionError):
            self._send(400, {"ok": False, "error": "invalid_request"})
            return
        self._wait("action", value)
