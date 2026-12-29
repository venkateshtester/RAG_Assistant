"""Step 2: embed the chunks and store them in Chroma (the vector index).

Flow: parse_docx, and the text of its screenshots (screenshots.py) -> drop chunks a person marked "drop" -> check token length
      -> embed with bge-small -> upsert into Chroma with the chunk metadata.

    uv run python -m rag_assistant.index docs/file.docx              # one document
    uv run python -m rag_assistant.index docs/Phase1 --text-only     # every .docx of a folder, pictures later
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import replace
from pathlib import Path

import chromadb
import docx
from chromadb.api.models.Collection import Collection

from rag_assistant import screenshots
from rag_assistant.ids import base_of
from rag_assistant.ingest import Chunk, not_read, parse_docx, read_doc_info
from rag_assistant.junk_filter import injection_signals, keep_chunks, load_flags, screen_chunks
from rag_assistant.llm import RunStopped

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
# bge v1.5 model card: add this to short search queries (not to the chunks).
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
MAX_TOKENS = 512  # bge-small silently cuts longer text, so we refuse it instead
CHROMA_PATH = Path("data/chroma")
COLLECTION = "requirements"
BATCH = 1000  # Chroma refuses more than about 5,000 chunks in one call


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
    if chunk.use_case:  # all its chunks together are the requirement (requirements.put_together)
        meta |= {"use_case": chunk.use_case, "name": chunk.name, "position": chunk.position}
        meta |= {k: v for k in ("criterion", "context") if (v := getattr(chunk, k))}
    if chunk.screenshot:
        meta |= {"screenshot": chunk.screenshot, "checked": chunk.checked}
        if chunk.shows:
            meta["shows"] = chunk.shows
        if chunk.shows_sections:
            meta["shows_sections"] = chunk.shows_sections
    return meta


def open_collection(client) -> Collection:
    # embedding_function=None: we always pass our own vectors, so Chroma never embeds.
    return client.get_or_create_collection(
        COLLECTION, configuration={"hnsw": {"space": "cosine"}}, embedding_function=None
    )


def report_links(shots: list[screenshots.Shot], chunks: list[Chunk]) -> None:
    """A screenshot that reaches no requirement helps the chat only: a person should know (R-V01)."""
    ids, sections = {c.req_id for c in chunks if c.req_id}, {c.section for c in chunks if c.req_id}
    for s in shots:
        if unknown := [i for i in s.ids if i not in ids]:
            print(f"{s.id}: {', '.join(unknown)} is not in this document. Right if another document has it.")
        if s.use and not s.ids and not sections & set(s.sections):
            print(f"{s.id}: belongs to no requirement, so only the chat uses it. "
                  f"Name the requirement after \"belongs to:\" in {screenshots.FOLDER / 'screenshots.md'}.")


def split_long(chunk: Chunk, count_tokens, limit: int) -> list[Chunk]:
    """R-U08: a long row of a free table, or a long paragraph, in pieces that each fit and each name the document and
    section. The first piece keeps the full rule for Agent 1. A row with its own ID is never cut: Agent 1 reads it from one chunk."""
    if chunk.req_id and not chunk.use_case or count_tokens(chunk.text) <= limit:
        return [chunk]
    head, body = "\n".join(chunk.text.split("\n")[:2]) + "\n", "\n".join(chunk.text.split("\n")[2:])
    words, pieces = re.findall(r"\S+\s*", body), []
    while words:
        low, high = 1, len(words)  # the most words that still fit
        while low < high:
            middle = (low + high + 1) // 2
            low, high = (middle, high) if count_tokens(head + "".join(words[:middle])) <= limit else (low, middle - 1)
        if count_tokens(head + "".join(words[:low])) > limit:
            return [chunk]  # one endless word, or endless headings: reported as too long
        pieces.append(head + "".join(words[:low]).rstrip())
        words = words[low:]
    return [replace(chunk, chunk_id=f"{chunk.chunk_id}-{n}" if n > 1 else chunk.chunk_id, text=text,
                    **({"criterion": "", "context": ""} if n > 1 else {})) for n, text in enumerate(pieces, 1)]


def check_ids(chunks: list[Chunk], collection: Collection, source: str) -> None:
    """R-U07: an ID of another document would hide that document's requirement, without a word."""
    others = [m for m in collection.get(include=["metadatas"])["metadatas"] if m["source"] != source]
    taken = {m["req_id"]: m["source"] for m in others if m.get("req_id")}
    if both := sorted({c.req_id for c in chunks if c.req_id in taken}):
        names = ", ".join(sorted({taken[i] for i in both}))
        raise ValueError(f"{source} uses IDs that are already loaded from {names}: {', '.join(both[:8])}"
                         f"{' and more' if len(both) > 8 else ''}. Nothing of {source} was loaded. If it is a newer version, "
                         "delete data/chroma and load only the current documents. If both are needed, give one of them other IDs.")


