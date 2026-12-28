import logging
from pathlib import Path
from typing import Any

from sklearn.feature_extraction.text import HashingVectorizer

import advanced
import storage


logger = logging.getLogger(__name__)
try:
    import chromadb
except (ImportError, OSError) as error:
    chromadb = None
    logger.warning(
        "ChromaDB is unavailable (%s); document retrieval will use local TF-IDF.",
        type(error).__name__,
    )

_clients: dict[Path, Any] = {}
_vectorizer = HashingVectorizer(
    n_features=384,
    alternate_sign=False,
    norm="l2",
    token_pattern=r"(?u)\b\w+\b",
)


def available() -> bool:
    return chromadb is not None


def _client():
    if chromadb is None:
        raise RuntimeError("ChromaDB is unavailable in this Python environment.")
    directory = (storage.DATA_ROOT / "chroma").resolve()
    directory.mkdir(parents=True, exist_ok=True)
    if directory not in _clients:
        _clients[directory] = chromadb.PersistentClient(
            path=str(directory),
            settings=chromadb.config.Settings(anonymized_telemetry=False),
        )
    return _clients[directory]


def _collection_name(dataset_id: str) -> str:
    return f"dataset_{dataset_id.replace('-', '')}"


def upsert_chunks(dataset_id: str, chunks: list[dict]) -> None:
    if not chunks or chromadb is None:
        return
    collection = _client().get_or_create_collection(
        name=_collection_name(dataset_id),
        metadata={"hnsw:space": "cosine"},
    )
    collection.upsert(
        ids=[
            f"{chunk['document_id']}_{chunk['chunk']}"
            for chunk in chunks
        ],
        documents=[chunk["text"] for chunk in chunks],
        embeddings=[
            _vectorizer.transform([chunk["text"]]).toarray()[0].tolist()
            for chunk in chunks
        ],
        metadatas=[
            {
                "citation": chunk["citation"],
                "source": chunk["source"],
                "page": chunk["page"] or 0,
                "document_id": chunk["document_id"],
                "chunk": chunk["chunk"],
            }
            for chunk in chunks
        ],
    )


def retrieve(
    dataset_id: str | None,
    chunks: list[dict],
    question: str,
    limit: int = 5,
) -> list[dict]:
    if not chunks or not dataset_id:
        return []
    if chromadb is None:
        return advanced.retrieve(chunks, question, limit)
    collection = _client().get_or_create_collection(
        name=_collection_name(dataset_id),
        metadata={"hnsw:space": "cosine"},
    )
    if collection.count() == 0:
        upsert_chunks(dataset_id, chunks)
    count = collection.count()
    if count == 0:
        return []
    result = collection.query(
        query_embeddings=[_vectorizer.transform([question]).toarray()[0].tolist()],
        n_results=min(limit, count),
        include=["documents", "metadatas", "distances"],
    )
    matches = []
    documents = result["documents"][0]
    metadatas = result["metadatas"][0]
    distances = result["distances"][0]
    for text, metadata, distance in zip(documents, metadatas, distances):
        score = max(0.0, 1.0 - float(distance))
        if score > 0:
            matches.append({**metadata, "text": text, "score": score})
    return matches
