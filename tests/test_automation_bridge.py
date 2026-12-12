# SPDX-License-Identifier: GPL-3.0-or-later
from concurrent.futures import Future
import http.client
import json

import pytest

from automation_bridge import AutomationServer, MAX_BODY


@pytest.fixture
def server():
    calls = []
    def dispatch(kind, payload, deadline):
        calls.append((kind, payload))
        result = Future()
        result.set_result({"ok": True, "kind": kind, "count": len(calls)})
        return result
    instance = AutomationServer(dispatch)
    yield instance, calls
    instance.close()


def request(server, *, path="/api/v1/state", method="GET", payload=None, headers=None):
    value = server[0] if isinstance(server, tuple) else server
    connection = http.client.HTTPConnection("127.0.0.1", value.server.server_port, timeout=5)
    request_headers = {"Authorization": "Bearer " + value.token}
    request_headers.update(headers or {})
    body = None if payload is None else json.dumps(payload).encode()
    if body is not None:
        request_headers.setdefault("Content-Type", "application/json")
    connection.request(method, path, body, request_headers)
    response = connection.getresponse()
    status, data = response.status, json.loads(response.read())
    connection.close()
    return status, data


def test_server_binds_only_loopback_and_requires_key(server):
    assert server[0].server.server_address[0] == "127.0.0.1"
    assert request(server)[0] == 200
    assert request(server, headers={"Authorization": "Bearer invalid"})[0] == 401
    assert len(server[1]) == 1


def test_non_ascii_authorization_is_rejected_cleanly(server):
    assert request(server, headers={"Authorization": "Bearer é"})[0] == 401
    assert not server[1]


@pytest.mark.parametrize("length", ["9" * 5000, "²"])
def test_excessive_or_non_decimal_content_length_is_rejected_cleanly(server, length):
    assert request(server, method="POST", path="/api/v1/action", payload={},
                   headers={"Content-Length": length})[0] == 413
    assert not server[1]


@pytest.mark.parametrize("headers", [{"Origin": "http://evil.invalid"}, {"Host": "evil.invalid"}, {"Host": "localhost:80"}])
def test_browser_and_rebinding_requests_never_dispatch(server, headers):
    assert request(server, headers=headers)[0] == 403
    assert not server[1]


def test_oversized_or_nonjson_requests_rejected(server):
    payload = {"id": "a" * 12, "action": "test", "arguments": {"x": "a" * MAX_BODY}}
    assert request(server, method="POST", path="/api/v1/action", payload=payload)[0] == 413
    assert request(server, method="POST", path="/api/v1/action", payload={}, headers={"Content-Type": "text/plain"})[0] == 415
    assert not server[1]


def test_duplicate_actions_execute_once_and_conflicting_id_rejected(server):
    payload = {"id": "request123", "action": "history.undo", "arguments": {}}
    first = request(server, method="POST", path="/api/v1/action", payload=payload)
    second = request(server, method="POST", path="/api/v1/action", payload=payload)
    assert first == second
    assert len(server[1]) == 1
    payload["action"] = "history.redo"
    assert request(server, method="POST", path="/api/v1/action", payload=payload)[0] == 409
    assert request(server, path="/api/v1/receipts/request123") == first
    assert len(server[1]) == 1


@pytest.mark.parametrize("payload", [[], {}, {"id": "a", "action": "history.undo", "arguments": {}},
    {"id": "request123", "action": "history.undo", "arguments": {}, "extra": True}])
def test_invalid_envelopes_never_dispatch(server, payload):
    assert request(server, method="POST", path="/api/v1/action", payload=payload)[0] == 400
    assert not server[1]


def test_receipt_cache_is_bounded_without_reexecuting_unknown_old_ids(server):
    for i in range(256):
        future, error = server[0].submit("action", {"id": f"request{i:05}", "action": "history.undo", "arguments": {}})
        assert future.result()["ok"] and error is None
    assert server[0].submit("action", {"id": "request_overflow", "action": "history.undo", "arguments": {}})[1] == "receipt_capacity"
    assert len(server[1]) == 256


def test_queued_timeout_is_cancelled_not_late_executed(monkeypatch):
    monkeypatch.setattr("automation_bridge.REQUEST_TIMEOUT", .02)
    pending = Future()
    instance = AutomationServer(lambda *_: pending)
    try:
        status, body = request(instance, method="POST", path="/api/v1/action", payload={
            "id": "timeout123", "action": "history.undo", "arguments": {}})
        assert status == 504 and body["error"] == "expired"
        assert pending.cancelled()
        assert request(instance, method="POST", path="/api/v1/action", payload={
            "id": "timeout123", "action": "history.undo", "arguments": {}})[1]["error"] == "expired"
        assert request(instance, path="/api/v1/receipts/timeout123")[1]["error"] == "expired"
    finally:
        instance.close()
