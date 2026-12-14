"""Photos reach the model as images: chat facade → provider → Claude bridge CLI."""

import base64
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from modules.chat import facade, image_service


BRIDGE = Path(__file__).resolve().parents[2] / "services" / "bridge"


def _llm(provider_type: str, **runtime) -> SimpleNamespace:
    return SimpleNamespace(
        provider=SimpleNamespace(provider_type=provider_type, runtime_params=runtime)
    )


@pytest.fixture
def images_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(image_service, "IMAGES_DIR", tmp_path)
    session = tmp_path / "chat_1"
    session.mkdir()
    Image.new("RGB", (4000, 3000), "red").save(session / "file_1.jpg")
    (session / "file_2.pdf").write_bytes(b"%PDF-1.4")
    return tmp_path


def test_supports_vision():
    assert facade._supports_vision(_llm("claude_bridge"))
    assert facade._supports_vision(_llm("openai"))
    assert not facade._supports_vision(_llm("openrouter"))
    assert facade._supports_vision(_llm("openrouter", supports_vision=True))
    assert not facade._supports_vision(_llm("claude_bridge", supports_vision=False))
    assert not facade._supports_vision(SimpleNamespace())  # vLLM: no .provider


async def test_attach_images_to_last_user_message(images_dir):
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "старое"},
        {"role": "assistant", "content": "ответ"},
        {"role": "user", "content": "Что на фото?"},
    ]
    meta = {"images": [{"filename": "file_1.jpg"}, {"filename": "file_2.pdf"}]}
    out = await facade._attach_images(messages, "chat_1", meta, _llm("claude_bridge"))

    assert out[1]["content"] == "старое"
    assert messages[3]["content"] == "Что на фото?"  # input not mutated
    parts = out[3]["content"]
    assert parts[0] == {"type": "text", "text": "Что на фото?"}
    assert len(parts) == 2  # PDF is not an image — it stays OCR/text only
    url = parts[1]["image_url"]["url"]
    assert url.startswith("data:image/jpeg;base64,")
    img = Image.open(__import__("io").BytesIO(base64.b64decode(url.split(",", 1)[1])))
    assert max(img.size) == facade.VISION_MAX_SIDE


async def test_attach_images_skipped_without_vision(images_dir):
    messages = [{"role": "user", "content": "x"}]
    meta = {"images": [{"filename": "file_1.jpg"}]}
    assert await facade._attach_images(messages, "chat_1", meta, SimpleNamespace()) is messages
    assert await facade._attach_images(messages, "chat_1", None, _llm("openai")) is messages


def test_faq_check_accepts_multipart_content():
    from cloud_llm_service import CloudLLMService

    svc = CloudLLMService.__new__(CloudLLMService)
    svc.faq = {"привет": "Здравствуйте!"}
    svc._apply_faq_templates = lambda r: r
    calls = []
    svc.provider = SimpleNamespace(
        generate_response_from_messages=lambda m, s, params=None: calls.append(m) or "llm"
    )
    content = [{"type": "text", "text": "привет"}, {"type": "image_url", "image_url": {}}]
    assert svc.generate_response_from_messages([{"role": "user", "content": content}]) == (
        "Здравствуйте!"
    )


# ─── bridge ────────────────────────────────────────────────────


@pytest.fixture
def bridge(monkeypatch):
    monkeypatch.syspath_prepend(str(BRIDGE))
    for name in [m for m in sys.modules if m == "src" or m.startswith("src.")]:
        monkeypatch.delitem(sys.modules, name)
    from src.providers.claude.provider import ClaudeProvider
    from src.utils.content import split_native_images

    return ClaudeProvider, split_native_images


def _data_url(mime: str, payload: bytes = b"img") -> str:
    return f"data:{mime};base64," + base64.b64encode(payload).decode()


def test_split_native_images(bridge):
    _, split = bridge
    content = [
        {"type": "text", "text": "смотри"},
        {"type": "image_url", "image_url": {"url": _data_url("image/jpeg")}},
        {"type": "image_url", "image_url": {"url": _data_url("application/pdf")}},
        {"type": "image_url", "image_url": {"url": "https://example.com/a.png"}},
    ]
    rest, images = split(content)
    assert [p["type"] for p in rest] == ["text", "image_url", "image_url"]
    assert images == [
        {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/jpeg",
                "data": base64.b64encode(b"img").decode(),
            },
        }
    ]
    assert split("plain") == ("plain", [])


def test_bridge_takes_images_from_current_turn_only(bridge):
    provider_cls, _ = bridge
    old = [{"type": "image_url", "image_url": {"url": _data_url("image/png")}}]
    messages = [
        {"role": "user", "content": old},
        {"role": "assistant", "content": "ок"},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "а это?"},
                {"type": "image_url", "image_url": {"url": _data_url("image/webp")}},
            ],
        },
    ]
    out, images = provider_cls._take_images(messages)
    assert [i["source"]["media_type"] for i in images] == ["image/webp"]
    assert out[2]["content"] == [{"type": "text", "text": "а это?"}]
    assert out[0]["content"] == old


def test_bridge_command_uses_stream_json_input_for_images(bridge):
    provider_cls, _ = bridge
    provider = provider_cls.__new__(provider_cls)
    provider.cli_path = "claude"
    provider.settings = SimpleNamespace(claude_permission_level="chat")
    cmd = provider._build_command("sonnet", stream=False, stream_input=True)
    assert cmd[cmd.index("--input-format") + 1] == "stream-json"
    assert cmd[cmd.index("--output-format") + 1] == "stream-json"
    assert "--verbose" in cmd
    plain = provider._build_command("sonnet", stream=False)
    assert "--input-format" not in plain
    assert plain[plain.index("--output-format") + 1] == "json"


async def test_bridge_sends_images_as_stream_json_message(bridge, monkeypatch):
    provider_cls, _ = bridge
    provider = provider_cls.__new__(provider_cls)
    provider.cli_path = "claude"
    provider.settings = SimpleNamespace(claude_permission_level="chat")
    seen = {}

    async def fake_sync(cmd, model, prompt, stream_json=False):
        seen.update(cmd=cmd, prompt=prompt, stream_json=stream_json)
        return {"content": "ok"}

    monkeypatch.setattr(provider, "_sync_complete", fake_sync)
    monkeypatch.setattr(provider, "_get_thinking_keyword", lambda t: None, raising=False)
    messages = [
        {"role": "system", "content": "sys"},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "Что на фото?"},
                {"type": "image_url", "image_url": {"url": _data_url("image/jpeg")}},
            ],
        },
    ]
    await provider.complete(messages, "sonnet")
    assert seen["stream_json"] is True
    payload = json.loads(seen["prompt"])
    content = payload["message"]["content"]
    assert payload["type"] == "user"
    assert content[0]["type"] == "text" and "Что на фото?" in content[0]["text"]
    assert content[1]["type"] == "image"
    assert "[Attached file" not in content[0]["text"]
