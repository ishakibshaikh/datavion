"""Coordinate project-scoped evidence and explicitly requested external AI."""

import hashlib
import json
import logging
from collections.abc import Callable

from .config import Configuration, ProviderSettings
from .errors import AssistantNotConfigured, ProviderFailed
from .models import AssistantResponse, Evidence, Question
from .hybrid import hybrid_rank
from .grounding import EXTRACTIVE_PROMPT, validate_claims
from .providers import ProviderAdapters
from .retrieval import local_evidence
from .security import external_sql, redact_secrets
from .services import ProjectService

logger = logging.getLogger(__name__)


class AssistantService:
    def __init__(self, projects: ProjectService, config: Configuration,
                 settings: Callable[[], ProviderSettings], providers: ProviderAdapters):
        self.projects = projects
        self.config = config
        self.settings = settings
        self.providers = providers

    def enabled(self) -> bool:
        settings = self.settings()
        return bool(settings.anthropic_key or settings.openai_key)

    def ask(self, key: str, request: Question) -> AssistantResponse:
        limits = self.config.limits
        ranked = hybrid_rank(self.projects.get(key), request.question, limits)
        selected = [item["object"] for item in ranked["hits"]]
        trace = [{
            "id": hit["id"],
            "score": hit["score"],
            "lexical_score": hit["lexical_score"],
            "vector_score": hit["vector_score"],
            "support": hit["support"],
        } for hit in ranked["hits"]]
        if not selected:
            return {
                "mode": "Insufficient evidence",
                "answer": "No matching schema evidence was found for this question. "
                          "Try an object or column name, or import a schema that contains "
                          "the relevant definitions. No external AI request was made.",
                "evidence": [],
                "citations": [], "claims": [], "retrieval": trace,
            }
        if not request.use_ai:
            return {
                "mode": "Local evidence search",
                "answer": "Relevant schema objects: " + ", ".join(obj["id"] for obj in selected)
                          + ". Review the source definitions below. Local mode does not infer business answers; "
                            "enable AI for natural-language interpretation.",
                "evidence": local_evidence(selected, limits),
                "citations": [], "claims": [], "retrieval": trace,
            }

        settings = self.settings()
        if settings.anthropic_key:
            provider, token, model = self.providers.anthropic, settings.anthropic_key, settings.anthropic_model
        elif settings.openai_key:
            provider, token, model = self.providers.openai, settings.openai_key, settings.openai_model
        else:
            raise AssistantNotConfigured("Configure an AI API key and model in the environment first.")

        secrets = settings.configured_keys
        evidence: list[Evidence] = []
        used_external_ids: set[str] = set()
        for index, obj in enumerate(selected):
            external_id = redact_secrets(obj["id"], secrets)[:256]
            if external_id in used_external_ids:
                # Redaction/truncation can collapse two different object IDs
                # into one. Never let a model citation bind the wrong source.
                digest = hashlib.blake2s(obj["id"].encode(), digest_size=8).hexdigest()
                external_id = f"ref_{index + 1}_{digest}"
                while external_id in used_external_ids:
                    external_id = "ref_" + external_id
            used_external_ids.add(external_id)
            evidence.append({
                "id": external_id,
                "sql": external_sql(obj["sql"], limits.evidence_chars, secrets),
            })
        content = json.dumps({"question": redact_secrets(request.question, secrets), "evidence": evidence})
        try:
            if model is None:
                raise ValueError("Missing model")
            answer = provider(token, model, EXTRACTIVE_PROMPT, content, limits.ai_seconds)
            if not isinstance(answer, str) or not answer.strip() or len(answer) > limits.ai_answer_chars:
                raise ValueError("Invalid provider answer")
            answer = redact_secrets(answer, secrets)
        except Exception:
            logger.warning("External AI request failed.")
            raise ProviderFailed("AI request failed. Verify provider key, model and connectivity.") from None
        grounded = validate_claims(answer, evidence, max_chars=limits.ai_answer_chars,
                                   question=request.question)
        if grounded is None:
            return {
                "mode": "Insufficient evidence",
                "answer": "The provider response did not pass exact source-quote and citation "
                          "validation. No AI claims are shown; inspect the local schema evidence.",
                "evidence": evidence, "claims": [], "citations": [], "retrieval": trace,
            }
        return {
            "mode": "LLM (validated source extracts; interpretation unverified)",
            "answer": grounded["answer"], "evidence": evidence,
            "claims": grounded["claims"], "citations": grounded["citations"],
            "retrieval": trace,
        }
