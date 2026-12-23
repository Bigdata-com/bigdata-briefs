from bigdata_briefs.brief_filters import (
    fallback_follow_up_questions,
    limit_bullet_words,
    normalize_follow_up_questions,
    qa_pairs_have_answers,
    report_has_actionable_bullets,
    shorten_follow_up_question,
    strip_bullet_marker,
    word_count,
)
from bigdata_briefs.models import (
    QAPairs,
    QuestionAnswer,
    SingleEntityReport,
)
from bigdata_briefs.settings import settings


def test_limit_bullet_words_trims_and_keeps_citations() -> None:
    bullet = (
        "The company reported stronger demand across cloud and advertising while "
        "also raising full-year guidance and announcing a new buyback program "
        "that management said would start in the next quarter after the board "
        "review concluded successfully last week in New York. "
        "`:ref[LIST:[CQS:ABC-1]]`"
    )

    trimmed = limit_bullet_words(bullet)

    assert word_count(trimmed) <= 45
    assert trimmed.endswith("`:ref[LIST:[CQS:ABC-1]]`")
    assert "The company reported stronger demand" in trimmed


def test_limit_bullet_words_leaves_short_bullets_unchanged() -> None:
    bullet = "The company raised FY EPS guidance to $5.10."
    assert limit_bullet_words(bullet) == bullet


def test_limit_bullet_words_drops_trailing_sentence_instead_of_cutting_mid_sentence() -> (
    None
):
    first = (
        "**Comcast Corp.** (CMCSA) co-CEO Brian Roberts agreed Dec. 22 to sell his "
        "Versant Class B shares to an Access affiliate, transferring 33% of voting "
        "power; terms were undisclosed."
    )
    second = (
        "The deal is expected to close in Q1 2027, subject to regulatory clearance, "
        "as Roberts focuses on Comcast and NBCUniversal ahead of the separation."
    )
    bullet = f"{first} {second}`:ref[LIST:[CQS:ABC-1]]`"

    trimmed = limit_bullet_words(bullet)

    assert trimmed == f"{first}`:ref[LIST:[CQS:ABC-1]]`"


def test_limit_bullet_words_keeps_abbreviations_inside_first_sentence() -> None:
    bullet = (
        "The U.S. Senate approved the MATCH Act on Dec. 20 and the House passed it "
        "331-0 on Dec. 21, leaving ASML facing a new export-control regime. "
        "Implementation terms remain uncertain given a 150-day allied negotiation "
        "window, pending presidential action and continued opposition from EU and "
        "Dutch officials who argue the rules would disrupt existing supply contracts."
    )
    assert word_count(bullet) > 45

    trimmed = limit_bullet_words(bullet)

    assert trimmed.startswith("The U.S. Senate approved the MATCH Act on Dec. 20")
    assert trimmed.endswith("new export-control regime.")


def test_limit_bullet_words_does_not_split_inside_bold_entity_name() -> None:
    bullet = (
        "**Warner Bros. Discovery Inc.** (WBD) deployed AI agents to investigate AP "
        "invoice exceptions; since going live July 31, the system processed 563 "
        "invoices and employees approved 95% of its recommendations. About 17,600 "
        "of roughly 88,000 annual invoices had previously entered a manual queue "
        "handled by accounts-payable staff before the agents were deployed."
    )
    assert word_count(bullet) > 45

    trimmed = limit_bullet_words(bullet)

    assert trimmed.startswith("**Warner Bros. Discovery Inc.** (WBD) deployed")
    assert trimmed.endswith("95% of its recommendations.")


def test_limit_bullet_words_cuts_single_long_sentence_at_clause() -> None:
    bullet = (
        "The company agreed to acquire a cloud security vendor for $4.2B in cash "
        "and stock to expand its platform across enterprise and government "
        "customers in North America and Europe, with closing expected in the "
        "second half of next year pending antitrust review and shareholder votes "
        "at both companies."
    )

    trimmed = limit_bullet_words(bullet)

    assert word_count(trimmed) <= 45
    assert trimmed.endswith("North America and Europe.")


def test_strip_bullet_marker_removes_leading_list_characters() -> None:
    assert strip_bullet_marker("- **Lam Research** cut guidance.") == (
        "**Lam Research** cut guidance."
    )
    assert strip_bullet_marker("• The company cut guidance.") == (
        "The company cut guidance."
    )
    assert strip_bullet_marker("**Lam Research** cut guidance.") == (
        "**Lam Research** cut guidance."
    )


def test_shorten_follow_up_question_caps_at_twelve_words() -> None:
    question = (
        "Will Elliott nominate PepsiCo directors during the January window "
        "and what changes would they advocate?"
    )

    shortened = shorten_follow_up_question(question)

    assert shortened.endswith("?")
    assert len(shortened.rstrip("?").split()) <= 12


def test_normalize_follow_up_questions_drops_empty_and_duplicates() -> None:
    questions = normalize_follow_up_questions(
        ["Lululemon Q4 guidance", "", "Lululemon Q4 guidance?"]
    )
    assert questions == ["Lululemon Q4 guidance?"]


def test_fallback_follow_up_questions_uses_default_topics() -> None:
    questions = fallback_follow_up_questions("Costco Wholesale Corp.")
    assert len(questions) == settings.LLM_FOLLOW_UP_QUESTIONS
    assert all("Costco Wholesale Corp." in question for question in questions)


def test_qa_pairs_have_answers_detects_empty_search() -> None:
    empty = QAPairs(pairs=[QuestionAnswer(question="Costco sales?", answer=[])])
    assert qa_pairs_have_answers(empty) is False


def test_report_has_actionable_bullets_rejects_no_information() -> None:
    report = SingleEntityReport(
        entity_id="ABC",
        entity_info={"name": "Example"},
        report_bulletpoints=["No new information to report."],
        relevance_score=[1],
        clean_final_report="",
    )
    assert report_has_actionable_bullets(report) is False


def test_report_has_actionable_bullets_respects_min_score() -> None:
    report = SingleEntityReport(
        entity_id="ABC",
        entity_info={"name": "Example"},
        report_bulletpoints=["Example joined an index advisory board."],
        relevance_score=[2],
        clean_final_report="",
    )

    assert report_has_actionable_bullets(report) is True
    assert report_has_actionable_bullets(report, min_score=3) is False
