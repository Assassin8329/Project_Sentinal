"""ChromaDB-backed RAG knowledge base for runbooks and past incident learning.

Implements:
- Week 7: Store past incidents and runbooks in ChromaDB; retrieve top matches into prompts.
- Stretch hooks: Record incident outcomes (symptoms, diagnosis, action, outcome),
  rank actions by historical success on similar incidents, and store failed
  fixes / shadow tests as negative examples (learning never grants permission).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import uuid4


@dataclass(frozen=True)
class RetrievedKnowledge:
    """Single retrieved runbook or historical incident match."""

    doc_id: str
    kind: str  # "runbook" | "incident_outcome"
    title: str
    content: str
    score: float
    service: str = "*"
    action_id: Optional[str] = None
    outcome: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)


DEFAULT_RUNBOOKS: list[dict[str, str]] = [
    {
        "doc_id": "rb_db_connection_pool",
        "title": "Database Connection Pool Exhaustion",
        "service": "*",
        "action_id": "drain_connections",
        "content": (
            "Symptoms: DB connection timeout logs, rising p95 latency, memory pressure, "
            "pool wait queue growth. Inspection: inspect active DB connection pool counts, "
            "idle-in-transaction sessions, and slow queries before draining or restarting. "
            "Safe allowlisted action: drain_connections or restart_service after approval."
        ),
    },
    {
        "doc_id": "rb_service_unavailable_503",
        "title": "Service Unavailable (HTTP 503 / Failing Health Probe)",
        "service": "*",
        "action_id": "restart_service",
        "content": (
            "Symptoms: HTTP 503 responses, failing /health readiness probes, worker hang. "
            "Inspection: inspect recent container stdout/stderr and dependency health first. "
            "Safe allowlisted action: restart_service on target service."
        ),
    },
    {
        "doc_id": "rb_cpu_memory_saturation",
        "title": "Sustained CPU or Memory Saturation",
        "service": "*",
        "action_id": "scale_container",
        "content": (
            "Symptoms: CPU > 85%, memory > 85%, elevated latency under traffic surge. "
            "Inspection: inspect per-replica resource utilization and request rate first. "
            "Safe allowlisted action: scale_container to add capacity."
        ),
    },
    {
        "doc_id": "rb_deploy_regression",
        "title": "Post-Deployment Error Spike",
        "service": "*",
        "action_id": "rollback_deploy",
        "content": (
            "Symptoms: Sudden 5xx surge or crash loop immediately following a deployment. "
            "Inspection: inspect release version diff and startup error logs before rollback. "
            "Safe allowlisted action: rollback_deploy (high risk, requires human approval)."
        ),
    },
]


class DeterministicHashEmbeddingFunction:
    """Offline-safe deterministic token/trigram embedding function for ChromaDB."""

    def __init__(self, dim: int = 128) -> None:
        self.dim = dim

    def name(self) -> str:
        return "sentinel_deterministic_hash_v1"

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = re.findall(r"[a-z0-9_]+", text.lower())
        features = list(tokens)
        for token in tokens:
            if len(token) >= 3:
                for idx in range(len(token) - 2):
                    features.append(token[idx : idx + 3])
        if not features:
            vec[0] = 1.0
            return vec

        for feat in features:
            digest = hashlib.sha256(feat.encode("utf-8")).digest()
            bucket = int.from_bytes(digest[:4], "little") % self.dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[bucket] += sign

        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def __call__(self, input: list[str]) -> list[list[float]]:  # noqa: A002
        return [self._embed_one(item) for item in input]

    def embed_query(self, input: list[str]) -> list[list[float]]:  # noqa: A002
        return self.__call__(input)


class KnowledgeBase:
    """ChromaDB-backed RAG store with local JSON/memory fallback."""

    def __init__(
        self,
        persist_directory: Optional[str] = None,
        collection_name: str = "sentinel_knowledge",
        ephemeral: bool = False,
        seed_defaults: bool = True,
    ) -> None:
        self.collection_name = collection_name
        self.ephemeral = ephemeral
        self.persist_directory = (
            persist_directory
            if persist_directory is not None
            else os.getenv("SENTINEL_CHROMA_PATH", "./data/chromadb")
        )
        self._embedder = DeterministicHashEmbeddingFunction()
        self._memory_docs: dict[str, dict[str, Any]] = {}
        self._collection = None
        self._backend = "memory"
        self.last_init_error: Optional[str] = None
        self._local_store_path: Optional[str] = None

        try:
            import chromadb

            if ephemeral:
                client = chromadb.EphemeralClient()
            else:
                os.makedirs(self.persist_directory, exist_ok=True)
                client = chromadb.PersistentClient(path=self.persist_directory)

            self._collection = client.get_or_create_collection(
                name=self.collection_name,
                embedding_function=self._embedder,
                metadata={"hnsw:space": "cosine"},
            )
            self._backend = "chromadb"
        except Exception as exc:
            self.last_init_error = str(exc)
            self._collection = None
            if not ephemeral and self.persist_directory:
                os.makedirs(self.persist_directory, exist_ok=True)
                self._local_store_path = os.path.join(
                    self.persist_directory, f"{self.collection_name}.json"
                )
                self._load_local_store()
                self._backend = "local_json"
            else:
                self._backend = "memory"

        if seed_defaults:
            self.seed_default_runbooks()

    def _load_local_store(self) -> None:
        if self._local_store_path and os.path.exists(self._local_store_path):
            with open(self._local_store_path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                self._memory_docs = loaded

    def _save_local_store(self) -> None:
        if self._local_store_path:
            with open(self._local_store_path, "w", encoding="utf-8") as fh:
                json.dump(self._memory_docs, fh, indent=2)

    @property
    def backend(self) -> str:
        """Return active storage backend ('chromadb', 'local_json', or 'memory')."""
        return self._backend

    def seed_default_runbooks(self) -> None:
        """Populate baseline SRE runbooks idempotently."""
        for rb in DEFAULT_RUNBOOKS:
            self.upsert_document(
                doc_id=rb["doc_id"],
                text=f"{rb['title']}\n{rb['content']}",
                metadata={
                    "kind": "runbook",
                    "title": rb["title"],
                    "service": rb["service"],
                    "action_id": rb["action_id"],
                    "outcome": "guidance",
                },
            )

    def upsert_document(
        self,
        doc_id: str,
        text: str,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        """Insert or update a document in the knowledge base."""
        clean_meta: dict[str, Any] = {}
        for key, value in (metadata or {}).items():
            if isinstance(value, (str, int, float, bool)):
                clean_meta[key] = value
            elif value is not None:
                clean_meta[key] = str(value)

        if self._collection is not None:
            self._collection.upsert(
                ids=[doc_id],
                documents=[text],
                metadatas=[clean_meta],
            )
        else:
            self._memory_docs[doc_id] = {
                "text": text,
                "embedding": self._embedder([text])[0],
                "metadata": clean_meta,
            }
            self._save_local_store()

    def record_incident_outcome(
        self,
        incident_id: str,
        service: str,
        symptoms: str,
        diagnosis_summary: str,
        action_id: str,
        outcome: str,
        notes: str = "",
        is_negative_example: bool = False,
    ) -> str:
        """Record an incident resolution or failed fix for future RAG retrieval."""
        doc_id = f"inc_{incident_id}_{uuid4().hex[:6]}"
        tag = "NEGATIVE_EXAMPLE" if is_negative_example or outcome == "failure" else "VERIFIED_FIX"
        text = (
            f"[{tag}] Service: {service} | Symptoms: {symptoms} | "
            f"Diagnosis: {diagnosis_summary} | Action: {action_id} | "
            f"Outcome: {outcome} | Notes: {notes}"
        )
        self.upsert_document(
            doc_id=doc_id,
            text=text,
            metadata={
                "kind": "incident_outcome",
                "title": f"{tag}: {service} ({action_id})",
                "incident_id": incident_id,
                "service": service,
                "action_id": action_id,
                "outcome": outcome,
                "is_negative_example": bool(is_negative_example or outcome == "failure"),
                "recorded_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        return doc_id

    def retrieve_context(
        self,
        query: str,
        service: Optional[str] = None,
        top_k: int = 3,
    ) -> list[RetrievedKnowledge]:
        """Retrieve top-k relevant runbooks and historical incidents."""
        if top_k <= 0:
            return []

        if self._collection is not None:
            total = self._collection.count()
            if total == 0:
                return []
            n_results = min(max(top_k * 2, top_k), total)
            res = self._collection.query(
                query_texts=[query],
                n_results=n_results,
                include=["documents", "metadatas", "distances"],
            )
            ids = (res.get("ids") or [[]])[0]
            docs = (res.get("documents") or [[]])[0]
            metas = (res.get("metadatas") or [[]])[0]
            dists = (res.get("distances") or [[]])[0]

            items: list[RetrievedKnowledge] = []
            for doc_id, doc_text, meta, dist in zip(ids, docs, metas, dists):
                meta = meta or {}
                doc_service = str(meta.get("service", "*"))
                if service and doc_service not in {"*", service}:
                    continue
                similarity = max(0.0, min(1.0, 1.0 - float(dist)))
                items.append(
                    RetrievedKnowledge(
                        doc_id=doc_id,
                        kind=str(meta.get("kind", "runbook")),
                        title=str(meta.get("title", doc_id)),
                        content=str(doc_text),
                        score=round(similarity, 4),
                        service=doc_service,
                        action_id=meta.get("action_id"),
                        outcome=meta.get("outcome"),
                        metadata=dict(meta),
                    )
                )
            items.sort(key=lambda item: item.score, reverse=True)
            return items[:top_k]

        query_vec = self._embedder([query])[0]
        scored: list[RetrievedKnowledge] = []
        for doc_id, record in self._memory_docs.items():
            meta = record["metadata"]
            doc_service = str(meta.get("service", "*"))
            if service and doc_service not in {"*", service}:
                continue
            sim = sum(a * b for a, b in zip(query_vec, record["embedding"]))
            scored.append(
                RetrievedKnowledge(
                    doc_id=doc_id,
                    kind=str(meta.get("kind", "runbook")),
                    title=str(meta.get("title", doc_id)),
                    content=record["text"],
                    score=round(max(0.0, min(1.0, sim)), 4),
                    service=doc_service,
                    action_id=meta.get("action_id"),
                    outcome=meta.get("outcome"),
                    metadata=dict(meta),
                )
            )
        scored.sort(key=lambda item: item.score, reverse=True)
        return scored[:top_k]

    def rank_actions_by_history(
        self,
        query: str,
        service: Optional[str] = None,
        top_k: int = 10,
    ) -> dict[str, dict[str, Any]]:
        """Aggregate historical success/failure stats per action_id (advisory only)."""
        matches = self.retrieve_context(query=query, service=service, top_k=top_k)
        stats: dict[str, dict[str, Any]] = {}
        for item in matches:
            if item.kind != "incident_outcome" or not item.action_id:
                continue
            entry = stats.setdefault(
                item.action_id,
                {"successes": 0, "failures": 0, "score": 0.0},
            )
            if item.outcome == "success":
                entry["successes"] += 1
            elif item.outcome == "failure":
                entry["failures"] += 1
            total = entry["successes"] + entry["failures"]
            entry["score"] = round(
                (entry["successes"] - entry["failures"]) / total, 4
            ) if total else 0.0
        return stats
