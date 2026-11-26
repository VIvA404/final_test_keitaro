"""Run with TEST_DATABASE_URL pointing to a dedicated PostgreSQL database migrated to head."""

import asyncio
import json
import os
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from functools import partial
from typing import Any
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import Delete, delete

from keitaro_wrapper import main
from keitaro_wrapper.config import Settings
from keitaro_wrapper.database import CampaignCreation, StreamOfferPreference, create_session_factory

KEITARO_BASE_URL = "https://keitaro.test/admin_api/v1"
API_PATH = "/admin_api/v1/"


@pytest.fixture
def database_url() -> str:
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL must point to a dedicated, migrated PostgreSQL test database.")
    return url


@asynccontextmanager
async def open_api(
    database_url: str, monkeypatch: pytest.MonkeyPatch, respond: Callable[[httpx.Request], httpx.Response]
) -> AsyncGenerator[httpx.AsyncClient, None]:
    with monkeypatch.context() as patch:
        patch.setattr(main, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(respond)))
        app = main.create_app(
            Settings(
                database_url=database_url,
                keitaro_base_url=KEITARO_BASE_URL,
                keitaro_api_key=SecretStr("test-key"),
            )
        )
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://api.test") as api,
        ):
            yield api


@asynccontextmanager
async def delete_test_records_afterwards(database_url: str, statement: Delete) -> AsyncGenerator[None, None]:
    engine, sessions = create_session_factory(Settings(database_url=database_url).database_url)
    try:
        yield
    finally:
        try:
            async with sessions.begin() as session:
                await session.execute(statement)
        finally:
            await engine.dispose()


