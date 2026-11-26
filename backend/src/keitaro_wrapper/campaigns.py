import asyncio
import hashlib
import json
from collections.abc import Sequence
from uuid import uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from .database import CampaignCreation, StreamOfferPreference
from .keitaro import Campaign, CatalogItem, KeitaroClient, Stream, StreamOffer
from .schemas import (
    CampaignCreated,
    CampaignDetail,
    Catalog,
    CreateCampaign,
    NamedResource,
    OfferAssignment,
    OfferDetail,
    OfferUpdate,
    StreamDetail,
)


class CampaignError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


def available_offers(entries: list[CatalogItem]) -> list[CatalogItem]:
    return [entry for entry in entries if entry.state in (None, "active")]


def catalog_id(items: list[CatalogItem], selected: int | None, field: str) -> int:
    if selected is None and len(items) == 1:
        return items[0].id
    if selected is None or all(item.id != selected for item in items):
        raise CampaignError(422, f"Выберите значение для поля «{field}» из справочника Keitaro.")
    return selected


def distribute_shares(offers: list[OfferAssignment]) -> list[StreamOffer]:
    if not offers:
        return []

    pinned_total = sum(offer.pinned_share or 0 for offer in offers)
    free_count = sum(offer.pinned_share is None for offer in offers)
    remaining = 100 - pinned_total
    if remaining < 0:
        raise CampaignError(422, "Сумма закреплённых долей превышает 100%.")
    if not free_count and remaining:
        raise CampaignError(422, "Если все доли закреплены, их сумма должна равняться 100%.")

    base, extra = divmod(remaining, free_count) if free_count else (0, 0)
    result = []
    for offer in offers:
        share = offer.pinned_share
        if share is None:
            share = base + int(extra > 0)
            extra -= int(extra > 0)
        result.append(StreamOffer(offer_id=offer.offer_id, share=share))
    return result


def named_resources(items: Sequence[CatalogItem]) -> list[NamedResource]:
    return [
        NamedResource(id=item.id, name=item.name)
        for item in sorted(items, key=lambda item: (item.name.casefold(), item.id))
    ]


def stream_accepts_offers(stream: Stream) -> bool:
    return stream.schema_type in {"landings", "offers"}


def short_campaign(campaign: Campaign) -> CampaignCreated:
    return CampaignCreated(id=campaign.id, name=campaign.name, alias=campaign.alias)


def offer_values(offers: list[StreamOffer]) -> list[tuple[int, int, str]]:
    return [(offer.offer_id, offer.share, offer.state) for offer in offers]


def stream_detail(stream: Stream, names: dict[int, str], preferences: list[StreamOfferPreference]) -> StreamDetail:
    pinned = {pref.offer_id: pref.pinned_share for pref in preferences if pref.pinned_share is not None}
    existing_ids = {offer.offer_id for offer in stream.offers}
    removed_ids = sorted(pref.offer_id for pref in preferences if pref.removed and pref.offer_id not in existing_ids)
    offers = [
        OfferDetail(
            offer_id=offer.offer_id,
            name=names.get(offer.offer_id, f"Оффер #{offer.offer_id}"),
            share=offer.share,
            state=offer.state,
            pinned=offer.state == "active" and pinned.get(offer.offer_id) == offer.share,
        )
        for offer in stream.offers
    ]
    offers.extend(
        OfferDetail(offer_id=offer_id, name=names.get(offer_id, f"Оффер #{offer_id}"), share=0, state="removed")
        for offer_id in removed_ids
    )
    payload = json.dumps(
        [stream.schema_type, offer_values(stream.offers), sorted(pinned.items()), removed_ids],
        separators=(",", ":"),
    )
    return StreamDetail(
        id=stream.id,
        name=stream.name,
        schema_type=stream.schema_type,
        position=stream.position,
        editable=stream_accepts_offers(stream),
        revision=hashlib.sha256(payload.encode()).hexdigest(),
        offers=offers,
    )


