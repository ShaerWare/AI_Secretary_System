"""Local Qwen gets its CJK tokens banned; nothing else does.

A quality run on a Russian-speaking chat found Chinese words inside 6 of 45
answers («если хочется关系 разорвать»).
"""

from cloud_llm_service import OpenAICompatibleProvider, local_token_ban


def _provider(provider_type: str, model: str) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        {
            "id": "t",
            "provider_type": provider_type,
            "base_url": "http://127.0.0.1:8090/v1",
            "model_name": model,
            "api_key": "",
        }
    )


def test_ban_covers_cjk_not_cyrillic():
    ban = local_token_ban("strata", "qwen4-35b-a3b-ud-iq4_xs")
    assert ban and len(ban) > 60000
    ids = {i for i, _ in ban}
    assert all(flag is False for _, flag in ban[:10])
    # 159–169 are the lone UTF-8 lead bytes 0xE3–0xED of the byte-level vocab
    assert {159, 169} <= ids
    assert 160 - 33 not in ids  # a plain ASCII byte token


def test_only_local_qwen4_gets_it():
    assert local_token_ban("llamacpp", "Qwen4-35B") is not None
    assert local_token_ban("openai", "qwen4") is None  # cloud: another tokenizer
    assert local_token_ban("strata", "llama-3.1-8b") is None


def test_request_carries_ban_unless_allowed():
    p = _provider("llamacpp", "qwen4-35b-a3b-ud-iq4_xs")
    msgs = [{"role": "user", "content": "привет"}]
    assert "logit_bias" in p._build_request_json(p.model_name, msgs, stream=False)
    body = p._build_request_json(p.model_name, msgs, stream=False, params={"allow_cjk": True})
    assert "logit_bias" not in body
    other = OpenAICompatibleProvider(
        {"id": "d", "provider_type": "deepseek", "model_name": "deepseek-chat", "api_key": "k"}
    )
    assert "logit_bias" not in other._build_request_json("deepseek-chat", msgs, stream=False)
