"""Step 2: find the chunks that answer a question.

Pipeline (each stage can be switched off, so the eval can measure what it adds):
1. vector search (Chroma + bge-small): finds chunks by meaning
2. BM25 keyword search (rank_bm25): finds exact words and IDs like FR-24
3. RRF: merges the two rankings
4. reranker (cross-encoder): reads question + chunk together and re-scores the top candidates
5. ID lookup: a question naming an ID gets that row first
6. link expansion: rows linked by ID (FR-33 -> GAP-03), then screenshots of a row, are added after the top k
7. list filter: for list questions, every row matching a metadata filter is added last
   (see query_plan.py)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from rank_bm25 import BM25Okapi

from rag_assistant.ids import ids_in, normalize_ids

# A token is an ID ("fr-24", "uc-ab-002") or a run of letters/digits. IDs stay in one piece.
TOKEN = re.compile(r"uc(?:-[a-z]{1,6}){0,2}-\d+|[a-z]+-\d+|[a-z0-9]+")
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for", "from",
    "how", "i", "if", "in", "is", "it", "its", "me", "my", "of", "on", "or", "should",
    "that", "the", "this", "to", "what", "when", "which", "who", "why", "with",
}
RRF_K = 60  # standard constant from the RRF paper; dampens the weight of top ranks
RERANK_MODEL = "BAAI/bge-reranker-base"  # chosen over ms-marco-MiniLM-L6-v2 by the Step 2b eval


def tokenize(text: str) -> list[str]:
    """Words for BM25: lower case, IDs kept whole ('fr-24'), stopwords removed."""
    return [t for t in TOKEN.findall(normalize_ids(text).lower()) if t not in STOPWORDS]


def rrf(rankings: list[list[str]], k: int = RRF_K) -> list[tuple[str, float]]:
    """Merge ranked lists: each item scores sum(1 / (k + rank)) over the lists it appears in."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda pair: pair[1], reverse=True)


class Reranker:
    """Cross-encoder: scores (question, chunk) pairs. Slower than vector search but more exact,
    because it reads both texts together instead of comparing two separate vectors."""

    def __init__(self, model_name: str = RERANK_MODEL):
        from sentence_transformers import CrossEncoder
        from transformers.utils import logging as hf_logging

        hf_logging.disable_progress_bar()
        self.model_name = model_name
        try:
            self.model = CrossEncoder(model_name, local_files_only=True)  # no Hub call
        except OSError:
            self.model = CrossEncoder(model_name)  # first run: download once

    def score(self, question: str, texts: list[str]) -> list[float]:
        return [float(s) for s in self.model.predict([(question, t) for t in texts])]


@dataclass
class Hit:
    chunk_id: str
    text: str
    metadata: dict
    score: float
    ranks: dict[str, int | str] = field(default_factory=dict)  # e.g. {"vector": 1, "bm25": 4}
    alias: str = ""  # set when two documents have a chunk with the same local id ("t05-r03")

    @property
    def local_id(self) -> str:
        """'Shop_demo...::FR-24' -> 'FR-24'."""
        return self.alias or self.chunk_id.split("::")[-1]


def tell_apart(hits: list[Hit]) -> list[Hit]:
    """Two documents both have a table 5 with a row 3: without this, an answer would cite the wrong one."""
    seen: dict[str, int] = {}
    for h in hits:
        n = seen[h.local_id] = seen.get(h.local_id, 0) + 1
        if n > 1:
            h.alias = f"{h.local_id}-doc{n}"
    return hits