class CampaignService:
    def __init__(
        self, keitaro: KeitaroClient, sessions: async_sessionmaker[AsyncSession], admin_url: str | None = None
    ) -> None:
        self.keitaro = keitaro
        self.sessions = sessions
        self.admin_url = admin_url

    async def catalog(self) -> Catalog:
        campaigns, domains, groups, sources, offers = await asyncio.gather(
            self.keitaro.list_campaigns(),
            self.keitaro.list_domains(),
            self.keitaro.list_groups(),
            self.keitaro.list_sources(),
            self.keitaro.list_offers(),
        )
        return Catalog(
            campaigns=named_resources(campaigns),
            domains=named_resources(domains),
            groups=named_resources(groups),
            sources=named_resources(sources),
            offers=named_resources(available_offers(offers)),
        )

    async def create(self, body: CreateCampaign, key: str) -> CampaignCreated:
        request_payload = body.model_dump(mode="json")
        alias = f"kt-{uuid4().hex}"
        async with self.sessions.begin() as session:
            await session.execute(
                insert(CampaignCreation)
                .values(idempotency_key=key, request_payload=request_payload, alias=alias)
                .on_conflict_do_nothing(index_elements=[CampaignCreation.idempotency_key])
            )

        async with self.sessions.begin() as session:
            operation = (
                await session.scalars(
                    select(CampaignCreation).where(CampaignCreation.idempotency_key == key).with_for_update()
                )
            ).one()
            if operation.request_payload != request_payload:
                raise CampaignError(409, "Этот ключ повторного запроса уже использован с другими параметрами.")
            if operation.result is not None:
                return CampaignCreated.model_validate(operation.result)

            campaign = await self._finish_creation(body, operation.alias)
            result = short_campaign(campaign)
            operation.campaign_id = campaign.id
            operation.result = result.model_dump(mode="json")
            return result

    async def _finish_creation(self, body: CreateCampaign, alias: str) -> Campaign:
        campaigns = await self.keitaro.list_campaigns()
        campaign = next((item for item in campaigns if item.alias == alias), None)
        if campaign is None:
            domains, groups, sources, offers = await asyncio.gather(
                self.keitaro.list_domains(),
                self.keitaro.list_groups(),
                self.keitaro.list_sources(),
                self.keitaro.list_offers(),
            )
            catalog_id(available_offers(offers), body.offer_id, "Оффер")
            campaign = await self.keitaro.create_campaign(
                name=body.name,
                alias=alias,
                domain_id=catalog_id(domains, body.domain_id, "Домен"),
                group_id=catalog_id(groups, body.group_id, "Группа"),
                traffic_source_id=catalog_id(sources, body.traffic_source_id, "Источник"),
            )
            await self.keitaro.create_geo_stream(campaign.id, body.country_code)
            await self.keitaro.create_offer_stream(campaign.id, body.offer_id)
        elif campaign.state != "active":
            await self._restore_incomplete_streams(campaign.id, body)
        return campaign if campaign.state == "active" else await self.keitaro.activate_campaign(campaign.id)

    async def _restore_incomplete_streams(self, campaign_id: int, body: CreateCampaign) -> None:
        streams = await self.keitaro.list_streams(campaign_id)
        geo = next((stream for stream in streams if stream.position == 1), None)
        fallback = next((stream for stream in streams if stream.position == 2), None)
        geo_matches = geo is None or (
            geo.type == "regular"
            and geo.schema_type == "redirect"
            and geo.action_payload == "https://google.com"
            and len(geo.filters) == 1
            and geo.filters[0].name == "country"
            and geo.filters[0].mode == "accept"
            and geo.filters[0].payload == [body.country_code]
        )
        fallback_matches = fallback is None or (
            fallback.type == "default"
            and fallback.schema_type == "landings"
            and offer_values(fallback.offers) == [(body.offer_id, 100, "active")]
        )
        if (
            not geo_matches
            or not fallback_matches
            or len(streams) != sum(stream is not None for stream in (geo, fallback))
        ):
            raise CampaignError(409, "Потоки незавершённой кампании уже изменены в Keitaro.")
        if geo is None:
            await self.keitaro.create_geo_stream(campaign_id, body.country_code)
        if fallback is None:
            await self.keitaro.create_offer_stream(campaign_id, body.offer_id)

    async def detail(self, campaign_id: int) -> CampaignDetail:
        campaign, streams, offers = await asyncio.gather(
            self.keitaro.get_campaign(campaign_id),
            self.keitaro.list_streams(campaign_id),
            self.keitaro.list_offers(),
        )
        async with self.sessions() as session:
            return await self._build_detail(session, campaign, streams, offers)

    async def update_offers(self, campaign_id: int, stream_id: int, update: OfferUpdate) -> CampaignDetail:
        assigned = distribute_shares(update.offers)
        async with self.sessions.begin() as session:
            await session.execute(select(func.pg_advisory_xact_lock(-stream_id)))
            campaign, streams, catalog = await asyncio.gather(
                self.keitaro.get_campaign(campaign_id),
                self.keitaro.list_streams(campaign_id),
                self.keitaro.list_offers(),
            )
            stream = next((item for item in streams if item.id == stream_id), None)
            if stream is None:
                raise CampaignError(404, "В выбранной кампании нет такого потока.")
            if not stream_accepts_offers(stream):
                raise CampaignError(422, "В этой схеме потока нельзя редактировать офферы.")

            preferences = await self._preferences(session, [stream_id])
            current = stream_detail(stream, {}, preferences.get(stream_id, []))
            if current.revision != update.revision:
                raise CampaignError(409, "Поток изменился в Keitaro. Обновите данные перед публикацией.")

            active_ids = {offer.offer_id for offer in stream.offers if offer.state == "active"}
            inactive = [offer for offer in stream.offers if offer.state != "active"]
            desired_ids = {offer.offer_id for offer in assigned}
            addable_ids = {offer.id for offer in available_offers(catalog)} - {offer.offer_id for offer in inactive}
            if desired_ids - active_ids - addable_ids:
                raise CampaignError(422, "Один из добавляемых офферов недоступен в Keitaro.")

            updated_offers = [*assigned, *inactive]
            if offer_values(stream.offers) != offer_values(updated_offers):
                stream = await self.keitaro.update_stream_offers(stream_id, updated_offers)

            removed_ids = {offer.offer_id for offer in current.offers if offer.state == "removed"}
            removed_ids = (removed_ids | active_ids) - desired_ids
            await session.execute(delete(StreamOfferPreference).where(StreamOfferPreference.stream_id == stream_id))
            session.add_all(
                StreamOfferPreference(stream_id=stream_id, offer_id=offer_id, removed=True) for offer_id in removed_ids
            )
            session.add_all(
                StreamOfferPreference(stream_id=stream_id, offer_id=offer.offer_id, pinned_share=offer.pinned_share)
                for offer in update.offers
                if offer.pinned_share is not None
            )
            return await self._build_detail(
                session, campaign, [stream if item.id == stream_id else item for item in streams], catalog
            )

    async def _build_detail(
        self, session: AsyncSession, campaign: Campaign, streams: list[Stream], catalog: list[CatalogItem]
    ) -> CampaignDetail:
        preferences = await self._preferences(session, [stream.id for stream in streams])
        names = {offer.id: offer.name for offer in catalog}
        return CampaignDetail(
            **short_campaign(campaign).model_dump(),
            streams=[stream_detail(stream, names, preferences.get(stream.id, [])) for stream in streams],
            admin_url=f"{self.admin_url}/#!/campaign/{campaign.id}/main" if self.admin_url else None,
        )

    @staticmethod
    async def _preferences(session: AsyncSession, stream_ids: list[int]) -> dict[int, list[StreamOfferPreference]]:
        if not stream_ids:
            return {}
        rows = await session.scalars(
            select(StreamOfferPreference).where(StreamOfferPreference.stream_id.in_(stream_ids))
        )
        result: dict[int, list[StreamOfferPreference]] = {}
        for row in rows:
            result.setdefault(row.stream_id, []).append(row)
        return result