@pytest.mark.parametrize("lost_response", ["campaign", "geo", "fallback", "activate"])
def test_creation_recovers_lost_keitaro_mutation_response(
    database_url: str, monkeypatch: pytest.MonkeyPatch, lost_response: str
) -> None:
    key = uuid4().hex
    campaign_id = 1041
    campaign: dict[str, Any] = {}
    streams: list[dict[str, Any]] = []
    writes: list[str] = []
    catalog = {
        "domains": [{"id": 7, "name": "tracking.test"}],
        "groups": [{"id": 8, "name": "Campaigns"}],
        "traffic_sources": [{"id": 9, "name": "Search"}],
        "offers": [{"id": 10, "name": "Trial"}],
    }

    def applied(request: httpx.Request, action: str, result: dict[str, Any]) -> httpx.Response:
        writes.append(action)
        if action == lost_response and writes.count(action) == 1:
            raise httpx.ReadTimeout("Response lost after mutation", request=request)
        return httpx.Response(200, json=result)

    def respond(request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix(API_PATH)
        match request.method, path:
            case "GET", "campaigns":
                return httpx.Response(200, json=[campaign] if campaign else [])
            case "GET", _ if path in catalog:
                return httpx.Response(200, json=catalog[path])
            case "GET", _ if path == f"campaigns/{campaign_id}/streams":
                return httpx.Response(200, json=streams)
            case "POST", "campaigns":
                assert not campaign
                campaign.update(id=campaign_id, **json.loads(request.content))
                return applied(request, "campaign", campaign)
            case "POST", "streams":
                assert campaign["state"] == "disabled"
                stream = json.loads(request.content)
                assert stream["campaign_id"] == campaign_id
                assert stream["position"] == len(streams) + 1
                stream["id"] = 2000 + stream["position"]
                streams.append(stream)
                return applied(request, "geo" if stream["position"] == 1 else "fallback", stream)
            case "PUT", _ if path == f"campaigns/{campaign_id}":
                assert len(streams) == 2
                campaign.update(json.loads(request.content))
                return applied(request, "activate", campaign)
        pytest.fail(f"Unexpected Keitaro request: {request.method} {request.url}")

    async def scenario() -> None:
        payload = {"name": "GER test", "country_code": "de", "offer_id": 10}
        headers = {"Idempotency-Key": key}
        records = delete(CampaignCreation).where(CampaignCreation.idempotency_key == key)
        async with delete_test_records_afterwards(database_url, records):
            async with open_api(database_url, monkeypatch, respond) as api:
                failed = await api.post("/api/campaigns", json=payload, headers=headers)
                assert failed.status_code == 502, failed.text

            async with open_api(database_url, monkeypatch, respond) as api:
                conflict = await api.post("/api/campaigns", json={**payload, "offer_id": 9}, headers=headers)
                assert conflict.status_code == 409, conflict.text
                retry = await api.post("/api/campaigns", json=payload, headers=headers)
                assert retry.status_code == 201, retry.text
                assert retry.json() == {"id": campaign_id, "name": "GER test", "alias": campaign["alias"]}
                replay = await api.post("/api/campaigns", json=payload, headers=headers)
                assert replay.status_code == 201, replay.text
                assert replay.json() == retry.json()

        assert writes == ["campaign", "geo", "fallback", "activate"]
        assert (campaign["domain_id"], campaign["group_id"], campaign["traffic_source_id"]) == (7, 8, 9)
        assert campaign["state"] == "active"
        assert streams[0]["filters"] == [{"name": "country", "mode": "accept", "payload": ["DE"]}]
        assert streams[1]["offers"] == [{"offer_id": 10, "share": 100, "state": "active"}]

    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(scenario())


def test_pins_removals_and_restoration_survive_application_restart(
    database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    stream_id = (uuid4().int % (10**12)) + 1
    campaign = {"id": 1042, "name": "Editable campaign", "alias": "editable", "state": "active"}
    disabled_offer = {"offer_id": 14, "share": 20, "state": "disabled"}
    stream: dict[str, Any] = {
        "id": stream_id,
        "name": "Offers",
        "position": 1,
        "schema": "landings",
        "offers": [
            {"offer_id": 11, "share": 50, "state": "active"},
            {"offer_id": 12, "share": 50, "state": "active"},
            disabled_offer,
        ],
    }
    offer_updates: list[list[dict[str, Any]]] = []
    campaign_path = f"campaigns/{campaign['id']}"
    api_path = f"/api/{campaign_path}"
    update_path = f"{api_path}/streams/{stream_id}/offers"

    def respond(request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix(API_PATH)
        match request.method, path:
            case "GET", "offers":
                return httpx.Response(
                    200, json=[{"id": offer_id, "name": f"Offer {offer_id}"} for offer_id in range(11, 15)]
                )
            case "GET", _ if path == campaign_path:
                return httpx.Response(200, json=campaign)
            case "GET", _ if path == f"{campaign_path}/streams":
                return httpx.Response(200, json=[stream])
            case "PUT", _ if path == f"streams/{stream_id}":
                body = json.loads(request.content)
                assert set(body) == {"offers"}
                assert body["offers"][-1] == disabled_offer
                stream["offers"] = body["offers"]
                offer_updates.append(body["offers"])
                return httpx.Response(200, json=stream)
        pytest.fail(f"Unexpected Keitaro request: {request.method} {request.url}")

    def offer_states(detail: dict[str, Any]) -> dict[int, tuple[int, str, bool]]:
        return {row["offer_id"]: (row["share"], row["state"], row["pinned"]) for row in detail["streams"][0]["offers"]}

    async def scenario() -> None:
        records = delete(StreamOfferPreference).where(StreamOfferPreference.stream_id == stream_id)
        assignments = [{"offer_id": 11, "pinned_share": 31}, {"offer_id": 12}, {"offer_id": 13}]
        pinned_states = {
            11: (31, "active", True),
            12: (35, "active", False),
            13: (34, "active", False),
            14: (20, "disabled", False),
        }
        async with delete_test_records_afterwards(database_url, records):
            async with open_api(database_url, monkeypatch, respond) as api:
                initial = await api.get(api_path)
                assert initial.status_code == 200, initial.text
                update = {"revision": initial.json()["streams"][0]["revision"], "offers": assignments}
                pinned = await api.put(update_path, json=update)
                assert pinned.status_code == 200, pinned.text
                assert offer_states(pinned.json()) == pinned_states
                stale = await api.put(update_path, json=update)
                assert stale.status_code == 409, stale.text
                assert len(offer_updates) == 1

            async with open_api(database_url, monkeypatch, respond) as api:
                detail = await api.get(api_path)
                assert detail.status_code == 200, detail.text
                assert offer_states(detail.json()) == pinned_states
                removed = await api.put(
                    update_path,
                    json={
                        "revision": detail.json()["streams"][0]["revision"],
                        "offers": [assignments[0], assignments[2]],
                    },
                )
                assert removed.status_code == 200, removed.text
                assert offer_states(removed.json()) == {
                    **pinned_states,
                    12: (0, "removed", False),
                    13: (69, "active", False),
                }
                assert [row["offer_id"] for row in offer_updates[-1]] == [11, 13, 14]

            async with open_api(database_url, monkeypatch, respond) as api:
                detail = await api.get(api_path)
                assert detail.status_code == 200, detail.text
                assert offer_states(detail.json()) == offer_states(removed.json())
                restored = await api.put(
                    update_path,
                    json={"revision": detail.json()["streams"][0]["revision"], "offers": assignments},
                )
                assert restored.status_code == 200, restored.text
                assert offer_states(restored.json()) == pinned_states
                assert len(offer_updates) == 3

    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(scenario())
