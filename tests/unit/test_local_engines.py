"""Local LLM engines (llama.cpp / Strata) sharing the workstation GPU."""

import pytest

from modules.llm import local_engines as le


@pytest.fixture
def state_file(tmp_path, monkeypatch):
    path = tmp_path / "local_engine.json"
    monkeypatch.setattr(le, "STATE_FILE", path)
    return path


def test_profile_of_provider_reads_config_and_defaults():
    assert le.profile_of_provider({"provider_type": "gemini"}) is None
    assert le.profile_of_provider({"provider_type": "llamacpp"}).id == "llamacpp"
    assert le.profile_of_provider({"provider_type": "strata"}).id == "strata-text"
    row = {"provider_type": "llamacpp", "config": '{"local_profile": "llamacpp-mtp-text"}'}
    assert le.profile_of_provider(row).id == "llamacpp-mtp-text"
    # a profile of the other engine family is ignored
    row = {"provider_type": "strata", "config": {"local_profile": "llamacpp-mtp"}}
    assert le.profile_of_provider(row).id == "strata-text"


def test_every_engine_has_a_voice_and_a_text_profile():
    for engine in ("llamacpp", "strata"):
        kinds = {p.xtts for p in le.PROFILES.values() if p.engine == engine}
        assert kinds == {True, False}
    # text-only llama.cpp keeps fewer expert layers on the CPU than its XTTS twin
    assert le.PROFILES["llamacpp-text"].ncmoe < le.PROFILES["llamacpp"].ncmoe
    assert le.PROFILES["llamacpp-mtp-text"].ncmoe < le.PROFILES["llamacpp-mtp"].ncmoe


def test_xtts_wanted_follows_active_profile(state_file):
    assert le.xtts_wanted() is True  # no state: XTTS loads as before
    le._write_state(active="strata-text")
    assert le.active_profile().id == "strata-text"
    assert le.xtts_wanted() is False
    le._write_state(active="strata")
    assert le.xtts_wanted() is True
    le._write_state(active=None)
    assert le.active_profile() is None and le.xtts_wanted() is True


def test_strata_command_reserves_vram_only_for_voice_profile():
    voice = le.strata_command(le.PROFILES["strata"])
    text = le.strata_command(le.PROFILES["strata-text"])
    assert "--set" in voice and "vram-reserve-mib=1536" in voice
    assert "--set" not in text
    for cmd in (voice, text):
        assert cmd[cmd.index("--port") + 1] == str(le.ENGINE_PORT)
        assert "--no-tui" in cmd and "--yes" in cmd and "--restart" in cmd


async def test_switch_stops_engines_then_fixes_xtts_then_starts(state_file, monkeypatch):
    calls = []
    monkeypatch.setattr(le, "_stop_llamacpp", lambda: calls.append("stop-llama"))
    monkeypatch.setattr(le, "_stop_strata", lambda: calls.append("stop-strata"))
    monkeypatch.setattr(le, "_start_strata", lambda p: calls.append(f"start-{p.id}"))
    monkeypatch.setattr(le, "_start_llamacpp", lambda p: calls.append(f"start-{p.id}"))

    import modules.speech.startup as speech

    async def unload():
        calls.append("unload-xtts")

    async def load():
        calls.append("load-xtts")

    monkeypatch.setattr(speech, "unload_xtts", unload)
    monkeypatch.setattr(speech, "load_xtts", load)

    manager = le.LocalEngineManager()
    await manager.switch("strata-text")
    assert calls == ["stop-strata", "stop-llama", "unload-xtts", "start-strata-text"]
    assert le.read_state()["active"] == "strata-text"
    assert manager.last_error is None and manager.switching_to is None

    calls.clear()
    await manager.switch("llamacpp-mtp")
    assert calls == ["stop-strata", "stop-llama", "load-xtts", "start-llamacpp-mtp"]


@pytest.fixture
def gpu_calls(state_file, monkeypatch):
    """Everything that touches the GPU on stop, recorded in order."""
    import modules.speech.startup as speech
    import service_manager

    calls = []
    vllm = {"status": "ok"}

    def record(name):
        async def _record():
            calls.append(name)

        return _record

    class Services:
        async def stop_service(self, name):
            calls.append(f"stop-{name}")
            return vllm

    monkeypatch.setattr(le, "_stop_llamacpp", lambda: calls.append("stop-llama"))
    monkeypatch.setattr(le, "_stop_strata", lambda: calls.append("stop-strata"))
    monkeypatch.setattr(speech, "unload_xtts", record("unload-xtts"))
    monkeypatch.setattr(speech, "load_xtts", record("load-xtts"))
    monkeypatch.setattr(service_manager, "get_service_manager", Services)
    return calls, vllm


