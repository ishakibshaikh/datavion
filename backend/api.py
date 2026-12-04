"""The existing API contract, delegated to instance-scoped services."""

from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import PlainTextResponse

from .assistant import AssistantService
from .canonical_scanner import Dialect
from .import_jobs import ImportJobs
from .models import ChangeScenario, Connection, KnowledgeReview, ModernizationReview, Question
from .change_reports import markdown_report
from .services import IngestionService, ProjectService


@dataclass(frozen=True)
class Services:
    projects: ProjectService
    ingestion: IngestionService
    assistant: AssistantService
    import_jobs: ImportJobs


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


@status_routes.get("/api/ready")
def ready(request: Request):
    """Private-local readiness; never expose workspace internals."""
    from fastapi.responses import JSONResponse
    from .operational_health import workspace_ready

    ok = workspace_ready(request.app.state.config)
    return JSONResponse(
        {"status": "ready" if ok else "not_ready"},
        status_code=200 if ok else 503,
    )


@project_routes.get("/api/projects")
def projects(services: CurrentServices):
    return services.projects.list_projects()


@import_routes.post("/api/import-jobs", status_code=201)
def reserve_import(services: CurrentServices):
    return services.import_jobs.reserve()


@import_routes.get("/api/import-jobs/{job_id}")
def import_status(job_id: str, services: CurrentServices):
    return services.import_jobs.status(job_id)


@import_routes.delete("/api/import-jobs/{job_id}")
def cancel_import(job_id: str, services: CurrentServices):
    return services.import_jobs.cancel(job_id)


@import_routes.post("/api/import")
def upload(services: CurrentServices, file: UploadFile = File(...), dialect: Dialect | None = None,
           job_id: str | None = None):
    if job_id is None:
        return services.ingestion.upload(file.file, file.filename or "", dialect)
    with services.import_jobs.run(job_id) as job:
        project = services.ingestion.upload(file.file, file.filename or "", dialect)
        services.import_jobs.complete(job, project["id"], bool(project.get("partial_analysis")))
        return project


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
def connect(req: Connection, services: CurrentServices, job_id: str | None = None):
    if job_id is None:
        return services.ingestion.connect(req)
    with services.import_jobs.run(job_id) as job:
        project = services.ingestion.connect(req)
        services.import_jobs.complete(job, project["id"], bool(project.get("partial_analysis")))
        return project


@analysis_routes.get("/api/projects/{k}/graph")
def graph(k: str, object: str, services: CurrentServices, limit: int = Query(40, ge=1, le=100)):
    return services.projects.graph(k, object, limit)


@analysis_routes.get("/api/projects/{k}/graph-search")
def search_graph(k: str, services: CurrentServices,
                 q: str = Query(min_length=1, max_length=128, pattern=r".*\S.*"),
                 limit: int = Query(20, ge=1, le=50)):
    return services.projects.graph_search(k, q, limit)


@analysis_routes.get("/api/projects/{k}/knowledge")
def knowledge(k: str, services: CurrentServices, limit: int = Query(100, ge=1, le=200)):
    return services.projects.knowledge(k, limit)


@analysis_routes.put("/api/projects/{k}/knowledge/review")
def review_knowledge(k: str, review: KnowledgeReview, services: CurrentServices):
    return services.projects.review_knowledge(k, review)


@analysis_routes.get("/api/projects/{k}/lineage")
def lineage(k: str, object: str, services: CurrentServices,
            limit: int = Query(50, ge=1, le=100)):
    return services.projects.lineage(k, object, limit)


@analysis_routes.get("/api/projects/{k}/diff")
def compare_projects(k: str, services: CurrentServices,
                     baseline: str = Query(min_length=1, max_length=128),
                     limit: int = Query(100, ge=1, le=100)):
    return services.projects.compare(k, baseline, limit)


@analysis_routes.post("/api/projects/{k}/what-if")
def simulate_change(k: str, scenario: ChangeScenario, services: CurrentServices,
                    limit: int = Query(50, ge=1, le=100)):
    return services.projects.simulate(k, scenario, limit)


@analysis_routes.get("/api/projects/{k}/health")
def assess_schema_health(k: str, services: CurrentServices,
                         limit: int = Query(100, ge=1, le=100)):
    return services.projects.health(k, limit)


@analysis_routes.put("/api/projects/{k}/modernization/review")
def review_modernization(k: str, review: ModernizationReview, services: CurrentServices):
    return services.projects.review_modernization(k, review)


@analysis_routes.get("/api/projects/{k}/modernization/report")
def modernization_report(k: str, services: CurrentServices,
                         baseline: str | None = Query(default=None, max_length=128),
                         operation: Literal["drop_object", "drop_column",
                                            "change_column_type", "add_column"] | None = None,
                         object_id: str | None = Query(default=None, max_length=256),
                         column: str | None = Query(default=None, max_length=128),
                         new_type: str | None = Query(default=None, max_length=128),
                         format: Literal["json", "markdown"] = "json",
                         limit: int = Query(100, ge=1, le=100)):
    from .errors import ImportRejected
    if operation is None and any(value is not None for value in
                                 (object_id, column, new_type)):
        raise ImportRejected("A scenario operation is required for scenario report parameters.")
    if operation is not None and not object_id:
        raise ImportRejected("A project-local object ID is required for a scenario report.")
    scenario = (ChangeScenario(operation=operation, object_id=object_id,
                               column=column, new_type=new_type)
                if operation is not None else None)
    result = services.projects.modernization_report(
        k, baseline=baseline, scenario=scenario, limit=limit)
    if format == "markdown":
        return PlainTextResponse(
            markdown_report(result), media_type="text/markdown",
            headers={"Content-Disposition": 'attachment; filename="datavion-modernization.md"'},
        )
    return result


@analysis_routes.get("/api/projects/{k}/impact")
def impacts(k: str, object: str, services: CurrentServices):
    return services.projects.impacted(k, object)


@assistant_routes.post("/api/projects/{k}/ask")
def ask(k: str, q: Question, services: CurrentServices):
    # Paid outbound provider usage is restricted to organization editors.
    from .security_identity import PRINCIPAL, require
    if q.use_ai and PRINCIPAL.get() is not None:
        require("editor")
    return services.assistant.ask(k, q)


ROUTERS = (status_routes, project_routes, import_routes, connection_routes, analysis_routes, assistant_routes)
