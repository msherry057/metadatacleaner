"""FastAPI application entrypoint for MetadataRemoverLab."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.router import api_router
from app.api.routes.health import router as health_router
from app.core.config import Settings, get_settings
from app.core.logging import RequestLoggingMiddleware, configure_logging
from app.core.security import (
    RateLimitMiddleware,
    RequestBodyTooLargeError,
    RequestSizeLimitMiddleware,
    SecurityHeadersMiddleware,
    create_processing_limiter,
    request_body_too_large_handler,
    unhandled_exception_handler,
)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    runtime_settings = settings or get_settings()
    is_production = runtime_settings.environment == "production"

    configure_logging(runtime_settings)

    application = FastAPI(
        title=runtime_settings.app_name,
        version=runtime_settings.app_version,
        docs_url=None if is_production else "/docs",
        redoc_url=None if is_production else "/redoc",
        openapi_url=None if is_production else "/openapi.json",
    )

    if settings is not None:
        application.dependency_overrides[get_settings] = lambda: settings

    application.state.processing_limiter = create_processing_limiter(runtime_settings)
    application.add_exception_handler(
        RequestBodyTooLargeError,
        request_body_too_large_handler,  # type: ignore[arg-type]
    )
    application.add_exception_handler(Exception, unhandled_exception_handler)

    # Registration order: inner -> outer so CORS, security headers, and logging wrap all responses.
    application.add_middleware(RequestSizeLimitMiddleware, settings=runtime_settings)
    application.add_middleware(RateLimitMiddleware, settings=runtime_settings)
    if (
        runtime_settings.environment != "development"
        or "trusted_hosts" in runtime_settings.model_fields_set
    ) and runtime_settings.trusted_hosts:
        application.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=runtime_settings.trusted_hosts,
        )
    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=runtime_settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Request-ID"],
        expose_headers=["Content-Disposition", "X-Request-ID"],
    )
    application.add_middleware(
        RequestLoggingMiddleware,
        api_v1_prefix=runtime_settings.api_v1_prefix,
    )

    application.include_router(health_router)
    application.include_router(api_router, prefix=runtime_settings.api_v1_prefix)

    return application


app = create_app()