class Retriever:
    """Searches one Chroma collection. BM25 is built in memory from the same chunks."""

    def __init__(self, collection, embedder, reranker: Reranker | None = None):
        self.collection = collection
        self.embedder = embedder
        self.reranker = reranker
        data = collection.get(include=["documents", "metadatas"])
        self.ids: list[str] = data["ids"]
        self.texts = dict(zip(data["ids"], data["documents"]))
        self.metas = dict(zip(data["ids"], data["metadatas"]))
        self.bm25 = BM25Okapi([tokenize(self.texts[i]) for i in self.ids])
        self.by_req = {m["req_id"]: i for i, m in self.metas.items() if m.get("req_id")}
        self.named_by: dict[str, list[str]] = {}  # requirement ID -> the rows that name it
        for i, m in self.metas.items():
            for named in m.get("related_ids", []) if m.get("req_id") else []:
                self.named_by.setdefault(named, []).append(i)
        # A use case or view has many chunks: all of them in document order, and the first one stands for it.
        self.members: dict[str, list[str]] = {}
        self.use_cases: dict[tuple[str, str], list[str]] = {}  # (document, use case) -> its chunks
        for i in sorted((i for i, m in self.metas.items() if m.get("use_case")), key=lambda i: self.metas[i]["position"]):
            m = self.metas[i]
            self.use_cases.setdefault((m["source"], m["use_case"]), []).append(i)
            if m.get("req_id"):
                self.members.setdefault(m["req_id"], []).append(i)
        self.by_req |= {rid: ids[0] for rid, ids in self.members.items()}

    def vector(self, question: str, k: int) -> list[str]:
        result = self.collection.query(
            query_embeddings=[self.embedder.embed_query(question)], n_results=k
        )
        return result["ids"][0]

    def keyword(self, question: str, k: int) -> list[str]:
        scores = self.bm25.get_scores(tokenize(question))
        best = sorted(range(len(self.ids)), key=lambda i: scores[i], reverse=True)[:k]
        return [self.ids[i] for i in best if scores[i] > 0]  # score 0 = no shared word

    def id_lookup(self, question: str) -> list[str]:
        return [self.by_req[w] for w in ids_in(question) if w in self.by_req]

    def linked(self, chunk_id: str) -> list[str]:
        """Rows linked to this one by ID, both ways: FR-33 names GAP-03, GAP-04 names FR-24.

        Only rows that have their own ID take part. The traceability table (section 7)
        names whole ranges like "FR-01 to FR-06" and would flood the results.
        """
        own = self.metas[chunk_id].get("req_id")
        if not own:
            return []
        forward = [self.by_req[r] for r in self.metas[chunk_id].get("related_ids", []) if r in self.by_req]
        return list(dict.fromkeys(forward + self.named_by.get(own, [])))

    def screenshots_of(self, chunk_id: str) -> list[str]:
        """The screenshots that belong to this row by its ID."""
        own = self.metas[chunk_id].get("req_id")
        return [i for i, m in self.metas.items() if own and own in m.get("shows", [])]

    def filtered(self, where: dict, limit: int = 15) -> list[Hit]:
        """All chunks matching a metadata filter, in document order (for list questions)."""
        result = self.collection.get(where=where, include=[])
        order = {cid: n for n, cid in enumerate(self.ids)}
        chosen = sorted(result["ids"], key=order.__getitem__)[:limit]
        return [Hit(cid, self.texts[cid], self.metas[cid], 1.0, {"filter": "list"}) for cid in chosen]

    def search(
        self, question: str, k: int = 5, mode: str = "hybrid", use_id_lookup: bool = True,
        use_reranker: bool = True, max_links: int = 0, candidates: int = 20,
        where: dict | None = None, extra_queries: list[str] = (),
    ) -> list[Hit]:
        """Top-k chunks, then up to max_links linked rows, then rows matching `where`.

        extra_queries: rewrites of the question (rewrite.py). Each is searched too and its
        rankings join the RRF merge. The reranker judges against `question` only (scoring
        against the rewrite too was tried in Step 3 and lowered plain-language recall).

        mode: "vector", "bm25" or "hybrid" (both, merged with RRF).
        use_reranker only has an effect if the Retriever was given a Reranker.
        """
        rankings: dict[str, list[str]] = {}
        for n, query in enumerate([question, *extra_queries]):
            suffix = "" if n == 0 else f"_rw{n}"
            if mode in ("vector", "hybrid"):
                rankings["vector" + suffix] = self.vector(query, candidates)
            if mode in ("bm25", "hybrid"):
                rankings["bm25" + suffix] = self.keyword(query, candidates)
        fused = rrf(list(rankings.values()))[:candidates]

        rerank_scores: dict[str, float] = {}
        if use_reranker and self.reranker is not None and fused:
            ids = [cid for cid, _ in fused]
            rerank_scores = dict(zip(ids, self.reranker.score(question, [self.texts[i] for i in ids])))
            fused = sorted(rerank_scores.items(), key=lambda pair: pair[1], reverse=True)

        if use_id_lookup:  # rows named by ID go first, in the order the question names them
            exact = self.id_lookup(question)
            top = max((s for _, s in fused), default=0.0)
            fused = [(i, top + len(exact) - n) for n, i in enumerate(exact)] + [
                (i, s) for i, s in fused if i not in exact
            ]

        hits = [self._hit(cid, score, rankings, rerank_scores) for cid, score in fused[:k]]

        if max_links:
            present = {h.chunk_id for h in hits}
            for parent in list(hits):
                for cid in [*self.linked(parent.chunk_id), *self.screenshots_of(parent.chunk_id)]:
                    if len(hits) - k >= max_links:
                        break
                    if cid not in present:
                        present.add(cid)
                        hits.append(Hit(cid, self.texts[cid], self.metas[cid], 0.0,
                                        {"link": parent.local_id}))
        if where:
            present = {h.chunk_id for h in hits}
            hits += [h for h in self.filtered(where) if h.chunk_id not in present]
        return tell_apart(hits)

    def _hit(self, cid, score, rankings, rerank_scores) -> Hit:
        ranks: dict[str, int | str] = {n: r.index(cid) + 1 for n, r in rankings.items() if cid in r}
        if cid in rerank_scores:
            ranks["rerank_score"] = round(rerank_scores[cid], 4)
        return Hit(cid, self.texts[cid], self.metas[cid], round(score, 4), ranks)
