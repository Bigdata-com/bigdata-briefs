from concurrent.futures.thread import ThreadPoolExecutor
from datetime import datetime
from unittest.mock import MagicMock
from uuid import UUID

import pytest

from bigdata_briefs.api.models import BriefCreationRequest
from bigdata_briefs.models import (
    Chunk,
    ChunkHighlight,
    Entity,
    FollowUpAnalysis,
    QAPairs,
    QuestionAnswer,
    ReportDates,
    Result,
    TopicCollection,
    TopicMetadata,
)
from bigdata_briefs.service import BriefPipelineService


@pytest.fixture
def mock_service():
    llm_client = MagicMock()
    query_service = MagicMock()
    tracing_service = MagicMock()
    novelty_filter_service = MagicMock()
    service = BriefPipelineService(
        llm_client=llm_client,
        query_service=query_service,
        tracing_service=tracing_service,
        novelty_filter_service=novelty_filter_service,
    )
    return service, llm_client, query_service, tracing_service, novelty_filter_service


@pytest.fixture
def mock_entity():
    entity = Entity(id="test", name="Test Entity", entity_type="COMP", ticker="TEST")
    entity._raw = {
        "id": "test",
        "name": "Test Entity",
        "description": "A test company",
        "type": "Public",
        "country": "US",
        "sector": "Technology",
        "industry_group": "Software",
        "industry": "Application Software",
        "ticker": "TEST",
        "webpage": "https://www.test.com",
        "isin_values": ["US1234567890"],
        "cusip_values": ["123456789"],
        "sedol_values": ["B0XXXX1"],
        "listing_values": ["NASDAQ"],
        "category": "Company",
    }
    return entity


@pytest.fixture
def mock_topics() -> list[str]:
    return ["topic1", "topic2", "topic3"]


@pytest.fixture
def mock_report_dates():
    return ReportDates(
        start=datetime(2023, 1, 1), end=datetime(2023, 1, 31), novelty=True
    )


@pytest.fixture
def mock_results():
    return [
        Result(
            document_id="doc1",
            headline="Test Document 1",
            timestamp="2023-01-15T00:00:00Z",
            source_key="source1",
            source_name="Source 1",
            ts="2023-01-15T00:00:00Z",
            document_scope="Empty",
            language="en",
            chunks=(
                Chunk(
                    text="This is a test chunk from document 1.",
                    chunk=1,
                    relevance=0.9,
                    sentiment=0.9,
                    highlights=[
                        ChunkHighlight(
                            pnum=1,
                            snum=1,
                        )
                    ],
                ),
            ),
        ),
        Result(
            document_id="doc2",
            headline="Test Document 2",
            timestamp="2023-01-20T00:00:00Z",
            source_key="source2",
            source_name="Source 2",
            ts="2023-01-20T00:00:00Z",
            document_scope="Empty",
            language="en",
            chunks=(
                Chunk(
                    text="This is a test chunk from document 2.",
                    chunk=1,
                    relevance=0.8,
                    sentiment=0.8,
                    highlights=[
                        ChunkHighlight(
                            pnum=1,
                            snum=1,
                        )
                    ],
                ),
            ),
        ),
    ]


@pytest.fixture
def mock_qa_pairs(mock_results):
    return QAPairs(
        pairs=[
            QuestionAnswer(
                question="What is the impact of the test?",
                answer=mock_results,
            )
        ]
    )


def test_generate_follow_up_questions(
    mock_service, mock_topics, mock_entity, mock_report_dates, mock_results
):
    service, llm_client, _, _, _ = mock_service
    # Mock the LLM client response
    llm_client.call_with_response_format.return_value = FollowUpAnalysis(
        questions=["Q1", "Q2"]
    )

    questions = service.generate_follow_up_questions(
        mock_entity, mock_topics, mock_report_dates, mock_results
    )
    assert questions == ["Q1?", "Q2?"]
    llm_client.call_with_response_format.assert_called()


def test_generate_new_report(
    mock_service, mock_entity, mock_report_dates, mock_qa_pairs
):
    service, llm_client, _, _, _ = mock_service
    # Mock the LLM client response
    llm_client.call_with_response_format.return_value = TopicCollection(
        collection=[
            TopicMetadata(
                topic="topic1",
                relevance_score=3,
                source_citation=[1],
            )
        ]
    )
    report, sources = service.generate_new_report(
        mock_entity, mock_qa_pairs, mock_report_dates
    )
    # Assertions
    assert report.entity_id == mock_entity.id
    assert report.report_bulletpoints == ["topic1`:ref[LIST:[CQS:doc1-1]]`"]
    assert report.relevance_score == [3]
    assert len(sources.root) == 2
    llm_client.call_with_response_format.assert_called()


