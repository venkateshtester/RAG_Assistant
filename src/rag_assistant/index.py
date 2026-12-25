"""Step 2: embed the chunks and store them in Chroma (the vector index).

Flow: parse_docx -> drop chunks a person marked "drop" -> check token length
      -> embed with bge-small -> upsert into Chroma with the chunk metadata.
"""

from __future__ import annotations

import sys
from pathlib import Path

import chromadb
from chromadb.api.models.Collection import Collection

from rag_assistant.ingest import Chunk, parse_docx
from rag_assistant.junk_filter import injection_signals, keep_chunks, load_flags, screen_chunks

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
# bge v1.5 model card: add this to short search queries (not to the chunks).
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
MAX_TOKENS = 512  # bge-small silently cuts longer text, so we refuse it instead
CHROMA_PATH = Path("data/chroma")
COLLECTION = "requirements"


class Embedder:
    """Turns text into vectors with Sentence Transformers. Vectors are normalised (length 1)."""

    def __init__(self, model_name: str = EMBED_MODEL):
        from sentence_transformers import SentenceTransformer  # slow import, so only when used
        from transformers.utils import logging as hf_logging

        hf_logging.disable_progress_bar()  # hides the "Loading weights" bar
        try:
            # Use the copy already on disk: no call to the Hugging Face Hub, so no
            # "unauthenticated requests" warning, and it works offline.
            self.model = SentenceTransformer(model_name, local_files_only=True)
        except OSError:
            # Not downloaded yet (first run on this machine): fetch it once.
            self.model = SentenceTransformer(model_name)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.model.encode(texts, normalize_embeddings=True).tolist()

    def embed_query(self, text: str) -> list[float]:
        return self.model.encode(QUERY_PREFIX + text, normalize_embeddings=True).tolist()

    def count_tokens(self, text: str) -> int:
        return len(self.model.tokenizer(text)["input_ids"])


def chunk_metadata(chunk: Chunk) -> dict:
    """Chroma metadata: str/int/float/bool values, or non-empty lists of one type."""
    meta = {
        "source": chunk.doc.source,
        "title": chunk.doc.title,
        "date": chunk.doc.date,
        "author": chunk.doc.author,
        "kind": chunk.kind,
        "section": chunk.section,
        "section_path": chunk.section_path,
        "req_id": chunk.req_id,
        "id_type": chunk.id_type,
        "basis": chunk.basis,
        "basis_status": chunk.basis_status,
        "priority": chunk.priority,
        "severity": chunk.severity,
    }
    if chunk.related_ids:  # empty lists are not allowed
        meta["related_ids"] = chunk.related_ids
    if chunk.change:  # change request rows only
        meta["change"] = chunk.change
        meta["change_date"] = chunk.change_date
        if chunk.affects:
            meta["affects"] = chunk.affects
    return meta


def open_collection(client) -> Collection:
    # embedding_function=None: we always pass our own vectors, so Chroma never embeds.
    return client.get_or_create_collection(
        COLLECTION, configuration={"hnsw": {"space": "cosine"}}, embedding_function=None
    )


def build_index(doc_path: Path, embedder: Embedder, client, flags=None) -> Collection:
    """Index one document. Re-running replaces its chunks; chunks no longer present are removed."""
    flags = flags if flags is not None else load_flags()
    chunks, quarantined = screen_chunks(keep_chunks(parse_docx(doc_path), flags), flags)
    for c in quarantined:  # never silent: a person must look at these
        print(f"QUARANTINED {c.chunk_id}: looks like an instruction to the AI "
              f"{injection_signals(c.text)}. Set decision \"approve\" in junk_flags.json to index it.",
              file=sys.stderr)
    too_long = [(c.chunk_id, n) for c in chunks if (n := embedder.count_tokens(c.text)) > MAX_TOKENS]
    if too_long:
        raise ValueError(f"Chunks over {MAX_TOKENS} tokens would be cut by the embedder: {too_long}")

    collection = open_collection(client)
    source = doc_path.name
    old_ids = set(collection.get(where={"source": source})["ids"])
    stale = old_ids - {c.chunk_id for c in chunks}
    if stale:  # e.g. a chunk a person marked "drop", or a row deleted from the file
        collection.delete(ids=sorted(stale))
    collection.upsert(
        ids=[c.chunk_id for c in chunks],
        embeddings=embedder.embed_documents([c.text for c in chunks]),
        documents=[c.text for c in chunks],
        metadatas=[chunk_metadata(c) for c in chunks],
    )
    return collection


if __name__ == "__main__":
    # uv run python -m rag_assistant.index [path/to/file.docx]
    doc = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/Shop_demo_app_software_requirements.docx")
    embedder = Embedder()
    col = build_index(doc, embedder, chromadb.PersistentClient(path=str(CHROMA_PATH)))
    longest = max(embedder.count_tokens(t) for t in col.get()["documents"])
    print(f"Indexed {col.count()} chunks from {doc.name} into {CHROMA_PATH}/{COLLECTION}. "
          f"Longest chunk: {longest} tokens (limit {MAX_TOKENS}).")
