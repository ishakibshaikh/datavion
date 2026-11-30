"""Compose the FastAPI application used by the existing Uvicorn entry point."""

from collections.abc import Callable

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .api import ROUTERS, Services
from .assistant import AssistantService
from .config import Configuration, ProviderSettings
from .errors import ApplicationError
from .http_policy import LocalRequests, application_error, http_error, validation_error
from .import_jobs import ImportJobs
from .parser import Parser, analyze
from .postgres import read_catalog
from .providers import ProviderAdapters
from .repository import ProjectRepository, SQLiteProjectRepository
from .services import CatalogReader, IngestionService, ProjectService


def create_app(
    config: Configuration | None = None,
    *,
    repository: ProjectRepository | None = None,
    parser: Parser = analyze,
    catalog_reader: CatalogReader = read_catalog,
    provider_settings: Callable[[], ProviderSettings] = ProviderSettings.from_environment,
    providers: ProviderAdapters | None = None,
) -> FastAPI:
    config = config if config is not None else Configuration.from_environment()
    repository = repository if repository is not None else SQLiteProjectRepository(config.data_directory)
    projects = ProjectService(repository)
    app = FastAPI(title="Datavion", version="1.1.0")
    app.state.services = Services(
        projects, IngestionService(projects, config, parser, catalog_reader),
        AssistantService(projects, config, provider_settings, providers or ProviderAdapters()),
        ImportJobs(config.limits.import_job_capacity, config.limits.import_job_retention),
    )
    app.add_middleware(LocalRequests, config=config)
    app.add_exception_handler(ApplicationError, application_error)
    app.add_exception_handler(StarletteHTTPException, http_error)
    app.add_exception_handler(RequestValidationError, validation_error)
    for router in ROUTERS:
        app.include_router(router)
    if config.frontend_directory.exists():
        app.mount("/", StaticFiles(directory=config.frontend_directory, html=True), name="ui")
    return app


app = create_app()
