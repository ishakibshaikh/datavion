"""Project lifecycle, import orchestration, and scoped impact use cases."""

import logging
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from .change_reports import report_data
from .change_scenarios import preview_change
from .modernization import health_catalog
from .schema_diff import compare_snapshots
from .analysis import impact
from .canonical_scanner import Dialect
from .config import Configuration
from .errors import ApplicationError, ImportRejected, ObjectNotFound, ProjectNotFound, UploadTooLarge
from .graph_view import graph_neighborhood, graph_search
from .knowledge import candidate_exists, knowledge_catalog
from .lineage import lineage_view
from .import_jobs import checkpoint
from .ingestion import SUPPORTED_SUFFIXES, read_file
from .mysql import read_mysql_catalog
from .models import AnalysisResult, ChangeScenario, Connection, ImpactResult, KnowledgeReview, ModernizationReview, Project, ProjectSummary
from .parser import Parser
from .repository import ProjectRepository

logger = logging.getLogger(__name__)


class ProjectService:
    def __init__(self, repository: ProjectRepository):
        self.repository = repository

    def get(self, key: str) -> Project:
        project = self.repository.get(key)
        if project is None:
            raise ProjectNotFound("Project not found")
        return project

    def list_projects(self) -> list[ProjectSummary]:
        return self.repository.list()

    def save(self, name: str, analysis: AnalysisResult) -> Project:
        if not analysis["objects"]:
            raise ImportRejected("No supported schema objects found. Export schema-only SQL.")
        return self.repository.create(name, analysis)

    def delete(self, key: str) -> dict[str, bool]:
        self.repository.delete(key)
        return {"deleted": True}

    def graph(self, key: str, object_id: str, limit: int = 40) -> dict:
        return graph_neighborhood(self.get(key), object_id, limit)

    def graph_search(self, key: str, query: str, limit: int = 20) -> dict:
        return graph_search(self.get(key), query, limit)

    def knowledge(self, key: str, limit: int = 100) -> dict:
        project = self.get(key)
        return knowledge_catalog(project, limit, self.repository.list_reviews(key))

    def review_knowledge(self, key: str, request: KnowledgeReview) -> dict:
        project = self.get(key)
        if not candidate_exists(project, request.kind, request.candidate_id):
            raise ObjectNotFound("Knowledge candidate not found")
        if request.state == "unreviewed" and request.meaning is not None:
            raise ImportRejected("Resetting review state cannot retain a meaning.")
        self.repository.set_review(
            key, request.kind, request.candidate_id, request.state,
            request.meaning.strip() if request.meaning is not None else None,
        )
        return {"kind": request.kind, "candidate_id": request.candidate_id,
                "state": request.state, "meaning": request.meaning.strip()
                if request.meaning is not None else None}

    def lineage(self, key: str, object_id: str, limit: int = 50) -> dict:
        return lineage_view(self.get(key), object_id, limit)

    def compare(self, current: str, baseline: str, limit: int = 100) -> dict:
        return compare_snapshots(self.get(baseline), self.get(current), limit)

    def simulate(self, key: str, request: ChangeScenario, limit: int = 50) -> dict:
        return preview_change(self.get(key), request.operation, request.object_id,
                              column=request.column, new_type=request.new_type, limit=limit)

    def health(self, key: str, limit: int = 100) -> dict:
        project = self.get(key)
        return health_catalog(project, limit, self.repository.list_reviews(key))

    def review_modernization(self, key: str, request: ModernizationReview) -> dict:
        project = self.get(key)
        candidates = health_catalog(project, limit=200_000)["findings"]
        if not any(row["id"] == request.candidate_id for row in candidates):
            raise ObjectNotFound("Modernization candidate not found")
        if request.state == "unreviewed" and request.meaning is not None:
            raise ImportRejected("Resetting review state cannot retain a meaning.")
        value = request.meaning.strip() if request.meaning is not None else None
        self.repository.set_review(key, "modernization", request.candidate_id,
                                   request.state, value)
        return {"candidate_id": request.candidate_id, "state": request.state,
                "meaning": value}

    def modernization_report(self, key: str, *, baseline: str | None = None,
                             scenario: ChangeScenario | None = None,
                             limit: int = 100) -> dict:
        project = self.get(key)
        comparison = (compare_snapshots(self.get(baseline), project, limit)
                      if baseline is not None else None)
        simulation = (preview_change(project, scenario.operation, scenario.object_id,
                                     column=scenario.column, new_type=scenario.new_type,
                                     limit=limit) if scenario else None)
        return report_data(project, health_catalog(project, limit, self.repository.list_reviews(key)), comparison, simulation)

    def impacted(self, key: str, object_id: str) -> list[ImpactResult]:
        analysis = self.get(key)
        if object_id not in {obj["id"] for obj in analysis["objects"]}:
            raise ObjectNotFound("Object not found")
        return impact(analysis, object_id)


