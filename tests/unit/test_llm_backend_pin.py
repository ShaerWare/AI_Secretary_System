"""Manual LLM backend pin: the admin's choice survives InternetMonitor switches.

Without a pin the automatic logic (claude_bridge > default > any, offline → vLLM)
must stay exactly as it was; with a pin the chosen backend is kept / restored.
"""

from types import SimpleNamespace

import pytest

from modules.core.events import ConnectivityStatus
from modules.llm import backend_pin, startup


class _Cloud:
    def __init__(self, provider_id):
        self.provider_id = provider_id


class _Vllm:
    api_url = "http://localhost:11434"


@pytest.fixture
def container():
    return SimpleNamespace(llm_service=_Cloud("claude-bridge"))


def _pin(monkeypatch, value):
    async def get_pin():
        return value

    monkeypatch.setattr(backend_pin, "get_pin", get_pin)


def _offline_types(monkeypatch, local_ids):
    async def works_offline(backend):
        return backend == "vllm" or backend.split(":", 1)[-1] in local_ids

    monkeypatch.setattr(startup, "_pinned_works_offline", works_offline)


def _build(monkeypatch, result):
    calls = []

    async def build(backend):
        calls.append(backend)
        return result

    monkeypatch.setattr(startup, "_build_backend_service", build)
    return calls


# --- helpers ---


@pytest.mark.parametrize(
    "backend,ok",
    [("vllm", True), ("cloud:qwen4", True), ("cloud:", False), ("gemini", False), ("", False)],
)
def test_is_valid_backend(backend, ok):
    assert backend_pin.is_valid_backend(backend) is ok


def test_backend_of():
    assert backend_pin.backend_of(_Cloud("abc")) == "cloud:abc"
    assert backend_pin.backend_of(_Vllm()) == "vllm"
    assert backend_pin.backend_of(None) is None
    assert backend_pin.backend_of(object()) is None


# --- connectivity callback with a pin ---


async def test_no_pin_leaves_automatic_logic(monkeypatch, container):
    _pin(monkeypatch, None)
    calls = _build(monkeypatch, object())
    assert await startup._apply_pinned_backend(container, ConnectivityStatus.ONLINE) is None
    assert calls == []


async def test_online_restores_pinned_instead_of_default(monkeypatch, container):
    _pin(monkeypatch, "cloud:qwen4")
    qwen = _Cloud("qwen4")
    calls = _build(monkeypatch, qwen)
    result = await startup._apply_pinned_backend(container, ConnectivityStatus.ONLINE)
    assert calls == ["cloud:qwen4"]
    assert container.llm_service is qwen
    assert "pinned" in result


async def test_pinned_already_active_is_not_rebuilt(monkeypatch, container):
    _pin(monkeypatch, "cloud:claude-bridge")
    calls = _build(monkeypatch, object())
    before = container.llm_service
    result = await startup._apply_pinned_backend(container, ConnectivityStatus.ONLINE)
    assert calls == []
    assert container.llm_service is before
    assert "kept" in result


async def test_offline_keeps_pinned_local_backend(monkeypatch, container):
    _pin(monkeypatch, "cloud:qwen4")
    _offline_types(monkeypatch, {"qwen4"})
    qwen = _Cloud("qwen4")
    _build(monkeypatch, qwen)
    result = await startup._apply_pinned_backend(container, ConnectivityStatus.OFFLINE)
    assert container.llm_service is qwen
    assert result


async def test_offline_with_pinned_cloud_falls_back_to_old_logic(monkeypatch, container):
    _pin(monkeypatch, "cloud:claude-bridge")
    _offline_types(monkeypatch, set())
    calls = _build(monkeypatch, object())
    assert await startup._apply_pinned_backend(container, ConnectivityStatus.OFFLINE) is None
    assert calls == []


async def test_unavailable_pin_keeps_current_not_default(monkeypatch, container):
    _pin(monkeypatch, "cloud:qwen4")
    _build(monkeypatch, None)
    before = container.llm_service
    result = await startup._apply_pinned_backend(container, ConnectivityStatus.ONLINE)
    assert container.llm_service is before
    assert "unavailable" in result


async def test_switch_callback_uses_pin_first(monkeypatch, container):
    """The InternetMonitor callback must not pick claude_bridge when a pin exists."""
    _pin(monkeypatch, "cloud:qwen4")
    qwen = _Cloud("qwen4")
    _build(monkeypatch, qwen)
    switch = startup.create_llm_switch_callback(container)
    await switch(ConnectivityStatus.ONLINE)
    assert container.llm_service is qwen


# --- llama.cpp provider ---


def test_llamacpp_provider_needs_no_key_and_skips_proxy():
    from cloud_llm_service import KEYLESS_PROVIDER_TYPES, PROVIDER_TYPES, CloudLLMService

    assert "llamacpp" in PROVIDER_TYPES and "llamacpp" in KEYLESS_PROVIDER_TYPES
    svc = CloudLLMService(
        {
            "id": "qwen4",
            "name": "Qwen4",
            "provider_type": "llamacpp",
            "model_name": "qwen4",
            "api_key": "",
            "base_url": "",
            "enabled": True,
            "config": {},
        }
    )
    provider = svc.provider
    assert provider.base_url == "http://127.0.0.1:8090/v1"
    assert provider.client._trust_env is False
    assert provider.client.timeout.read == 600.0


def test_provider_type_lists_stay_in_sync():
    from cloud_llm_service import KEYLESS_PROVIDER_TYPES as service_keyless
    from cloud_llm_service import PROVIDER_TYPES as service_types
    from modules.llm.models import KEYLESS_PROVIDER_TYPES as model_keyless
    from modules.llm.models import PROVIDER_TYPES as model_types

    assert set(service_types) == set(model_types)
    assert service_keyless == model_keyless


# --- admin endpoint pins only successful switches ---


async def test_manual_switch_pins_choice(monkeypatch):
    from modules.llm import router

    saved = []

    async def fake_set(request, user):
        return {"status": "ok", "backend": "cloud:qwen4"}

    async def fake_pin(backend, username=None):
        saved.append((backend, username))

    monkeypatch.setattr(router, "_set_llm_backend", fake_set)
    monkeypatch.setattr(backend_pin, "set_pin", fake_pin)
    user = SimpleNamespace(username="admin")
    result = await router.admin_set_llm_backend(router.AdminBackendRequest(backend="x"), user)
    assert saved == [("cloud:qwen4", "admin")]
    assert result["pinned"] == "cloud:qwen4"


async def test_failed_switch_does_not_pin(monkeypatch):
    from modules.llm import router

    saved = []

    async def fake_set(request, user):
        return {"status": "error", "backend": "vllm"}

    async def fake_pin(backend, username=None):
        saved.append(backend)

    monkeypatch.setattr(router, "_set_llm_backend", fake_set)
    monkeypatch.setattr(backend_pin, "set_pin", fake_pin)
    await router.admin_set_llm_backend(
        router.AdminBackendRequest(backend="vllm"), SimpleNamespace(username="admin")
    )
    assert saved == []
