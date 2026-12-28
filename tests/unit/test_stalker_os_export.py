"""Read-only feed for STALKER OS: token gate, nginx refusal, keyset pages, amo token."""

from contextlib import asynccontextmanager
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from modules.stalker_os import router as export


TOKEN = "s" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class _Offer:
    def __init__(self, i, source="site"):
        self.id, self.source, self.source_key = i, source, str(i)
        self.supplier_name, self.article, self.name = None, f"A-{i}", f"Товар {i}"
        self.brand = self.category = self.url = None
        self.price, self.currency, self.in_stock = 100.0 * i, "KZT", None
        self.stock_qty = self.lead_time_days = None
        self.extra = '{"suppliers": [{"supplier": "EKF", "qty": 5}]}' if i == 1 else "not json"
        self.updated = datetime(2026, 12, 27)


@pytest.fixture
def client(monkeypatch):
    rows = [_Offer(1), _Offer(2), _Offer(3)]
    seen = {}

    class _Result:
        def __init__(self, items):
            self.items = items

        def scalars(self):
            return iter(self.items)

    class _Session:
        async def execute(self, stmt):
            params = stmt.compile().params
            seen.update(params)
            after = next(v for k, v in params.items() if k.startswith("id_"))
            limit = next(v for k, v in params.items() if k.startswith("param_"))
            return _Result([r for r in rows if r.id > after][:limit])

    @asynccontextmanager
    async def _session():
        yield _Session()

    monkeypatch.setattr(export, "AsyncSessionLocal", _session)
    app = FastAPI()
    app.include_router(export.router)
    return TestClient(app)


def test_hidden_without_env_token(client, monkeypatch):
    monkeypatch.delenv("STALKER_OS_SYNC_TOKEN", raising=False)
    assert client.get("/internal/stalker-os/offers?source=site", headers=AUTH).status_code == 404
    monkeypatch.setenv("STALKER_OS_SYNC_TOKEN", "short")
    assert client.get("/internal/stalker-os/offers?source=site", headers=AUTH).status_code == 404


def test_token_checked_and_nginx_refused(client, monkeypatch):
    monkeypatch.setenv("STALKER_OS_SYNC_TOKEN", TOKEN)
    url = "/internal/stalker-os/offers?source=site"
    assert client.get(url).status_code == 401
    assert client.get(url, headers={"Authorization": "Bearer " + "x" * 32}).status_code == 401
    assert client.get(url, headers={**AUTH, "X-Forwarded-For": "1.2.3.4"}).status_code == 404
    assert client.get(url, headers={**AUTH, "X-Real-IP": "1.2.3.4"}).status_code == 404
    assert client.get(url, headers=AUTH).status_code == 200


def test_keyset_pages(client, monkeypatch):
    monkeypatch.setenv("STALKER_OS_SYNC_TOKEN", TOKEN)
    r = client.get("/internal/stalker-os/offers?source=site&limit=2", headers=AUTH).json()
    assert [i["id"] for i in r["items"]] == [1, 2] and r["next_after_id"] == 2
    assert r["items"][0]["extra"]["suppliers"][0]["supplier"] == "EKF"
    assert r["items"][1]["extra"] is None
    r = client.get("/internal/stalker-os/offers?source=site&after_id=2&limit=2", headers=AUTH)
    assert [i["id"] for i in r.json()["items"]] == [3] and r.json()["next_after_id"] is None
    bad = client.get("/internal/stalker-os/offers?source=x", headers=AUTH)
    assert bad.status_code == 400


def test_amo_token_comes_from_the_secretary_refresh(client, monkeypatch):
    from modules.crm import router as crm_router

    async def fake_valid(workspace_id=None):
        return {
            "subdomain": "acme",
            "access_token": "AT",
            "refresh_token": "RT",
            "token_expires_at": "2026-12-29T00:00:00",
        }

    monkeypatch.setattr(crm_router, "_get_valid_token", fake_valid)
    monkeypatch.setenv("STALKER_OS_SYNC_TOKEN", TOKEN)
    body = client.get("/internal/stalker-os/amo-token", headers=AUTH).json()
    assert body == {"subdomain": "acme", "access_token": "AT", "expires_at": "2026-12-29T00:00:00"}
    assert "refresh_token" not in body