def number_questions(chunks: list[Chunk], collection: Collection, source: str) -> None:
    """oq01 is the first open question of all documents, not of each one: a second oq01 would hide the first.
    A question that was loaded before keeps its number, because notes and reviews name it."""
    data = collection.get(where={"kind": "open_question"}, include=["metadatas", "documents"])
    rows = [(cid.split("::")[-1], m["source"], text) for cid, m, text in zip(data["ids"], data["metadatas"], data["documents"])]
    others = {number for number, s, _ in rows if s != source}
    mine = {text: number for number, s, text in rows if s == source and number not in others}
    free = (f for n in range(1, 10_000) if (f := f"oq{n:02d}") not in others | set(mine.values()))
    for c in chunks:
        if c.kind == "open_question":
            c.chunk_id = f"{c.chunk_id.split('::')[0]}::{mine.get(c.text) or next(free)}"


def build_index(doc_path: Path, embedder: Embedder, client, flags=None,
                shots: list[screenshots.Shot] | None = None) -> Collection:
    """Index one document. Re-running replaces its chunks; chunks no longer present are removed.
    shots: its screenshots, when they were read already; otherwise new ones are read here."""
    shots = screenshots.update(doc_path) if shots is None else shots
    flags = flags if flags is not None else load_flags()
    chunks, quarantined = screen_chunks(keep_chunks(parse_docx(doc_path), flags), flags)
    for c in quarantined:  # never silent: a person must look at these
        print(f"QUARANTINED {c.chunk_id}: looks like an instruction to the AI "
              f"{injection_signals(c.text)}. Set decision \"approve\" in junk_flags.json to index it.",
              file=sys.stderr)
    collection = open_collection(client)
    check_ids(chunks, collection, doc_path.name)
    number_questions(chunks, collection, doc_path.name)
    chunks = [piece for c in chunks for piece in split_long(c, embedder.count_tokens, MAX_TOKENS)]
    if shots:  # held back in their own file when they give orders (R-V05), so not screened again here
        doc = read_doc_info(docx.Document(str(doc_path)), doc_path)
        chunks += screenshots.shot_chunks(shots, doc, embedder.count_tokens, MAX_TOKENS)
        report_links(shots, chunks)
    too_long = [(c.chunk_id, n) for c in chunks if (n := embedder.count_tokens(c.text)) > MAX_TOKENS]
    if too_long:
        raise ValueError(f"Chunks over {MAX_TOKENS} tokens would be cut by the embedder: {too_long}")

    source = doc_path.name
    old_ids = set(collection.get(where={"source": source})["ids"])
    stale = old_ids - {c.chunk_id for c in chunks}
    if stale:  # e.g. a chunk a person marked "drop", or a row deleted from the file
        collection.delete(ids=sorted(stale))
    for n in range(0, len(chunks), BATCH):
        some = chunks[n:n + BATCH]
        collection.upsert(
            ids=[c.chunk_id for c in some],
            embeddings=embedder.embed_documents([c.text for c in some]),
            documents=[c.text for c in some],
            metadatas=[chunk_metadata(c) for c in some],
        )
    return collection


def documents(paths: list[Path]) -> list[Path]:
    """The files, with every .docx of a folder and its subfolders. "~$..." is Word's own file for an open document."""
    found = [f for p in paths for f in (sorted(p.rglob("*.docx")) if p.is_dir() else [p]) if not f.name.startswith("~$")]
    if missing := [str(f) for f in found if not f.is_file()]:
        raise ValueError(f"no such file: {', '.join(missing)}")
    if not found:
        raise ValueError("no .docx file in that folder")
    names = [f.name for f in found]
    if twice := sorted({n for n in names if names.count(n) > 1}):
        raise ValueError(f"two files have the same name, so one would replace the other: {', '.join(twice)}")
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description="Load requirement documents into the search index.")
    parser.add_argument("documents", type=Path, nargs="*", default=[Path("docs/Shop_demo_app_software_requirements.docx")],
                        help="Word files, or folders with Word files")
    parser.add_argument("--text-only", action="store_true",
                        help="do not read new pictures now (needs no model); run again without it to read them")
    args = parser.parse_args()
    try:
        files = documents(args.documents)
        # before the embedder is loaded: both models at once need much memory
        shots = {f: screenshots.update(f, read_new=not args.text_only) for f in files}
    except (ValueError, RunStopped) as e:
        raise SystemExit(f"Error: {e}")
    embedder, client, failed = Embedder(), chromadb.PersistentClient(path=str(CHROMA_PATH)), []
    for f in files:
        try:
            col = build_index(f, embedder, client, shots=shots[f])
        except ValueError as e:  # the other documents are still loaded
            failed.append(f.name)
            print(f"NOT LOADED: {e}", file=sys.stderr)
            continue
        metas = col.get(where={"source": f.name}, include=["metadatas"])["metadatas"]
        reqs = {m["req_id"] for m in metas if m.get("req_id")}
        cases = {base_of(m["req_id"]) for m in metas if m.get("use_case") and m.get("req_id")}
        print(f"Indexed {f.name}: {len(metas)} chunks, {len(reqs)} requirements"
              + (f" in {len(cases)} use cases or jobs" if cases else "") + ".")
        if not reqs:
            print("  No requirements found, so Agent 1 cannot use it. See: uv run python -m rag_assistant.ingest <file>")
        for line in not_read(f):
            print(f"  NOT READ: {line}")
    print(f"{open_collection(client).count()} chunks in {CHROMA_PATH}/{COLLECTION}.")
    if failed:
        raise SystemExit(f"Error: {len(failed)} of {len(files)} documents were not loaded: {', '.join(failed)}")


if __name__ == "__main__":
    main()
