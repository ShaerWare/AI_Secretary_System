"""The chat's context bar is sized for the model that will answer, not the global LLM.

On prod the global backend is Claude (200K) while self-signups are pinned to the local
Qwen4 (128K): sizing by the global LLM showed «200K» to every user.
"""

from types import SimpleNamespace

import modules.chat.router as chat_router
from app.utils.tokens import get_context_window
from modules.core.signup import SIGNUP_ROLE


PROVIDERS = {
    "llamacpp-qwen4": {"id": "llamacpp-qwen4", "model_name": "qwen4"},
    "strata-qwen4-text": {"id": "strata-qwen4-text", "model_name": "qwen4-35b-a3b-ud-iq4_xs"},
    "gemini-default": {"id": "gemini-default", "model_name": "gemini-2.5-flash"},
}


def _patch(monkeypatch, signup_backend="cloud:llamacpp-qwen4"):
    async def get_provider(provider_id, owner_id=None, workspace_id=None):
        return PROVIDERS.get(provider_id)

    async def fake_signup_backend():
        return signup_backend

    monkeypatch.setattr(chat_router.cloud_provider_service, "get_provider", get_provider)
    monkeypatch.setattr(chat_router, "signup_llm_backend", fake_signup_backend)
    container = SimpleNamespace(llm_service=SimpleNamespace(model_name="sonnet"))
    monkeypatch.setattr(chat_router, "get_container", lambda: container)


async def test_self_signup_sized_for_pinned_local_model(monkeypatch):
    _patch(monkeypatch)
    user = SimpleNamespace(role=SIGNUP_ROLE)
    # Whatever the client asks for, a self-signup is answered by the local model.
    model = await chat_router._token_usage_model(user, "cloud:gemini-default")
    assert model == "qwen4"
    assert get_context_window(model) == 131_072


async def test_chosen_backend_wins_over_global(monkeypatch):
    _patch(monkeypatch)
    user = SimpleNamespace(role="admin")
    model = await chat_router._token_usage_model(user, "cloud:strata-qwen4-text")
    assert get_context_window(model) == 131_072


async def test_no_choice_falls_back_to_global(monkeypatch):
    _patch(monkeypatch)
    user = SimpleNamespace(role="admin")
    assert await chat_router._token_usage_model(user, None) == "sonnet"
    assert await chat_router._token_usage_model(user, "cloud:missing") == "sonnet"
