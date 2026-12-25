"""Tests for retrieval. A fake embedder and an in-memory Chroma: no model download needed."""

import chromadb
import pytest

from rag_assistant.retrieve import Retriever, ids_in, normalize_ids, rrf, tokenize


@pytest.mark.parametrize("text, expected", [
    ("fr 6", "FR-06"), ("FR24", "FR-24"), ("gap-3", "GAP-03"), ("NFR-10", "NFR-10"),
    ("Br 05 and fr-1", "BR-05 and FR-01"), ("free 24 items", "free 24 items"),
])
def test_normalize_ids(text, expected):
    assert normalize_ids(text) == expected


def test_ids_in_dedupes_and_keeps_order():
    assert ids_in("compare gap 4 with FR-24 and GAP-04") == ["GAP-04", "FR-24"]


def test_ids_in_knows_change_request_ids():
    assert ids_in("what did cr 2 change in FR-24?") == ["CR-02", "FR-24"]


def test_tokenize_keeps_ids_whole_and_drops_stopwords():
    assert tokenize("What is FR-24 for the cart?") == ["fr-24", "cart"]
    assert tokenize("fr 24") == ["fr-24"]  # same token as in the chunk text


def test_rrf_rewards_items_ranked_well_in_both_lists():
    merged = [item for item, _ in rrf([["a", "b", "c"], ["b", "c", "a"]])]
    assert merged[0] == "b"  # ranks 2 and 1 beat ranks 1 and 3
    assert rrf([["x"]]) == [("x", 1 / 61)]


class FakeEmbedder:
    """Maps text to a 3-number vector by keyword, so vector search is predictable."""

    def _vec(self, text: str) -> list[float]:
        t = text.lower()
        return [1.0 if "cart" in t or "basket" in t else 0.0,
                1.0 if "email" in t else 0.0,
                1.0 if "price" in t else 0.0001]

    def embed_query(self, text):
        return self._vec(text)


@pytest.fixture
def retriever():
    col = chromadb.EphemeralClient().get_or_create_collection(
        "test-retrieve", configuration={"hnsw": {"space": "cosine"}}, embedding_function=None
    )
    docs = {
        "d::FR-24": "ID: FR-24 limit cart quantity. Basis: Proposed (see GAP-04)",
        "d::GAP-04": "ID: GAP-04 quantity of 100,000 is accepted. Related: FR-24",
        "d::BR-03": "ID: BR-03 email must have the form name@domain.tld",
        "d::FR-13": "ID: FR-13 filter by price band",
        # Fillers: BM25Okapi gives a word zero weight if it is in half the chunks or more.
        # With only the 4 rows above, "fr-24" (in 2 of 4) would score 0. Real index: 101 chunks.
        "d::FR-07": "ID: FR-07 show four categories with offer banners",
        "d::FR-19": "ID: FR-19 show image, name, star rating and description",
        "d::NFR-04": "ID: NFR-04 latest two versions of Chrome, Edge, Firefox and Safari",
    }
    links = {"d::FR-24": {"related_ids": ["GAP-04"]}, "d::GAP-04": {"related_ids": ["FR-24"]},
             "d::FR-13": {"section": "3.3 Search"}}
    fake = FakeEmbedder()
    col.upsert(ids=list(docs), documents=list(docs.values()),
               embeddings=[fake._vec(t) for t in docs.values()],
               metadatas=[{"req_id": i.split("::")[1], **links.get(i, {})} for i in docs])
    yield Retriever(col, fake)
    chromadb.EphemeralClient().delete_collection("test-retrieve")


def test_bm25_finds_every_row_mentioning_the_id(retriever):
    # BM25 cannot tell FR-24's own row from GAP-04 ("Related: FR-24"); the shorter row
    # may even rank first. Putting the row that IS FR-24 first is id_lookup's job.
    assert set(retriever.keyword("fr 24", k=5)) == {"d::FR-24", "d::GAP-04"}


def test_id_lookup_beats_bm25_ordering(retriever):
    assert retriever.search("fr 24", k=1)[0].local_id == "FR-24"


def test_vector_finds_meaning(retriever):
    assert retriever.vector("what goes in my basket", k=1) == ["d::FR-24"]


def test_id_lookup_puts_named_rows_first(retriever):
    hits = retriever.search("compare GAP-04 and email rules", k=3)
    assert hits[0].local_id == "GAP-04"


def test_hits_record_which_search_found_them(retriever):
    hit = retriever.search("email address format", k=1, use_id_lookup=False)[0]
    assert hit.local_id == "BR-03"
    assert set(hit.ranks) == {"vector", "bm25"}


def test_link_expansion_adds_the_linked_row_after_top_k(retriever):
    hits = retriever.search("fr 24", k=1, max_links=2)
    assert [h.local_id for h in hits] == ["FR-24", "GAP-04"]
    assert hits[1].ranks == {"link": "FR-24"}


def test_links_work_backwards_too(retriever):
    # GAP-04 names FR-24, so FR-24 links to GAP-04 even if FR-24 did not name it
    assert "d::GAP-04" in retriever.linked("d::FR-24")
    assert "d::FR-24" in retriever.linked("d::GAP-04")


def test_filter_rows_are_added_after_search_never_instead(retriever):
    hits = retriever.search("email address format", k=1, where={"section": "3.3 Search"})
    assert [h.local_id for h in hits] == ["BR-03", "FR-13"]


def test_extra_queries_add_candidates(retriever):
    # "zip" finds nothing; the rewrite "price band" finds FR-13
    plain = [h.local_id for h in retriever.search("zip", k=3, use_id_lookup=False)]
    rewritten = retriever.search("zip", k=3, use_id_lookup=False, extra_queries=["price band filter"])
    assert "FR-13" in [h.local_id for h in rewritten]
    assert "bm25_rw1" in rewritten[0].ranks or "vector_rw1" in rewritten[0].ranks
