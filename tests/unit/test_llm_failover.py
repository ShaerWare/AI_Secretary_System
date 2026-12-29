"""Local model down → a cloud model answers in the same request (modules/llm/failover.py)."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from cloud_llm_service import CloudLLMService
from modules.llm import failover


class _LLM:
    """An OpenAI-compatible server: ``mode`` ok | break (dies mid-stream) | hang | error."""

    def __init__(self, words, mode="ok"):
        self.words, self.mode, self.requests = words, mode, []
        self.release = threading.Event()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if outer.mode == "hang":
                    outer.release.wait(20)
                    return
                self._json({"data": []})

            def _json(self, body, code=200):
                raw = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append(body)
                if outer.mode == "hang":
                    outer.release.wait(20)
                    return
                if outer.mode == "error":
                    self._json({"error": "loading"}, 503)
                    return
                if not body.get("stream"):
                    message = {"role": "assistant", "content": "".join(outer.words)}
                    self._json({"choices": [{"message": message, "finish_reason": "stop"}]})
                    return
                self.send_response(200)
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                for w in outer.words:
                    self._chunk({"choices": [{"delta": {"content": w}}]})
                if outer.mode == "break":
                    self.close_connection = True
                    return  # no terminating chunk: the peer sees a broken stream
                self._chunk({"choices": [{"delta": {}, "finish_reason": "stop"}]})
                self.wfile.write(b"0\r\n\r\n")

            def _chunk(self, body):
                raw = f"data: {json.dumps(body)}\n\n".encode()
                self.wfile.write(f"{len(raw):x}\r\n".encode() + raw + b"\r\n")
                self.wfile.flush()

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.release.set()
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def llm():
    made = []

    def make(*args, **kwargs):
        made.append(_LLM(*args, **kwargs))
        return made[-1]

    yield make
    for server in made:
        server.close()


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.setattr(failover, "runtime", failover._Runtime())
    monkeypatch.setattr(failover, "_health", {})
    for name in ("FAILOVER_TOKEN", "FAILOVER_SERVER_URL"):
        monkeypatch.delenv(name, raising=False)


def cloud(url, id="cloud"):
    return {
        "id": id,
        "provider_type": "custom",
        "api_key": "k",
        "base_url": url,
        "model_name": "cloud-model",
        "config": {},
    }


def local(url, **kwargs):
    cfg = {"id": "qwen", "provider_type": "strata", "base_url": url, "model_name": "qwen4"}
    return CloudLLMService(cfg, **kwargs)


def turn_on(*candidates):
    failover.runtime.enabled = True
    failover.runtime.candidates = list(candidates)


ASK = [{"role": "user", "content": "привет"}]
DEAD = "http://127.0.0.1:9/v1"
TOOLS = [{"type": "function", "function": {"name": "web_search", "parameters": {}}}]


def test_dead_engine_is_answered_by_the_cloud(llm):
    backup = llm(["из ", "облака"])
    turn_on(cloud(backup.url))
    svc = local(DEAD)
    assert svc.generate_response_from_messages(ASK) == "из облака"
    assert failover.is_down(DEAD)
    # The verdict is known now: the next request does not touch the dead engine
    assert svc.provider.provider_id == "cloud"
    assert "".join(svc.generate_response_from_messages(ASK, stream=True)) == "из облака"


def test_working_engine_is_preferred_and_cloud_untouched(llm):
    engine, backup = llm(["локально"]), llm(["облако"])
    turn_on(cloud(backup.url))
    svc = local(engine.url)
    assert svc.generate_response_from_messages(ASK) == "локально"
    gen = svc.generate_response_from_messages(ASK, stream=True)
    assert "".join(gen) == "локально"
    assert gen.finish_reason == "stop"
    assert backup.requests == []


def test_broken_stream_is_continued_not_restarted(llm):
    engine, backup = llm(["Первая ", "половина"], mode="break"), llm([" и вторая"])
    turn_on(cloud(backup.url))
    text = "".join(local(engine.url).generate_response_from_messages(ASK, stream=True))
    assert text == "Первая половина и вторая"
    assert backup.requests[0]["messages"][-2] == {
        "role": "assistant",
        "content": "Первая половина",
    }


@pytest.mark.parametrize("stream", [True, False])
def test_hanging_request_is_abandoned_when_the_engine_is_declared_down(llm, stream):
    engine, backup = llm([], mode="hang"), llm(["облако"])
    turn_on(cloud(backup.url))
    svc = local(engine.url)
    threading.Timer(0.3, failover.mark_down, (engine.url, "выключена")).start()
    started = time.monotonic()
    result = svc.generate_response_from_messages(ASK, stream=stream)
    assert ("".join(result) if stream else result) == "облако"
    assert time.monotonic() - started < 5


def test_second_candidate_when_the_first_fails(llm):
    first, second = llm([], mode="error"), llm(["второй"])
    turn_on(cloud(first.url, "a"), cloud(second.url, "b"))
    assert local(DEAD).generate_response_from_messages(ASK) == "второй"


def test_everything_down_gives_an_apology_not_an_exception():
    turn_on(cloud(DEAD))
    assert local(DEAD).generate_response_from_messages(ASK) == failover.APOLOGY
    assert "".join(local(DEAD).generate_response_from_messages(ASK, stream=True))


def test_tool_stream_keeps_typed_chunks(llm):
    backup = llm(["облако"])
    turn_on(cloud(backup.url))
    chunks = list(local(DEAD).generate_response_from_messages(ASK, stream=True, tools=TOOLS))
    assert chunks == [{"type": "content", "content": "облако"}]
    assert backup.requests[0]["tools"] == TOOLS


def test_signups_and_disabled_failover_never_reach_the_cloud(llm):
    backup = llm(["облако"])
    turn_on(cloud(backup.url))
    assert "облако" not in local(DEAD, failover=False).generate_response_from_messages(ASK)
    failover.runtime.enabled = False
    assert "облако" not in local(DEAD).generate_response_from_messages(ASK)
    assert backup.requests == []


def test_health_needs_repeated_silence_but_one_refusal():
    failover.record_probe("u", True)
    failover.record_probe("u", False, error="timeout")
    assert not failover.is_down("u")
    failover.record_probe("u", False, error="timeout")
    failover.record_probe("u", False, error="timeout")
    assert failover.is_down("u")
    failover.record_probe("u", True)
    assert failover.is_down("u")  # one good probe is not a recovery yet
    failover.record_probe("u", True)
    assert not failover.is_down("u")
    failover.record_probe("u", False, refused=True, error="refused")
    assert failover.is_down("u")


def test_stale_down_verdict_is_not_trusted(monkeypatch):
    failover.mark_down("u", "x")
    failover.health("u").checked_at -= failover.VERDICT_TTL + 1
    assert not failover.is_down("u")


async def test_probe(llm):
    async with httpx.AsyncClient(trust_env=False, timeout=0.2) as client:
        await failover.probe(client, DEAD)
        assert failover.is_down(DEAD)
        alive = llm(["x"])
        await failover.probe(client, alive.url)
        assert failover.health(alive.url).up is True
        silent = llm([], mode="hang")  # a powered-off PC behind a half-dead tunnel
        await failover.probe(client, silent.url)
        assert failover.is_down(silent.url)


def test_tool_turns_become_text_for_a_model_without_tools():
    messages = [
        *ASK,
        {"role": "assistant", "content": None, "tool_calls": [{"id": "1"}]},
        {"role": "tool", "tool_call_id": "1", "content": "нашлось"},
    ]
    out = failover.without_tool_turns(messages)
    assert [m["role"] for m in out] == ["user", "user"]
    assert "нашлось" in out[1]["content"]


# ─── Relay: the server's cloud model for the workstation ───────


@pytest.fixture
def relay(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from modules.llm.router_failover import router

    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def _post(client, token, **body):
    return client.post(
        "/admin/llm/failover/relay/v1/chat/completions",
        headers={"Authorization": f"Bearer {token}"},
        json={"messages": ASK, **body},
    )


def test_relay_is_closed_without_the_token(relay, monkeypatch):
    assert _post(relay, "x").status_code == 404
    monkeypatch.setenv("FAILOVER_TOKEN", "t" * 40)
    assert _post(relay, "x").status_code == 403
    monkeypatch.setenv("FAILOVER_SERVER_URL", "https://example.org")  # a workstation
    assert _post(relay, "t" * 40).status_code == 404


def test_relay_answers_and_reports_failure_as_an_error(relay, monkeypatch, llm):
    monkeypatch.setenv("FAILOVER_TOKEN", "t" * 40)
    backup = llm(["сер", "вер"])
    turn_on(cloud(backup.url))
    body = _post(relay, "t" * 40, temperature=0.2).json()
    assert body["choices"][0]["message"]["content"] == "сервер"
    assert backup.requests[0]["temperature"] == 0.2
    text = _post(relay, "t" * 40, stream=True).text
    assert '"сер"' in text and text.rstrip().endswith("data: [DONE]")
    backup.mode = "error"
    assert _post(relay, "t" * 40).status_code == 502
    assert _post(relay, "t" * 40, stream=True).status_code == 502
