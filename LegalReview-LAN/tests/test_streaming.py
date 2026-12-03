import json
import io
import logging
import pytest
import requests
from portal import streaming, review


class Response:
    def __init__(self, events, status=200, error="test engine error", advance=None):
        self.events, self.status_code, self.error = events, status, error
        self.advance = advance or (lambda: None)
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.closed = True

    def json(self):
        return {"error":self.error}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def iter_lines(self, **kwargs):
        assert kwargs == {"chunk_size":128,"decode_unicode":True}
        for event in self.events:
            self.advance()
            if isinstance(event, Exception):
                raise event
            yield json.dumps(event, ensure_ascii=False) if isinstance(event, (dict,list)) else event


class Session:
    def __init__(self, response):
        self.response, self.arguments = response, None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def post(self, url, **kwargs):
        self.arguments = kwargs
        return self.response


def payload():
    return {"model":"qwen3.5:4b", "stream":False, "options":{"num_predict":9000}}


def run(response, config=None, notices=None):
    session = Session(response)
    result = streaming.stream_chat(session, "http://127.0.0.1:11435/api/chat", payload(),
                                    config or {}, (notices if notices is not None else []).append)
    return result, session


def test_stream_preserves_json_and_unicode_but_discards_reasoning(caplog):
    response = Response([
        {"message":{"thinking":"PRIVATE-REASONING-TEXT"},"done":False},
        {"message":{"content":'{"findings":[],"facts":[],"text":"સાચું'},"done":False},
        {"message":{"content":" — checked\"}"},"done":False},
        {"message":{"content":""},"done":True,"done_reason":"stop","eval_count":100},
    ])
    notices = []
    with caplog.at_level(logging.INFO):
        result, session = run(response, notices=notices)
    assert json.loads(result["message"]["content"])["text"] == "સાચું — checked"
    assert "PRIVATE-REASONING-TEXT" not in caplog.text + " ".join(notices) + str(result)
    assert session.arguments["json"]["stream"] is True and session.arguments["stream"] is True
    assert session.arguments["timeout"] == (5,600)
    assert session.arguments["allow_redirects"] is False
    assert response.closed


@pytest.mark.parametrize("events", [
    [{"message":{"content":"{}"},"done":False}],
    [{"message":{"content":"{}"},"done":"true"}],
    [{"message":{"content":"{}"}},{"error":"engine failed"}],
    ["not json"],
    [[]],
    [{"message":{"content":5},"done":True}],
])
def test_invalid_or_incomplete_stream_is_not_accepted(events):
    response = Response(events)
    with pytest.raises(ValueError):
        run(response)
    assert response.closed


def test_http_failure_logs_the_actual_engine_reason(caplog):
    response = Response([], status=500, error="context canceled")
    with pytest.raises(requests.HTTPError):
        run(response)
    assert "HTTP 500" in caplog.text and "context canceled" in caplog.text
    assert response.closed


def test_long_active_stream_continues_beyond_legacy_one_hour_limit(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(streaming.time, "monotonic", lambda: clock[0])
    response = Response([
        {"message":{"thinking":"private"}},
        {"message":{"content":"{}"}},
        {"message":{},"done":True,"done_reason":"stop"},
    ], advance=lambda: clock.__setitem__(0, clock[0]+1300))
    notices = []
    result, session = run(response, {"request_timeout":3600,"stream_idle_timeout":600,"inference_max_seconds":7200}, notices)
    assert result["done"] and clock[0] == 3900
    assert "65m 00s" in notices[-1]
    assert session.arguments["timeout"] == (5,600)


def test_runtime_limit_cancels_instead_of_accepting_partial_output(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(streaming.time, "monotonic", lambda: clock[0])
    response = Response([{"message":{"content":"{}"},"done":True}],
                        advance=lambda: clock.__setitem__(0, 7201))
    with pytest.raises(requests.Timeout):
        run(response)
    assert response.closed


def test_disconnected_stream_propagates_failure():
    response = Response([{"message":{"content":"{"}}, requests.ConnectionError("Socket stopped")])
    with pytest.raises(requests.ConnectionError):
        run(response)
    assert response.closed


def test_progress_is_throttled_and_does_not_treat_empty_events_as_output(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(streaming.time, "monotonic", lambda: clock[0])
    events = [{"message":{"thinking":"x"}} for _ in range(31)]
    events += [{"message":{"content":"{}"},"done":True,"done_reason":"stop"}]
    response = Response(events, advance=lambda: clock.__setitem__(0, clock[0]+1))
    notices = []
    run(response, notices=notices)
    assert len([message for message in notices if "output is arriving" in message]) == 3


def test_call_ai_rejects_output_cut_off_at_token_limit(monkeypatch):
    response = Response([{"message":{"content":'{"findings":[],"facts":[]}'},
                          "done":True,"done_reason":"length"}])
    monkeypatch.setattr(review, "client", lambda: Session(response))
    with pytest.raises(ValueError, match="cut off"):
        review.call_ai({"model":"qwen3.5:4b","context_tokens":16384,"ollama_url":"http://127.0.0.1:11435"}, "test")


def test_benchmark_transport_still_receives_nonstreaming_payload():
    seen = []
    def transport(value):
        seen.append(value)
        return {"done":True,"message":{"content":'{"findings":[],"facts":[]}'}}
    result = review.call_ai({"model":"qwen3.5:4b","context_tokens":16384}, "test", transport=transport)
    assert result == {"findings":[],"facts":[]} and seen[0]["stream"] is False


def test_real_requests_stream_reader_preserves_multibyte_json(monkeypatch):
    expected = {"findings":[],"facts":[],"note":"ચકાસણી " * 40}
    encoded = json.dumps(expected, ensure_ascii=False)
    events = [{"message":{"content":encoded[index:index+7]},"done":False}
              for index in range(0,len(encoded),7)]
    events.append({"message":{"content":""},"done":True,"done_reason":"stop"})
    response = requests.Response()
    response.status_code = 200
    response.raw = io.BytesIO("\n".join(json.dumps(item,ensure_ascii=False) for item in events).encode("utf-8"))
    response.headers["Content-Type"] = "application/x-ndjson"
    monkeypatch.setattr(review, "client", lambda: Session(response))
    result = review.call_ai({"model":"qwen3.5:4b","context_tokens":16384,"ollama_url":"http://127.0.0.1:11435"}, "test")
    assert result == expected
