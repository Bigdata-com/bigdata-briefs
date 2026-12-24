import pytest

from bigdata_briefs.attribution.sources import (
    consolidate_report_sources,
    ordered_cited_source_ids,
    process_topic_collection,
)
from bigdata_briefs.models import (
    RetrievedSources,
    SourceChunkReference,
    TopicCollection,
    TopicMetadata,
)


def make_reference(
    ref_id: int, document_id: str, chunk_id: int, source_rank: int | None
) -> SourceChunkReference:
    return SourceChunkReference(
        ref_id=ref_id,
        document_id=document_id,
        headline="Headline",
        ts="2026-12-20T00:00:00Z",
        document_scope="news",
        language="en",
        source_key="source",
        source_name="Source",
        source_rank=source_rank,
        chunk_id=chunk_id,
        text=f"Chunk {chunk_id} of {document_id}",
        highlights=[],
    )


@pytest.fixture
def report_sources() -> RetrievedSources:
    return RetrievedSources(
        root={
            "DOCA-1": make_reference(1, "DOCA", 1, source_rank=3),
            "DOCB-2": make_reference(2, "DOCB", 2, source_rank=1),
            "DOCA-4": make_reference(3, "DOCA", 4, source_rank=3),
            "DOCC-1": make_reference(4, "DOCC", 1, source_rank=None),
        }
    )


def test_process_topic_collection_keeps_every_cited_document(
    report_sources: RetrievedSources,
) -> None:
    collection = TopicCollection(
        collection=[
            TopicMetadata(
                topic="Revenue rose 12% to $4.1B.",
                relevance_score=4,
                source_citation=["DOCA-1", "DOCC-1", "DOCB-2", "DOCA-4"],
            )
        ]
    )

    response = process_topic_collection(collection, report_sources)

    assert response.topics == [
        "Revenue rose 12% to $4.1B."
        "`:ref[LIST:[CQS:DOCB-2][CQS:DOCA-1][CQS:DOCA-4][CQS:DOCC-1]]`"
    ]
    assert response.relevance_score == [4]


def test_ordered_cited_source_ids_drops_unknown_and_duplicate_ids(
    report_sources: RetrievedSources,
) -> None:
    source_ids = ordered_cited_source_ids(
        ["DOCA-1", "", "MISSING-9", "DOCA-1"], report_sources
    )

    assert source_ids == ["DOCA-1"]


def test_process_topic_collection_without_valid_citations_has_no_refs(
    report_sources: RetrievedSources,
) -> None:
    collection = TopicCollection(
        collection=[
            TopicMetadata(topic="No source.", relevance_score=3, source_citation=[""])
        ]
    )

    response = process_topic_collection(collection, report_sources)

    assert response.topics == ["No source."]


def test_consolidate_keeps_referenced_source_when_later_entity_did_not_cite_it() -> (
    None
):
    cited = make_reference(1, "DOCA", 1, source_rank=1)
    cited.mark_as_used()
    uncited = make_reference(7, "DOCA", 1, source_rank=1)
    consolidated = RetrievedSources(root={})

    consolidate_report_sources(consolidated, RetrievedSources(root={"DOCA-1": cited}))
    consolidate_report_sources(consolidated, RetrievedSources(root={"DOCA-1": uncited}))

    assert list(consolidated.model_dump()) == ["DOCA-1"]


def test_consolidate_marks_existing_source_when_later_entity_cites_it() -> None:
    uncited = make_reference(1, "DOCA", 1, source_rank=1)
    cited = make_reference(7, "DOCA", 1, source_rank=1)
    cited.mark_as_used()
    consolidated = RetrievedSources(root={})

    consolidate_report_sources(consolidated, RetrievedSources(root={"DOCA-1": uncited}))
    consolidate_report_sources(consolidated, RetrievedSources(root={"DOCA-1": cited}))

    assert list(consolidated.model_dump()) == ["DOCA-1"]
