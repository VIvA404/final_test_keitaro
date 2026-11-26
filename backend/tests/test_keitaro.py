import json

import httpx
import pytest

from keitaro_wrapper.keitaro import KeitaroClient, KeitaroError, StreamOffer

API_URL = "https://keitaro.test/admin_api/v1"


@pytest.mark.asyncio
async def test_creates_two_ordered_streams_before_campaign_activation() -> None:
    campaign = {"id": 21, "name": "Проверка", "alias": "proof", "state": "disabled"}
    requests: list[httpx.Request] = []
    responses = iter(
        [
            campaign,
            {"id": 31, "name": "Geo DE", "schema": "redirect", "type": "regular", "position": 1},
            {"id": 32, "name": "Офферы", "schema": "landings", "type": "default", "position": 2},
            {**campaign, "state": "active"},
        ]
    )

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=next(responses))

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        api = KeitaroClient(http, f"{API_URL}/", "test-key")
        created = await api.create_campaign(
            name="Проверка", alias="proof", domain_id=1813, group_id=10332, traffic_source_id=836
        )
        await api.create_geo_stream(created.id, "DE")
        await api.create_offer_stream(created.id, 18001)
        activated = await api.activate_campaign(created.id)

    assert activated.state == "active"
    assert [(request.method, str(request.url)) for request in requests] == [
        ("POST", f"{API_URL}/campaigns"),
        ("POST", f"{API_URL}/streams"),
        ("POST", f"{API_URL}/streams"),
        ("PUT", f"{API_URL}/campaigns/21"),
    ]
    assert all(request.headers["Api-Key"] == "test-key" for request in requests)

    settings, geo, fallback, activation = (json.loads(request.content) for request in requests)
    assert settings == {
        "name": "Проверка",
        "alias": "proof",
        "type": "position",
        "state": "disabled",
        "domain_id": 1813,
        "group_id": 10332,
        "traffic_source_id": 836,
    }
    assert (geo["campaign_id"], geo["position"], geo["type"], geo["schema"]) == (21, 1, "regular", "redirect")
    assert (geo["action_type"], geo["action_payload"]) == ("http", "https://google.com")
    assert geo["filters"] == [{"name": "country", "mode": "accept", "payload": ["DE"]}]
    assert (fallback["campaign_id"], fallback["position"], fallback["type"], fallback["schema"]) == (
        21,
        2,
        "default",
        "landings",
    )
    assert fallback["offers"] == [{"offer_id": 18001, "share": 100, "state": "active"}]
    assert activation == {"state": "active"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("offers", "expected"),
    [
        (
            [
                StreamOffer(id=91, offer_id=18001, share=100),
                StreamOffer(id=92, offer_id=18002, share=20, state="disabled"),
            ],
            [
                {"offer_id": 18001, "share": 100, "state": "active"},
                {"offer_id": 18002, "share": 20, "state": "disabled"},
            ],
        ),
        ([], []),
    ],
    ids=["replace", "remove-last"],
)
async def test_updates_only_offer_composition(
    offers: list[StreamOffer],
    expected: list[dict[str, int | str]],
) -> None:
    untouched_filter = {"name": "country", "mode": "reject", "payload": ["DE"]}

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "PUT"
        assert str(request.url) == f"{API_URL}/streams/32"
        assert json.loads(request.content) == {"offers": expected}
        return httpx.Response(
            200,
            json={"id": 32, "name": "Офферы", "schema": "landings", "filters": [untouched_filter], "offers": expected},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        updated = await KeitaroClient(http, API_URL, "test-key").update_stream_offers(32, offers)

    assert updated.filters[0].model_dump() == untouched_filter
    assert [offer.offer_id for offer in updated.offers] == [offer.offer_id for offer in offers]


@pytest.mark.asyncio
@pytest.mark.parametrize("status_code", [401, 502])
async def test_http_failure_preserves_status_without_forwarding_upstream_body(status_code: int) -> None:
    def respond(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json={"error": "upstream-diagnostic-marker"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        with pytest.raises(KeitaroError) as error:
            await KeitaroClient(http, API_URL, "test-key").list_offers()

    assert error.value.status_code == status_code
    assert "upstream-diagnostic-marker" not in str(error.value)