CatalogReader = Callable[[Connection, Configuration], tuple[list[str] | AnalysisResult, float]]


class IngestionService:
    def __init__(self, projects: ProjectService, config: Configuration, parser: Parser,
                 read_catalog: CatalogReader):
        self.projects = projects
        self.config = config
        self.parser = parser
        self.read_catalog = read_catalog

    def read(self, path: Path, name: str, dialect: Dialect | None = None) -> AnalysisResult:
        return read_file(path, name, config=self.config, parser=self.parser, dialect=dialect)

    def upload(self, source: BinaryIO, name: str, dialect: Dialect | None = None) -> Project:
        if (not name or len(name) > 255 or name in {".", ".."} or
                any(ord(character) < 32 or ord(character) == 127 or character in "/\\:" for character in name)):
            raise ImportRejected("Unsafe database filename.")
        if not name.lower().endswith(SUPPORTED_SUFFIXES):
            raise ImportRejected("Unsupported format. Export schema-only SQL from the original database engine.")
        checkpoint(stage="preparing")
        try:
            with tempfile.TemporaryDirectory(prefix="datavion-") as workspace:
                path = Path(workspace) / "upload"
                size = 0
                with path.open("wb") as output:
                    while chunk := source.read(1 << 20):
                        size += len(chunk)
                        if size > self.config.limits.upload_bytes:
                            raise UploadTooLarge("File exceeds the upload byte limit.")
                        checkpoint(received=size)
                        output.write(chunk)
                checkpoint(stage="extracting")
                analysis = self.read(path, name, dialect) if dialect else self.read(path, name)
            checkpoint(stage="persisting", objects=len(analysis["objects"]),
                       diagnostics=len(analysis.get("diagnostics", [])))
            return self.projects.save(name, analysis)
        except ApplicationError:
            raise
        except Exception:
            logger.warning("Database import failed unexpectedly.")
            raise ImportRejected("Database file could not be processed.") from None

    def sample(self) -> Project:
        return self.projects.save("Airline sample (synthetic)", self.read(self.config.airline_sample, "airline.sql"))

    def connect(self, request: Connection) -> Project:
        try:
            checkpoint(stage="preparing")
            checkpoint(stage="extracting")
            reader = read_mysql_catalog if request.engine == "mysql" else self.read_catalog
            catalog, deadline = reader(request, self.config)
            analysis = self.parser(catalog, deadline=deadline, limits=self.config.limits) if isinstance(catalog, list) else catalog
            checkpoint(stage="persisting", objects=len(analysis["objects"]),
                       diagnostics=len(analysis.get("diagnostics", [])))
            name = request.database if request.engine == "mysql" else request.database + "." + request.schema_name
            return self.projects.save(name, analysis)
        except ApplicationError:
            checkpoint()
            raise
        except Exception:
            checkpoint()
            logger.warning("Database connection or catalog extraction failed.")
            raise ImportRejected(
                "Connection or metadata extraction failed. Check credentials, schema and permissions."
            ) from None
