from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, DateTime, SmallInteger, String, UniqueConstraint, false, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class CampaignCreation(Base):
    __tablename__ = "campaign_creations"
    __table_args__ = (
        UniqueConstraint("alias", name="uq_campaign_creations_alias"),
        CheckConstraint("campaign_id > 0", name="ck_campaign_creations_positive_campaign_id"),
        CheckConstraint("result IS NULL OR campaign_id IS NOT NULL", name="ck_campaign_creations_result_has_campaign"),
    )

    idempotency_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    request_payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    alias: Mapped[str] = mapped_column(String(64))
    campaign_id: Mapped[int | None] = mapped_column(BigInteger)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class StreamOfferPreference(Base):
    __tablename__ = "stream_offer_preferences"
    __table_args__ = (CheckConstraint("pinned_share BETWEEN 0 AND 100", name="ck_stream_offer_preferences_share"),)

    stream_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    offer_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    pinned_share: Mapped[int | None] = mapped_column(SmallInteger)
    removed: Mapped[bool] = mapped_column(server_default=false())


def create_session_factory(database_url: str) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Build the connection pool and session factory for the application lifespan."""
    engine = create_async_engine(database_url, pool_pre_ping=True)
    return engine, async_sessionmaker(engine, expire_on_commit=False)
