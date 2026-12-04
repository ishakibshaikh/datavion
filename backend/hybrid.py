"""Deterministic, bounded project-only hybrid evidence retrieval.

Character feature vectors are sparse local subword embeddings, NOT neural
semantic embeddings. They run offline and never call an embedding service.
"""
import hashlib
import math
import re
from collections import Counter

from .config import Limits

STOP = frozenset({"the", "what", "which", "where", "when", "about", "with", "from",
                  "that", "this", "have", "does", "show", "tell", "give",
                  "database", "table", "tables", "column", "columns",
                  "schema", "please", "could", "would", "there", "their"})
TOKEN = re.compile(r"[a-z][a-z0-9_]*", re.ASCII)


def terms(value: str) -> list[str]:
    return [token for token in TOKEN.findall(value.lower())
            if len(token) > 2 and token not in STOP][:200]


def feature_vector(value: str, max_features: int = 1024) -> dict[int, float]:
    """Signed feature hashing, 3–5 character grams, normalized sparse vector.

    The vector captures spelling similarity, not contextual semantics.
    """
    words = terms(value)[:100]
    counts = Counter()
    for token in words:
        padded = "^" + token + "$"
        for width in (3, 4, 5):
            for index in range(max(0, len(padded) - width + 1)):
                gram = padded[index:index+width]
                digest = hashlib.blake2s(gram.encode(), digest_size=4).digest()
                bucket = int.from_bytes(digest[:3], "big") % max_features
                sign = 1 if digest[3] & 1 else -1
                counts[bucket] += sign
    normalizer = math.sqrt(sum(number*number for number in counts.values()))
    return {key: count/normalizer for key, count in counts.items() if count
            } if normalizer else {}


def similarity(left: dict[int, float], right: dict[int, float]) -> float:
    return max(0., min(1., sum(number*right.get(key, 0.)
                              for key, number in left.items())))


def object_text(obj: dict) -> str:
    """Names/column metadata only; do not embed secrets or raw SQL bodies."""
    columns = []
    for col in obj.get("columns", [])[:256]:
        name = col.get("name")
        if isinstance(name, str):
            columns.append(name)
    identity = obj.get("identity")
    names = [obj.get("name", ""), obj.get("kind", "")]
    if isinstance(identity, dict):
        names.extend(str(identity.get(key) or "") for key in ("namespace", "name"))
    return " ".join([*names, *columns])[:8192]


def hybrid_rank(project: dict, question: str, limits: Limits,
                *, mode: str = "hybrid") -> dict:
    """Score all project objects but disclose at most allowed top-k hits."""
    query = set(terms(question))
    query_vector = feature_vector(question)
    if not query:
        return {"hits": [], "scanned": 0, "strategy": mode, "total_positive": 0,
                "embedding_kind": "local_signed_subword_features"}
    ranking = []
    for obj in project["objects"][:limits.objects]:
        label = object_text(obj)
        name_terms = set(terms(label))
        sql_terms = set(terms(str(obj.get("sql", ""))[:limits.evidence_chars]))
        common_names = len(query & name_terms)
        common_sql = len(query & sql_terms)
        lexical = min(1., (4*common_names + common_sql) / max(4, 4*len(query)))
        # A minimum of one exact term is mandatory for supporting evidence.
        # Subword features rerank existing positive lexical candidates only;
        # near-matches must never independently create fabricated citations.
        if lexical <= 0:
            continue
        semantic = similarity(query_vector, feature_vector(label))
        score = lexical if mode == "lexical" else 0.7*lexical+0.3*semantic
        ranking.append({
            "id": obj["id"], "object": obj, "lexical_score": round(lexical, 6),
            "vector_score": round(semantic, 6),
            "score": round(score, 6),
            "support": "exact_token_overlap",
        })
    ranking.sort(key=lambda hit: (-hit["score"], -hit["lexical_score"], hit["id"]))
    selected = ranking[:limits.evidence_count]
    return {
        "hits": selected,
        "scanned": min(len(project["objects"]), limits.objects),
        "strategy": mode,
        "total_positive": len(ranking),
        "omitted": max(0, len(ranking) - len(selected)),
        "embedding_kind": "local_signed_subword_features",
    }
