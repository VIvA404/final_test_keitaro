from typing import Annotated

import pycountry
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

EntityId = Annotated[int, Field(strict=True, gt=0, le=9_223_372_036_854_775_807)]


class CreateCampaign(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    country_code: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=2, max_length=2)]
    offer_id: EntityId
    domain_id: EntityId | None = None
    group_id: EntityId | None = None
    traffic_source_id: EntityId | None = None

    @field_validator("country_code")
    @classmethod
    def validate_country(cls, value: str) -> str:
        if pycountry.countries.get(alpha_2=value) is None:
            raise ValueError("Укажите двухбуквенный код страны ISO 3166-1.")
        return value


class NamedResource(BaseModel):
    id: int
    name: str


class Catalog(BaseModel):
    campaigns: list[NamedResource]
    domains: list[NamedResource]
    groups: list[NamedResource]
    sources: list[NamedResource]
    offers: list[NamedResource]


class CampaignCreated(NamedResource):
    alias: str


class OfferAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    offer_id: EntityId
    pinned_share: Annotated[int, Field(strict=True, ge=0, le=100)] | None = None


class OfferUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    offers: list[OfferAssignment]
    revision: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]

    @field_validator("offers")
    @classmethod
    def unique_offers(cls, offers: list[OfferAssignment]) -> list[OfferAssignment]:
        if len({offer.offer_id for offer in offers}) != len(offers):
            raise ValueError("Один и тот же оффер можно добавить только один раз.")
        return offers


class OfferDetail(BaseModel):
    offer_id: int
    name: str
    share: int
    state: str
    pinned: bool = False


class StreamDetail(NamedResource):
    schema_type: str = Field(serialization_alias="schema")
    position: int
    editable: bool
    revision: str
    offers: list[OfferDetail]


class CampaignDetail(CampaignCreated):
    streams: list[StreamDetail]
    admin_url: str | None = None
