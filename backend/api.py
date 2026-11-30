"""The existing API contract, delegated to instance-scoped services."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, File, Request, UploadFile

from .assistant import AssistantService
from .canonical_scanner import Dialect
from .models import Connection, Question
from .services import IngestionService, ProjectService


@dataclass(frozen=True)
class Services:
    projects: ProjectService
    ingestion: IngestionService
    assistant: AssistantService


def get_services(request: Request) -> Services:
    return request.app.state.services


CurrentServices = Annotated[Services, Depends(get_services)]

status_routes = APIRouter()
project_routes = APIRouter()
import_routes = APIRouter()
connection_routes = APIRouter()
analysis_routes = APIRouter()
assistant_routes = APIRouter()


@status_routes.get("/api/health")
def health(services: CurrentServices):
    return {"status": "ok", "ai": services.assistant.enabled()}


@project_routes.get("/api/projects")
def projects(services: CurrentServices):
    return services.projects.list_projects()


@import_routes.post("/api/import")
def upload(services: CurrentServices, file: UploadFile = File(...), dialect: Dialect | None = None):
    return services.ingestion.upload(file.file, file.filename or "", dialect)


@import_routes.post("/api/sample")
def sample(services: CurrentServices):
    return services.ingestion.sample()


@project_routes.get("/api/projects/{k}")
def project(k: str, services: CurrentServices):
    return services.projects.get(k)


@project_routes.delete("/api/projects/{k}")
def delete(k: str, services: CurrentServices):
    return services.projects.delete(k)


@connection_routes.post("/api/connect")
def connect(req: Connection, services: CurrentServices):
    return services.ingestion.connect(req)


@analysis_routes.get("/api/projects/{k}/impact")
def impacts(k: str, object: str, services: CurrentServices):
    return services.projects.impacted(k, object)


@assistant_routes.post("/api/projects/{k}/ask")
def ask(k: str, q: Question, services: CurrentServices):
    return services.assistant.ask(k, q)


ROUTERS = (status_routes, project_routes, import_routes, connection_routes, analysis_routes, assistant_routes)
