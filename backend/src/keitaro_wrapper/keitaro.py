from typing import TypeVar

import httpx
from pydantic import BaseModel, Field, JsonValue, TypeAdapter, ValidationError

ResponseT = TypeVar("ResponseT")


class CatalogItem(BaseModel):
    id: int
    name: str
    state: str | None = None


class Campaign(CatalogItem):
    alias: str
    domain_id: int | None = None
    group_id: int | None = None
    traffic_source_id: int | None = None


class StreamOffer(BaseModel):
    offer_id: int
    share: int
    state: str = "active"
    id: int | None = None


class StreamFilter(BaseModel):
    name: str
    mode: str
    payload: JsonValue = None


class Stream(BaseModel):
    id: int
    name: str
    schema_type: str = Field(alias="schema")
    position: int = 0
    type: str = "regular"
    state: str = "active"
    action_type: str | None = None
    action_payload: JsonValue = None
    filters: list[StreamFilter] = Field(default_factory=list)
    offers: list[StreamOffer] = Field(default_factory=list)


class KeitaroError(Exception):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


_CATALOG = TypeAdapter(list[CatalogItem])
_CAMPAIGNS = TypeAdapter(list[Campaign])
_CAMPAIGN = TypeAdapter(Campaign)
_STREAMS = TypeAdapter(list[Stream])
_STREAM = TypeAdapter(Stream)

_HTTP_ERRORS = {
    400: "Keitaro отклонил параметры запроса.",
    401: "Keitaro отклонил ключ Admin API.",
    402: "Admin API недоступен для этого аккаунта Keitaro.",
    403: "У ключа Admin API нет доступа к этой операции.",
    404: "Объект в Keitaro не найден.",
    406: "Keitaro отклонил параметры запроса.",
    409: "Изменение конфликтует с данными в Keitaro.",
    422: "Keitaro отклонил параметры запроса.",
    429: "Keitaro ограничил частоту запросов. Повторите позже.",
}


class KeitaroClient:
    def __init__(self, http: httpx.AsyncClient, api_url: str, api_key: str) -> None:
        self._http = http
        self._api_url = api_url.rstrip("/")
        self._headers = {"Api-Key": api_key, "Accept": "application/json"}

    async def _send(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        payload: dict[str, object] | None = None,
    ) -> httpx.Response:
        try:
            response = await self._http.request(
                method,
                f"{self._api_url}/{path}",
                params=params,
                json=payload,
                headers=self._headers,
                follow_redirects=False,
            )
        except httpx.TimeoutException as exc:
            raise KeitaroError("Keitaro не ответил вовремя.") from exc
        except httpx.RequestError as exc:
            raise KeitaroError("Не удалось подключиться к Keitaro.") from exc

        if not response.is_success:
            message = _HTTP_ERRORS.get(response.status_code, f"Keitaro вернул ошибку HTTP {response.status_code}.")
            raise KeitaroError(message, response.status_code)
        return response

    async def _request(
        self,
        method: str,
        path: str,
        result: TypeAdapter[ResponseT],
        *,
        params: dict[str, str] | None = None,
        payload: dict[str, object] | None = None,
    ) -> ResponseT:
        response = await self._send(method, path, params=params, payload=payload)
        try:
            return result.validate_json(response.content)
        except ValidationError as exc:
            raise KeitaroError("Ответ Keitaro имеет неожиданный формат.") from exc

    async def _list_catalog(self, path: str, *, params: dict[str, str] | None = None) -> list[CatalogItem]:
        entries = await self._request("GET", path, _CATALOG, params=params)
        return [entry for entry in entries if entry.state != "deleted"]

    async def list_campaigns(self) -> list[Campaign]:
        campaigns = await self._request("GET", "campaigns", _CAMPAIGNS)
        return [campaign for campaign in campaigns if campaign.state != "deleted"]

    async def list_domains(self) -> list[CatalogItem]:
        return await self._list_catalog("domains")

    async def list_groups(self) -> list[CatalogItem]:
        return await self._list_catalog("groups", params={"type": "campaigns"})

    async def list_sources(self) -> list[CatalogItem]:
        return await self._list_catalog("traffic_sources")

    async def list_offers(self) -> list[CatalogItem]:
        return await self._list_catalog("offers")

    async def get_campaign(self, campaign_id: int) -> Campaign:
        return await self._request("GET", f"campaigns/{campaign_id}", _CAMPAIGN)

    async def create_campaign(
        self,
        *,
        name: str,
        alias: str,
        domain_id: int,
        group_id: int,
        traffic_source_id: int,
    ) -> Campaign:
        return await self._request(
            "POST",
            "campaigns",
            _CAMPAIGN,
            payload={
                "name": name,
                "alias": alias,
                "type": "position",
                "state": "disabled",
                "domain_id": domain_id,
                "group_id": group_id,
                "traffic_source_id": traffic_source_id,
            },
        )

    async def activate_campaign(self, campaign_id: int) -> Campaign:
        return await self._request("PUT", f"campaigns/{campaign_id}", _CAMPAIGN, payload={"state": "active"})

    async def list_streams(self, campaign_id: int) -> list[Stream]:
        streams = await self._request("GET", f"campaigns/{campaign_id}/streams", _STREAMS)
        return sorted((stream for stream in streams if stream.state != "deleted"), key=lambda stream: stream.position)

    async def create_geo_stream(self, campaign_id: int, country_code: str) -> Stream:
        return await self._request(
            "POST",
            "streams",
            _STREAM,
            payload={
                "campaign_id": campaign_id,
                "name": f"Geo {country_code}",
                "type": "regular",
                "position": 1,
                "state": "active",
                "collect_clicks": True,
                "schema": "redirect",
                "action_type": "http",
                "action_payload": "https://google.com",
                "filters": [{"name": "country", "mode": "accept", "payload": [country_code]}],
            },
        )

    async def create_offer_stream(self, campaign_id: int, offer_id: int) -> Stream:
        return await self._request(
            "POST",
            "streams",
            _STREAM,
            payload={
                "campaign_id": campaign_id,
                "name": "Офферы",
                "type": "default",
                "position": 2,
                "state": "active",
                "collect_clicks": True,
                "schema": "landings",
                "action_type": "http",
                "offers": [{"offer_id": offer_id, "share": 100, "state": "active"}],
            },
        )

    async def update_stream_offers(self, stream_id: int, offers: list[StreamOffer]) -> Stream:
        return await self._request(
            "PUT",
            f"streams/{stream_id}",
            _STREAM,
            payload={"offers": [offer.model_dump(include={"offer_id", "share", "state"}) for offer in offers]},
        )
