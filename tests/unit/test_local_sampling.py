"""Local Qwen sampling defaults, top_k, and the mixed-script reply guard."""

from cloud_llm_service import (
    LOCAL_GENERATION_DEFAULTS,
    OpenAICompatibleProvider,
    fix_homoglyphs,
    script_mix_words,
)


def _provider(ptype="strata", config=None):
    return OpenAICompatibleProvider(
        {
            "id": "t",
            "provider_type": ptype,
            "model_name": "qwen4-35b-a3b-ud-iq4_xs",
            "base_url": "http://127.0.0.1:8090/v1",
            "api_key": "k",
            "config": config if config is not None else {"local_profile": "strata-text"},
        }
    )


def test_local_profiles_get_low_temperature_defaults():
    for ptype in ("strata", "llamacpp"):
        payload = _provider(ptype)._build_request_json(
            "m", [{"role": "user", "content": "x"}], stream=False
        )
        assert payload["temperature"] == LOCAL_GENERATION_DEFAULTS["temperature"]
        assert payload["top_p"] == LOCAL_GENERATION_DEFAULTS["top_p"]
        assert payload["top_k"] == LOCAL_GENERATION_DEFAULTS["top_k"]


def test_saved_config_wins_over_defaults():
    p = _provider(config={"local_profile": "strata-text", "temperature": 0.6, "top_k": 40})
    payload = p._build_request_json("m", [], stream=False)
    assert payload["temperature"] == 0.6
    assert payload["top_k"] == 40
    assert payload["top_p"] == LOCAL_GENERATION_DEFAULTS["top_p"]


def test_cloud_providers_get_no_top_k():
    p = _provider("openrouter", config={"top_k": 20})
    payload = p._build_request_json("m", [], stream=False)
    assert "top_k" not in payload
    assert payload["temperature"] == 0.7


def test_script_mix_words():
    assert script_mix_words("Уточню, поэтомуcalculate позже") == ["поэтомуcalculate"]
    assert script_mix_words("Эта seriю и mentionую") == ["seriю", "mentionую"]
    # markings copied from the client and brand names are not splices
    assert script_mix_words("Шкаф 1Ex db IIВ, клеммы WAGO 221-613") == []


def test_fix_homoglyphs():
    assert fix_homoglyphs("в Mурманск") == "в Мурманск"
    # a real splice keeps its Latin letters: nothing to swap safely
    assert fix_homoglyphs("seriю") == "seriю"
    assert fix_homoglyphs("WAGO и IEK") == "WAGO и IEK"


def test_guard_regenerates_a_mixed_reply_once():
    p = _provider()
    calls = []

    def fake(messages, params=None):
        calls.append(params)
        return "Добрый день! Уточню цену."

    p._generate_non_stream = fake
    out = p._guard_script_mix([], "Добрый день! поэтомуcalculate", None)
    assert out == "Добрый день! Уточню цену."
    assert calls == [{"temperature": 0.1}]


def test_guard_leaves_clean_reply_alone():
    p = _provider()
    p._generate_non_stream = lambda *a, **k: (_ for _ in ()).throw(AssertionError("no retry"))
    assert p._guard_script_mix([], "Добрый день, в Mурманск доставим.", None) == (
        "Добрый день, в Мурманск доставим."
    )
