from unittest.mock import Mock

import pytest
import requests

from quantlens_data.errors import MissingInput
from quantlens_data.http_client import HttpClient, HttpError


def response(status=200, value=None, headers=None):
    result = Mock(status_code=status, headers=headers or {}, content=b"complete")
    result.json.return_value = value if value is not None else {"ok": True}
    return result


def client(config, effects):
    session, sleep = Mock(), Mock()
    session.request.side_effect = effects
    return HttpClient(config["http"], session=session, sleep=sleep, clock=lambda: 0), session, sleep


@pytest.mark.parametrize("exception", [requests.Timeout, requests.ConnectionError, requests.exceptions.ChunkedEncodingError])
def test_network_errors_retry(config, exception):
    http, session, sleep = client(config, [exception(), response()])
    assert http.get_json("https://example.test") == {"ok": True}
    assert session.request.call_count == 2
    assert session.request.call_args.kwargs["timeout"] == (5, 15)
    assert any(call.args == (1.0,) for call in sleep.call_args_list)


@pytest.mark.parametrize("status", [408, 500, 502, 503, 504])
def test_retryable_status(config, status):
    http, session, _ = client(config, [response(status), response()])
    assert http.get_bytes("https://example.test") == b"complete"
    assert session.request.call_count == 2


@pytest.mark.parametrize("status", [400, 401, 403, 404, 418, 451])
def test_terminal_status_never_retries(config, status):
    http, session, _ = client(config, [response(status)])
    with pytest.raises(HttpError) as error:
        http.get_json("https://example.test")
    assert error.value.status == status
    assert session.request.call_count == 1


def test_max_attempts_and_backoff(config):
    http, session, sleep = client(config, [requests.Timeout()] * 4)
    with pytest.raises(HttpError):
        http.get_json("https://example.test")
    assert session.request.call_count == 4
    assert [c.args[0] for c in sleep.call_args_list if c.args[0] >= 1] == [1, 2, 4]


def test_invalid_json_retries(config):
    bad = response()
    bad.json.side_effect = ValueError("bad JSON")
    http, session, _ = client(config, [bad, response()])
    assert http.get_json("https://example.test")["ok"]
    assert session.request.call_count == 2


def test_retry_after(config):
    http, session, sleep = client(config, [response(429, headers={"Retry-After": "3"}), response()])
    http.get_json("https://example.test")
    assert any(c.args == (3.0,) for c in sleep.call_args_list)


def test_retry_after_too_long_stops(config):
    http, session, _ = client(config, [response(429, headers={"Retry-After": "61"})])
    with pytest.raises(HttpError):
        http.get_json("https://example.test")
    assert session.request.call_count == 1


def test_offline_never_constructs_or_calls_session(config, monkeypatch):
    factory = Mock(side_effect=AssertionError("network"))
    monkeypatch.setattr(requests, "Session", factory)
    http = HttpClient(config["http"], offline=True)
    for action in (lambda: http.get_bytes("https://example.test"), lambda: http.post_json("https://example.test", {})):
        with pytest.raises(MissingInput):
            action()
    factory.assert_not_called()