def test_create_no_info_report(mock_service, mock_entity):
    service, _, _, _, _ = mock_service
    message = "No info available"
    generation_step = "TEST_STEP"
    report, sources = service.create_no_info_report(
        mock_entity, message, generation_step
    )
    assert report.entity_id == mock_entity.id
    assert report.report_bulletpoints == [message]
    assert report.relevance_score == [1]
    assert report.clean_final_report == ""
    assert report.is_no_info_report
    assert sources == {}
    assert (mock_entity, generation_step) in service.no_info_reports


def test_correctly_checks_for_entity_placeholder_in_topics(mock_service):
    service, _, _, _, _ = mock_service

    invalid_topics = [
        "What is the latest news about the market?",
        "How is the economy performing financially?",
        "Are there any recent developments regarding technology?",
    ]

    request = BriefCreationRequest(
        entities="test_watchlist",
        report_start_date=datetime(2023, 1, 1),
        report_end_date=datetime(2023, 1, 31),
        novelty=True,
        topics=invalid_topics,
    )

    with pytest.raises(ValueError) as exc_info:
        service.parse_and_validate(
            request, UUID("12345678-1234-5678-1234-567812345678"), None
        )

    assert "Invalid topic" in str(exc_info.value)
    assert "'{entity}'" in str(exc_info.value)


def test_pipeline_falls_back_when_follow_up_questions_are_empty(
    mock_service, mock_topics, mock_entity, mock_results
) -> None:
    service, llm_client, query_service, _, _ = mock_service
    report_dates = ReportDates(
        start=datetime(2023, 1, 1), end=datetime(2023, 1, 31), novelty=False
    )
    query_service.check_if_entity_has_results.return_value = mock_results
    query_service.run_exploratory_search.return_value = mock_results
    query_service.run_query_with_follow_up_questions.return_value = QAPairs(
        pairs=[QuestionAnswer(question="Test Entity earnings?", answer=mock_results)]
    )
    llm_client.call_with_response_format.side_effect = [
        FollowUpAnalysis(questions=[]),
        TopicCollection(
            collection=[
                TopicMetadata(
                    topic="Test Entity raised full-year guidance after stronger cloud demand.",
                    relevance_score=3,
                    source_citation=[1],
                )
            ]
        ),
    ]

    with ThreadPoolExecutor(max_workers=2) as executor:
        report, _ = service.execute_entity_report_pipeline(
            entity=mock_entity,
            topics=mock_topics,
            source_filter=None,
            categories=None,
            report_dates=report_dates,
            source_rank_boost=None,
            freshness_boost=None,
            executor=executor,
        )

    assert report.is_no_info_report() is False
    assert report.report_bulletpoints
    query_service.run_query_with_follow_up_questions.assert_called()
    fallback_questions = (
        query_service.run_query_with_follow_up_questions.call_args.kwargs[
            "follow_up_questions"
        ]
    )
    assert fallback_questions
    assert all("Test Entity" in question for question in fallback_questions)


def test_pipeline_retries_in_relaxed_mode_when_no_bullet_meets_min_score(
    mock_service, mock_topics, mock_entity, mock_results
) -> None:
    service, llm_client, query_service, _, _ = mock_service
    report_dates = ReportDates(
        start=datetime(2023, 1, 1), end=datetime(2023, 1, 31), novelty=False
    )
    query_service.check_if_entity_has_results.return_value = mock_results
    query_service.run_exploratory_search.return_value = mock_results
    query_service.run_query_with_follow_up_questions.return_value = QAPairs(
        pairs=[QuestionAnswer(question="Test Entity guidance?", answer=mock_results)]
    )
    llm_client.call_with_response_format.side_effect = [
        FollowUpAnalysis(questions=["Test Entity guidance?"]),
        TopicCollection(
            collection=[
                TopicMetadata(
                    topic="Test Entity alumnus joined an advisory board.",
                    relevance_score=2,
                    source_citation=[1],
                )
            ]
        ),
        TopicCollection(
            collection=[
                TopicMetadata(
                    topic="- Test Entity guided FY revenue to $1.2B-$1.3B.",
                    relevance_score=4,
                    source_citation=[1, 2],
                )
            ]
        ),
    ]

    with ThreadPoolExecutor(max_workers=2) as executor:
        report, sources = service.execute_entity_report_pipeline(
            entity=mock_entity,
            topics=mock_topics,
            source_filter=None,
            categories=None,
            report_dates=report_dates,
            source_rank_boost=None,
            freshness_boost=None,
            executor=executor,
        )

    retry_prompt = llm_client.call_with_response_format.call_args_list[2].kwargs[
        "messages"
    ][0]["content"]
    first_prompt = llm_client.call_with_response_format.call_args_list[1].kwargs[
        "messages"
    ][0]["content"]
    assert "present as current" in retry_prompt
    assert "present as current" not in first_prompt
    assert report.is_no_info_report() is False
    assert report.report_bulletpoints == [
        "Test Entity guided FY revenue to $1.2B-$1.3B."
        "`:ref[LIST:[CQS:doc1-1][CQS:doc2-1]]`"
    ]
    assert sources.get("doc1-1").is_referenced()
    assert sources.get("doc2-1").is_referenced()
