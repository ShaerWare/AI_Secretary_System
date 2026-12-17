"""Landing lead form: ad attribution (UTM, yclid, Metrika ClientID) reaches the Telegram notice."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from modules.channels.widget import router_public
from modules.channels.widget.router_public import _lead_source


def test_lead_source_keeps_only_known_keys():
    raw = {
        "utm_source": " yandex ",
        "utm_campaign": "kp-whatsapp",
        "yclid": 123456789,
        "ym_client_id": "1734400000123456789",
        "evil": "<script>",
        "utm_term": "",
        "gclid": None,
        "referrer": {"nested": "no"},
        "utm_medium": True,
    }
    assert _lead_source(raw) == {
        "utm_source": "yandex",
        "utm_campaign": "kp-whatsapp",
        "yclid": "123456789",
        "ym_client_id": "1734400000123456789",
    }


def test_lead_source_rejects_non_dict_and_trims_long_values():
    assert _lead_source("utm_source=x") == {}
    assert _lead_source(None) == {}
    assert len(_lead_source({"landing": "x" * 1000})["landing"]) == 300


class _FakeResp:
    status_code = 200
    text = "ok"


def _client(monkeypatch, sent: list):
    class _FakeClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, json):
            sent.append(json)
            return _FakeResp()

    async def _no_consent_store(*a, **kw):
        return None

    monkeypatch.setenv("LEAD_TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("LEAD_TELEGRAM_CHAT_ID", "42")
    monkeypatch.setattr(router_public.httpx, "AsyncClient", _FakeClient)
    monkeypatch.setattr(router_public, "_record_lead_consent", _no_consent_store)
    app = FastAPI()
    app.include_router(router_public.router)
    return TestClient(app)


def test_lead_notice_carries_escaped_source(monkeypatch):
    sent: list = []
    client = _client(monkeypatch, sent)
    r = client.post(
        "/widget/lead",
        json={
            "name": "Иван",
            "contact": "+79990000000",
            "consent": True,
            "source": {"utm_source": "yandex", "utm_term": "бот <whatsapp>", "bad": "x"},
        },
    )
    assert r.status_code == 200, r.text
    text = sent[0]["text"]
    assert "📈 <b>Источник:</b>" in text
    assert "utm_source: yandex" in text
    assert "utm_term: бот &lt;whatsapp&gt;" in text
    assert "bad" not in text


def test_lead_without_source_has_no_source_block(monkeypatch):
    sent: list = []
    client = _client(monkeypatch, sent)
    r = client.post("/widget/lead", json={"name": "Иван", "contact": "@ivan", "consent": True})
    assert r.status_code == 200, r.text
    assert "Источник" not in sent[0]["text"]
