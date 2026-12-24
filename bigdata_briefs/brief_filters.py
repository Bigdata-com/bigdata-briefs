"""Helpers that keep entity coverage and bullet length within brief rules."""

from __future__ import annotations

import re

from bigdata_briefs.models import (
    QAPairs,
    QuestionAnswer,
    Result,
    SingleEntityReport,
)
from bigdata_briefs.settings import DEFAULT_TOPICS, settings

MAX_BULLET_WORDS = 45
MIN_CLAUSE_SHARE = 0.5
MAX_FOLLOW_UP_QUESTION_WORDS = 12
NO_INFORMATION_TOPIC = "No new information to report."
WORD_RE = re.compile(r"\S+")
REFERENCE_REGEX = re.compile(r"`:ref\[LIST:\[.*?\]\]`")
BULLET_MARKER_RE = re.compile(r"^\s*(?:[-•*–]\s+)+")
SENTENCE_END_RE = re.compile(r"(?<=[.!?])[\"”’)]?\s+")
INITIALISM_RE = re.compile(r"^(?:[A-Za-z]\.)+[A-Za-z]?\.?$")
ABBREVIATIONS = frozenset(
    {
        "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct",
        "nov", "dec", "inc", "corp", "co", "ltd", "plc", "vs", "no", "st",
        "mr", "ms", "dr", "approx", "est", "jr", "sr", "bros",
    }
)  # fmt: skip
DANGLING_WORDS = frozenset(
    {"and", "or", "but", "while", "with", "the", "a", "an", "to", "of", "as", "for", "in", "on", "at", "by"}
)  # fmt: skip


def word_count(text: str) -> int:
    """Count whitespace-separated words after stripping citation tags."""
    cleaned = REFERENCE_REGEX.sub("", text).strip()
    return len(WORD_RE.findall(cleaned))


def strip_bullet_marker(bullet: str) -> str:
    """Remove leading list markers such as "- " or "• " that the writer sometimes adds."""
    return BULLET_MARKER_RE.sub("", bullet, count=1)


def _is_abbreviation(token: str) -> bool:
    stripped = token.rstrip(".").lower()
    return stripped in ABBREVIATIONS or bool(INITIALISM_RE.match(token))


def split_sentences(text: str) -> list[str]:
    """Split text into sentences, ignoring periods after common abbreviations."""
    sentences: list[str] = []
    start = 0
    for match in SENTENCE_END_RE.finditer(text):
        candidate = text[start : match.start()].strip()
        last_token = candidate.split()[-1] if candidate.split() else ""
        inside_bold = candidate.count("**") % 2 == 1
        if inside_bold or _is_abbreviation(last_token):
            continue
        sentences.append(text[start : match.end()].strip())
        start = match.end()
    tail = text[start:].strip()
    if tail:
        sentences.append(tail)
    return sentences


def _cut_long_sentence(sentence: str, max_words: int) -> str:
    """Cut one overlong sentence at the last clause boundary, else at a word boundary."""
    words = WORD_RE.findall(sentence)[:max_words]
    head = " ".join(words)
    clause_end = max(head.rfind(";"), head.rfind(","))
    if clause_end > 0:
        clause = head[:clause_end]
        if len(WORD_RE.findall(clause)) >= max_words * MIN_CLAUSE_SHARE:
            return clause
    while len(words) > 1 and words[-1].lower().strip(",;:") in DANGLING_WORDS:
        words = words[:-1]
    return " ".join(words)


def limit_bullet_words(bullet: str, max_words: int = MAX_BULLET_WORDS) -> str:
    """Trim a bullet to ``max_words`` while preserving trailing citation tags.

    Whole trailing sentences are dropped first, so the bullet stays readable. A single
    sentence that is still too long is cut at its last clause boundary.
    """
    references = REFERENCE_REGEX.findall(bullet)
    cleaned = REFERENCE_REGEX.sub("", bullet).strip()
    if len(WORD_RE.findall(cleaned)) <= max_words:
        return bullet

    kept: list[str] = []
    kept_words = 0
    for sentence in split_sentences(cleaned):
        sentence_words = len(WORD_RE.findall(sentence))
        if kept_words + sentence_words > max_words:
            break
        kept.append(sentence)
        kept_words += sentence_words

    trimmed = " ".join(kept) if kept else _cut_long_sentence(cleaned, max_words)
    trimmed = trimmed.rstrip(" ,;:")
    if trimmed and trimmed[-1] not in '.!?"”’)':
        trimmed = f"{trimmed}."
    if references:
        return f"{trimmed}{''.join(references)}"
    return trimmed


def shorten_follow_up_question(
    question: str, max_words: int = MAX_FOLLOW_UP_QUESTION_WORDS
) -> str:
    """Keep follow-up questions short enough to work as search queries."""
    stripped = question.strip()
    if not stripped:
        return ""
    words = WORD_RE.findall(stripped.rstrip("?"))
    if len(words) > max_words:
        stripped = " ".join(words[:max_words])
    if not stripped.endswith("?"):
        stripped = f"{stripped}?"
    return stripped


def normalize_follow_up_questions(questions: list[str] | None) -> list[str]:
    """Drop empty questions and shorten the rest to the search-query limit."""
    if not questions:
        return []
    normalized: list[str] = []
    seen: set[str] = set()
    for question in questions:
        shortened = shorten_follow_up_question(question)
        key = shortened.lower()
        if shortened and key not in seen:
            normalized.append(shortened)
            seen.add(key)
    return normalized


def fallback_follow_up_questions(entity_name: str) -> list[str]:
    """Return the default topic questions when the model emits none."""
    return [
        topic.format(entity=entity_name)
        for topic in DEFAULT_TOPICS[: settings.LLM_FOLLOW_UP_QUESTIONS]
    ]


def qa_pairs_have_answers(qa_pairs: QAPairs) -> bool:
    """Return True when at least one follow-up search produced chunks."""
    return any(pair.answer for pair in qa_pairs.pairs)


def exploratory_results_as_qa_pairs(results: list[Result]) -> QAPairs:
    """Use exploratory chunks as a last-resort brief context."""
    return QAPairs(
        pairs=[
            QuestionAnswer(
                question="What recent company developments are in these articles?",
                answer=results,
            )
        ]
    )


def report_has_actionable_bullets(
    report: SingleEntityReport, min_score: int | None = None
) -> bool:
    """Return True when the writer produced at least one usable bullet.

    With ``min_score`` set, a usable bullet must also reach that relevance score, since
    lower-scored bullets are dropped before the brief is published.
    """
    scores: list[int | None] = list(report.relevance_score)
    scores += [None] * (len(report.report_bulletpoints) - len(scores))
    for bullet, score in zip(report.report_bulletpoints, scores):
        if NO_INFORMATION_TOPIC.lower() in bullet.lower():
            continue
        if min_score is None or (score is not None and score >= min_score):
            return True
    return False
