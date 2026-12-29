"""Remote control of the workstation's local engines from prod (through the tunnel)."""

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from modules.llm import local_engines_remote as remote


TOKEN = "t" * 32


@pytest.fixture
def workstation(monkeypatch):
    """The workstation's router with the remote endpoints; switches are recorded."""
    from modules.llm import router as llm_router
    from modules.llm.local_engines import local_engine_manager

    monkeypatch.setenv("DEPLOYMENT_MODE", "full")
    calls = []
    monkeypatch.setattr(local_engine_manager, "request_switch", calls.append)
    monkeypatch.setattr(
        local_engine_manager, "status", lambda: {"available": True, "active": "strata-text"}
    )
    app = FastAPI()
    app.include_router(llm_router.router)
    return TestClient(app), calls


def test_token_is_required_and_short_tokens_are_ignored(monkeypatch):
    monkeypatch.setenv("LOCAL_ENGINE_TOKEN", "short")
    assert remote.token() is None and not remote.token_ok("short")
    monkeypatch.setenv("LOCAL_ENGINE_TOKEN", TOKEN)
    assert remote.token_ok(TOKEN) and not remote.token_ok("x" * 32) and not remote.token_ok(None)


def test_remote_endpoints_are_hidden_without_token(workstation, monkeypatch):
    client, calls = workstation
    monkeypatch.delenv("LOCAL_ENGINE_TOKEN", raising=False)
    assert client.get("/admin/llm/local-engines-remote").status_code == 404
    r = client.post(
        "/admin/llm/local-engines-remote/strata/start", headers={remote.TOKEN_HEADER: TOKEN}
    )
    assert r.status_code == 404 and calls == []


def test_remote_endpoints_check_the_token(workstation, monkeypatch):
    client, calls = workstation
    monkeypatch.setenv("LOCAL_ENGINE_TOKEN", TOKEN)
    bad = {remote.TOKEN_HEADER: "x" * 32}
    good = {remote.TOKEN_HEADER: TOKEN}
    assert client.get("/admin/llm/local-engines-remote", headers=bad).status_code == 403
    assert (
        client.get("/admin/llm/local-engines-remote", headers=good).json()["active"]
        == "strata-text"
    )
    r = client.post("/admin/llm/local-engines-remote/llamacpp-mtp/start", headers=good)
    assert r.status_code == 200 and calls == ["llamacpp-mtp"]


def test_remote_stop_passes_the_free_gpu_flag(workstation, monkeypatch):
    from modules.llm.local_engines import local_engine_manager

    client, _ = workstation
    seen = []

    async def stop(free_gpu=False):
        seen.append(free_gpu)

    monkeypatch.setattr(local_engine_manager, "stop", stop)
    monkeypatch.setenv("LOCAL_ENGINE_TOKEN", TOKEN)
    good = {remote.TOKEN_HEADER: TOKEN}
    url = "/admin/llm/local-engines-remote/stop"
    assert client.post(url, headers=good).json()["gpu_freed"] is False
    assert client.post(f"{url}?free_gpu=true", headers=good).json()["gpu_freed"] is True
    assert seen == [False, True]


def test_remote_endpoints_are_off_on_a_cloud_install(workstation, monkeypatch):
    client, _calls = workstation
    monkeypatch.setenv("LOCAL_ENGINE_TOKEN", TOKEN)
    monkeypatch.setenv("DEPLOYMENT_MODE", "cloud")
    r = client.get("/admin/llm/local-engines-remote", headers={remote.TOKEN_HEADER: TOKEN})
    assert r.status_code == 404


async def test_prod_relays_status_with_tunnel_base_url(monkeypatch):
    monkeypatch.setenv("LOCAL_ENGINE_TOKEN", TOKEN)
    monkeypatch.setenv("LOCAL_ENGINE_REMOTE_URL", "http://127.0.0.1:18002")
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["token"] = request.headers.get(remote.TOKEN_HEADER)
        profiles = [{"id": "strata-text", "base_url": "http://127.0.0.1:8090/v1"}]
        return httpx.Response(
            200, json={"available": True, "active": "strata-text", "profiles": profiles}
        )

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        remote.httpx,
        "AsyncClient",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    status = await remote.remote_status()
    assert seen == {"url": "http://127.0.0.1:18002/admin/llm/local-engines-remote", "token": TOKEN}
    assert status["remote"] is True and status["active"] == "strata-text"
    assert status["profiles"][0]["base_url"] == "http://127.0.0.1:18090/v1"


async def test_prod_status_when_workstation_is_off(monkeypatch):
    monkeypatch.setenv("LOCAL_ENGINE_TOKEN", TOKEN)
    monkeypatch.setenv("LOCAL_ENGINE_REMOTE_URL", "http://127.0.0.1:18002")

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        remote.httpx,
        "AsyncClient",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    status = await remote.remote_status()
    assert status["engine"] is None and "недоступна" in status["last_error"]
    assert len(status["profiles"]) == 6
    assert all(p["base_url"] == "http://127.0.0.1:18090/v1" for p in status["profiles"])


def test_remote_is_off_without_url_or_token(monkeypatch):
    monkeypatch.delenv("LOCAL_ENGINE_REMOTE_URL", raising=False)
    monkeypatch.setenv("LOCAL_ENGINE_TOKEN", TOKEN)
    assert remote.remote_url() is None
    monkeypatch.setenv("LOCAL_ENGINE_REMOTE_URL", "http://127.0.0.1:18002/")
    monkeypatch.delenv("LOCAL_ENGINE_TOKEN")
    assert remote.remote_url() is None
    monkeypatch.setenv("LOCAL_ENGINE_TOKEN", TOKEN)
    assert remote.remote_url() == "http://127.0.0.1:18002"
