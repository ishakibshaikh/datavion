"""Compose the FastAPI application used by the existing Uvicorn entry point."""

from collections.abc import Callable

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .api import ROUTERS, Services
from .auth_middleware import AuthRequests
from .identity_api import router as identity_routes
from .security_identity import IdentityStore
from .secured_repository import SecuredProjectRepository
from .assistant import AssistantService
from .config import Configuration, ProviderSettings
from .errors import ApplicationError
from .http_policy import LocalRequests, application_error, http_error, validation_error
from .import_jobs import ImportJobs
from .operational_metrics import CountRequests, OperationalCounters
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
    # Initialize project storage in secure mode too. Previously only legacy
    # startup opened this connection, so secure /api/ready stayed at 503
    # after a successful first-account bootstrap.
    if isinstance(repository, SQLiteProjectRepository):
        with repository.connection():
            pass
    # Fail closed against downgrading a workspace after org accounts exist.
    # Otherwise the legacy local repository would expose every V6 org project.
    if not config.auth_required and isinstance(repository, SQLiteProjectRepository):
        with repository.connection() as database:
            table = database.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='auth_users'"
            ).fetchone()
            if table and database.execute("SELECT 1 FROM auth_users LIMIT 1").fetchone():
                raise RuntimeError(
                    "This workspace contains authenticated organizations; "
                    "DATAVION_AUTH_REQUIRED=1 is mandatory. "
                    "Use a separate data directory for legacy local mode."
                )
    identity = None
    if config.auth_required:
        if config.bootstrap_token and len(config.bootstrap_token) < 32:
            raise RuntimeError("DATAVION_BOOTSTRAP_TOKEN must contain at least 32 characters.")
        identity = IdentityStore(config.data_directory,config.bootstrap_token)
        if not identity.has_users() and not config.bootstrap_token:
            raise RuntimeError("Secure-mode first startup requires DATAVION_BOOTSTRAP_TOKEN.")
        repository = SecuredProjectRepository(repository, identity)
    projects = ProjectService(repository)
    app = FastAPI(title="Datavion", version="6.0.0")
    app.state.config = config
    app.state.operational_counters = OperationalCounters()
    app.state.identity = identity
    app.state.services = Services(
        projects, IngestionService(projects, config, parser, catalog_reader),
        AssistantService(projects, config, provider_settings, providers or ProviderAdapters()),
        ImportJobs(config.limits.import_job_capacity, config.limits.import_job_retention),
    )
    if identity is not None:
        app.add_middleware(AuthRequests, identity=identity)
    app.add_middleware(LocalRequests, config=config)
    # Outermost counters include locally rejected requests, without labels.
    app.add_middleware(CountRequests, counters=app.state.operational_counters)
    app.add_exception_handler(ApplicationError, application_error)
    app.add_exception_handler(StarletteHTTPException, http_error)
    app.add_exception_handler(RequestValidationError, validation_error)
    for router in ROUTERS:
        app.include_router(router)
    app.include_router(identity_routes)
    if config.frontend_directory.exists():
        app.mount("/", StaticFiles(directory=config.frontend_directory, html=True), name="ui")
    return app


app = create_app()
