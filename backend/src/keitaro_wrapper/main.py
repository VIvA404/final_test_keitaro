import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path as FilePath
from typing import Annotated
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import APIRouter, Depends, FastAPI, Header, Path, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from httpx import AsyncClient
from sqlalchemy.exc import OperationalError

from .campaigns import CampaignError, CampaignService
from .config import Settings
from .database import create_session_factory
from .keitaro import KeitaroClient, KeitaroError
from .schemas import CampaignCreated, CampaignDetail, Catalog, CreateCampaign, OfferUpdate

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Кампании"])
FRONTEND_DIST = FilePath(__file__).resolve().parents[3] / "frontend" / "dist"


def get_service(request: Request) -> CampaignService:
    service = request.app.state.campaigns
    if service is None:
        raise CampaignError(503, "Укажите KEITARO_API_KEY в .env и перезапустите API.")
    return service


ServiceDep = Annotated[CampaignService, Depends(get_service)]
PathId = Annotated[int, Path(gt=0, le=9_223_372_036_854_775_807)]
IdempotencyKey = Annotated[
    str | None,
    Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$"),
]


@router.get("/health", include_in_schema=False)
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/catalog")
async def get_catalog(service: ServiceDep) -> Catalog:
    return await service.catalog()


@router.post("/campaigns", status_code=status.HTTP_201_CREATED)
async def create_campaign(
    body: CreateCampaign, service: ServiceDep, idempotency_key: IdempotencyKey = None
) -> CampaignCreated:
    return await service.create(body, idempotency_key or uuid4().hex)


@router.get("/campaigns/{campaign_id}")
async def get_campaign(campaign_id: PathId, service: ServiceDep) -> CampaignDetail:
    return await service.detail(campaign_id)


@router.put("/campaigns/{campaign_id}/streams/{stream_id}/offers")
async def update_offers(
    campaign_id: PathId, stream_id: PathId, body: OfferUpdate, service: ServiceDep
) -> CampaignDetail:
    return await service.update_offers(campaign_id, stream_id, body)


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        engine, sessions = create_session_factory(config.database_url)
        try:
            async with AsyncClient(timeout=config.keitaro_timeout) as http:
                key = config.keitaro_api_key.get_secret_value().strip()
                upstream = urlsplit(config.keitaro_base_url)
                admin_url = (
                    f"{upstream.scheme}://{upstream.netloc}/admin"
                    if upstream.hostname == "keitaro-for-tests.etolegko.com"
                    else None
                )
                app.state.campaigns = (
                    CampaignService(KeitaroClient(http, config.keitaro_base_url, key), sessions, admin_url)
                    if key
                    else None
                )
                yield
        finally:
            await engine.dispose()

    app = FastAPI(title="Keitaro Wrapper", lifespan=lifespan, max_body_size=65_536)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Content-Type", "Idempotency-Key"],
    )

    @app.exception_handler(CampaignError)
    async def campaign_error(_: Request, error: CampaignError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=error.status_code)

    @app.exception_handler(KeitaroError)
    async def keitaro_error(_: Request, error: KeitaroError) -> JSONResponse:
        code = {404: 404, 409: 409, 429: 503}.get(error.status_code or 0, 502)
        return JSONResponse({"detail": str(error)}, status_code=code)

    @app.exception_handler(OperationalError)
    async def postgres_error(_: Request, error: OperationalError) -> JSONResponse:
        logger.error("PostgreSQL operation failed (%s)", type(error.orig).__name__)
        return JSONResponse({"detail": "PostgreSQL недоступен. Проверьте запуск базы и подключение."}, status_code=503)

    app.include_router(router)
    if (FRONTEND_DIST / "index.html").is_file():
        app.frontend("/", directory=FRONTEND_DIST)
    return app


app = create_app()