async def test_stop_brings_xtts_back_and_leaves_vllm(gpu_calls):
    calls, _ = gpu_calls
    le._write_state(active="strata-text")
    await le.LocalEngineManager().stop()
    assert calls == ["stop-strata", "stop-llama", "load-xtts"]
    assert le.active_profile() is None and le.xtts_wanted() is True


async def test_stop_with_free_gpu_clears_the_card_and_keeps_xtts_off(gpu_calls, monkeypatch):
    calls, _ = gpu_calls
    monkeypatch.setattr(le, "_start_strata", lambda p: None)
    manager = le.LocalEngineManager()
    await manager.stop(free_gpu=True)
    assert calls == ["stop-strata", "stop-llama", "unload-xtts", "stop-vllm"]
    assert le.xtts_wanted() is False  # survives a restart
    await manager.switch("strata")
    assert le.xtts_wanted() is True
    await manager.stop()
    assert le.xtts_wanted() is True  # the old flag does not come back


async def test_stop_reports_vllm_that_would_not_stop(gpu_calls):
    _, vllm = gpu_calls
    vllm.update(status="error", message="нет прав")
    with pytest.raises(RuntimeError, match="нет прав"):
        await le.LocalEngineManager().stop(free_gpu=True)


@pytest.fixture
def voices(gpu_calls, monkeypatch):
    """A container whose XTTS voices appear when load_xtts() succeeds."""
    from types import SimpleNamespace

    import app.dependencies as deps
    import modules.speech.startup as speech

    box = SimpleNamespace(anna_voice_service=None, voice_service=None, loads=True)

    async def load():
        gpu_calls[0].append("load-xtts")
        box.anna_voice_service = object() if box.loads else None

    monkeypatch.setattr(speech, "load_xtts", load)
    monkeypatch.setattr(deps, "get_container", lambda: box)
    return box


async def test_xtts_switched_off_by_hand_stays_off_until_switched_on(gpu_calls, voices):
    calls, _ = gpu_calls
    manager = le.LocalEngineManager()
    le._write_state(active="strata")  # a voice profile: XTTS would load on a restart
    await manager.set_xtts(False)
    assert calls == ["unload-xtts"] and le.xtts_wanted() is False
    assert le.active_profile().id == "strata"  # the engine is left alone
    await manager.set_xtts(True)
    assert calls[-1] == "load-xtts" and le.xtts_wanted() is True


async def test_xtts_does_not_start_next_to_a_text_only_engine(gpu_calls, voices):
    calls, _ = gpu_calls
    le._write_state(active="strata-text")
    with pytest.raises(RuntimeError, match="только текст"):
        await le.LocalEngineManager().set_xtts(True)
    assert calls == []


async def test_xtts_that_failed_to_load_is_reported(gpu_calls, voices):
    voices.loads = False
    le._write_state(gpu_free=True)
    with pytest.raises(RuntimeError, match="не загрузилась"):
        await le.LocalEngineManager().set_xtts(True)
    assert le.xtts_wanted() is False


async def test_failed_switch_is_reported_not_raised(state_file, monkeypatch):
    monkeypatch.setattr(le, "_stop_llamacpp", lambda: None)
    monkeypatch.setattr(le, "_stop_strata", lambda: None)

    def boom(_profile):
        raise RuntimeError("no GPU")

    monkeypatch.setattr(le, "_start_llamacpp", boom)

    import modules.speech.startup as speech

    async def noop():
        return None

    monkeypatch.setattr(speech, "load_xtts", noop)

    manager = le.LocalEngineManager()
    await manager.switch("llamacpp")
    assert manager.last_error == "no GPU"
    assert manager.switching_to is None


def test_request_switch_rejects_unknown_profile():
    with pytest.raises(ValueError):
        le.LocalEngineManager().request_switch("nope")


def test_strata_provider_is_local_keyless_offline():
    from cloud_llm_service import KEYLESS_PROVIDER_TYPES, CloudLLMService
    from modules.llm.models import OFFLINE_PROVIDER_TYPES

    assert "strata" in KEYLESS_PROVIDER_TYPES and "strata" in OFFLINE_PROVIDER_TYPES
    svc = CloudLLMService(
        {
            "id": "strata-qwen4",
            "name": "Strata",
            "provider_type": "strata",
            "model_name": le.STRATA_MODEL_ID,
            "api_key": "",
            "base_url": "",
            "enabled": True,
            "config": {"local_profile": "strata-text"},
        }
    )
    provider = svc.provider
    assert provider.base_url == "http://127.0.0.1:8090/v1"
    assert provider.client._trust_env is False
    assert provider.client.timeout.read == 600.0
