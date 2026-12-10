"""Building the report from a session (plain code, no LLM)."""

from typing import Any

import pytest
from factories import plan_data, question_data

from app.models import (
    Answer,
    AnswerMetadata,
    AreaEstimate,
    Band,
    Comparison,
    Contradiction,
    FinalReview,
    FollowUp,
    InterviewPlan,
    InterviewSetup,
    Question,
    QuestionThread,
    RecurringGap,
    Session,
    ThreadScore,
)
from app.reports import build_report, render_markdown
from app.reports.builder import dimension_score, prompted_note, question_score

WARM = question_data(
    id="qw", text="Tell me about yourself.", section="warm-up", difficulty=1,
    dimensions=["communication", "motivation"],
)  # fmt: skip


def answered(thread_id: str, question: dict[str, Any], text: str, *, seconds: float = 30.0,
             follow_up: bool = False) -> QuestionThread:  # fmt: skip
    thread = QuestionThread(
        id=thread_id,
        question=Question(**question),
        answer=Answer(text=text, metadata=AnswerMetadata(duration_seconds=seconds)),
    )
    if follow_up:
        thread.add_follow_up(
            FollowUp(
                text="Can a tuple be a dict key?",
                reason="missing_key_point",
                key_point_id="kp2",
                answer=Answer(text="Yes it can.", metadata=AnswerMetadata(duration_seconds=12.5)),
            )
        )
    return thread


def score(thread: QuestionThread, *, kp1: str = "unprompted", kp2: str = "unprompted",
          gaps: list[str] | None = None, tips: list[str] | None = None,
          **dims: int) -> ThreadScore:  # fmt: skip
    quote = thread.answer.text
    return ThreadScore(
        thread_id=thread.id,
        question_id=thread.question.id,
        dimension_scores=[
            {"dimension": d, "score": s, "evidence": [quote, "second", "third"], "reason": f"{d}."}
            for d, s in dims.items()
        ],
        key_points=[
            {"key_point_id": "kp1", "status": kp1},
            {"key_point_id": "kp2", "status": kp2},
        ],
        strengths=["Clear."],
        gaps=gaps or [],
        better_answer=f"Better answer for {thread.id}.",
        confidence_tips=tips or [],
    )


def session(*, review: FinalReview | None = None, scored_t3: bool = True) -> Session:
    """Warm-up + 3 core questions (4 planned): t1 strong, t2 weak, t3 middle."""
    qs = [question_data(id=f"q{n}", text=f"Core question {n}?") for n in (1, 2, 3)]
    plan = plan_data(questions=[WARM, *qs])  # warm-up 1 + core 3 = 4 planned
    s = Session(
        setup=InterviewSetup(level="intermediate", topic="python developer"),
        plan=InterviewPlan(**plan),
        state="report",
    )
    threads = [
        answered("tw", WARM, "I am a developer who likes Python."),
        answered("t1", qs[0], "Lists can change and tuples can't.", follow_up=True),
        answered("t2", qs[1], "I am not sure, maybe a set?", seconds=50),
        answered("t3", qs[2], "A dict maps keys to values."),
    ]
    for t in threads:
        s.add_thread(t)
    s.add_score(score(threads[0], communication=5, motivation=4))
    s.add_score(score(threads[1], kp2="prompted", knowledge=4, communication=4,
                      tips=["Say it with confidence."]))  # fmt: skip
    s.add_score(score(threads[2], kp1="missing", gaps=["No example.", "Too short."],
                      knowledge=2, communication=3, tips=["say it with confidence"]))  # fmt: skip
    if scored_t3:
        s.add_score(score(threads[3], gaps=["No example."], knowledge=3, communication=3))
    s.review = review
    return s


def review(**overrides: Any) -> FinalReview:
    data: dict[str, Any] = {
        "summary": "Good basics; add examples.",
        "area_levels": [
            AreaEstimate(area="Data types", level="intermediate", thread_ids=["t1"], reason="ok"),
            AreaEstimate(area="Sets", level="beginner", thread_ids=["t2"], reason="unsure"),
            AreaEstimate(area="Dicts", level="advanced", thread_ids=["t3"], reason="deep"),
        ],
        "contradictions": [
            Contradiction(
                first_quote="likes Python",
                first_thread_id="tw",
                second_quote="maybe a set",
                second_thread_id="t2",
                note="n",
            )
        ],
        "recurring_gaps": [RecurringGap(gap="No examples.", thread_ids=["t2", "t3"])],
        "communication_habits": ["Answers first."],
        "your_questions": "Good question about the team.",
        "confidence_tips": ["Avoid 'maybe'."],
        "top_three": ["Give examples.", "Use numbers.", "Answer first."],
    }
    data.update(overrides)
    return FinalReview(**data)


# --- combining scores ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("scores", "number", "band"),
    [
        ([3], 3.0, "solid"),
        ([3, 4], 3.5, "strong"),
        ([3, 3, 4], 3.3, "solid"),
        ([1, 1, 2], 1.3, "weak"),
        ([1, 2], 1.5, "needs_work"),
        ([4, 5], 4.5, "excellent"),
        ([3, 3, 3, 4], 3.3, "solid"),  # 3.25: round() would give 3.2
    ],
)
def test_dimension_number_is_the_average_and_the_band_follows(
    scores: list[int], number: float, band: str
) -> None:
    assert dimension_score(scores) == number
    assert Band.from_average(number) is Band(band)


def test_every_possible_number_has_the_nearest_band() -> None:
    for tenths in range(10, 51):
        expected = 1 + sum(tenths >= limit for limit in (15, 25, 35, 45))
        assert Band.from_average(tenths / 10) is Band.from_score(expected), tenths
    for bad in (0.9, 5.1):
        with pytest.raises(ValueError):
            Band.from_average(bad)


@pytest.mark.parametrize(
    ("scores", "number"), [([4], 4), ([4, 5], 4), ([2, 3], 2), ([3, 4, 4], 4), ([3, 3, 4], 3)]
)
def test_question_number_never_looks_better_than_its_parts(scores: list[int], number: int) -> None:
    assert question_score(scores) == number


def test_overall_score_is_the_average_of_the_shown_numbers() -> None:
    report = build_report(session())
    assert [d.score for d in report.dimensions] == [3.0, 3.3]
    assert report.overall_score == 63  # (3.0 + 3.3) / 2 = 3.15, × 20
    assert report.overall_answers == 3  # the warm-up isn't counted
    assert [q.score for q in report.questions] == [4, 4, 2, 3]


def test_no_overall_score_without_counted_answers() -> None:
    s = session()
    s.scores = [x for x in s.scores if x.thread_id == "tw"]
    report = build_report(s)
    assert report.overall_score is None and report.overall_answers == 0
    assert "Overall score" not in render_markdown(report)
    assert [q.score for q in report.questions] == [4, None, None, None]


def test_dimension_bands_leave_out_the_warm_up() -> None:
    report = build_report(session(review=review()))
    by_dim = {d.dimension.value: d for d in report.dimensions}

    assert list(by_dim) == ["knowledge", "communication"]  # motivation only in the warm-up
    knowledge = by_dim["knowledge"]
    assert (knowledge.score, knowledge.band, knowledge.question_count) == (3, Band.SOLID, 3)
    assert knowledge.label == "Topic knowledge"
    assert not knowledge.limited_evidence
    # communication: 4, 3, 3 (the warm-up's 5 isn't counted)
    assert by_dim["communication"].score == 3.3


def test_evidence_shows_the_lowest_and_highest_answer_first() -> None:
    knowledge = build_report(session()).dimensions[0]
    assert [e.thread_id for e in knowledge.evidence] == ["t2", "t1", "t3"]
    assert [e.score for e in knowledge.evidence] == [2, 4, 3]
    assert knowledge.evidence[0].quotes == ["I am not sure, maybe a set?", "second"]
    assert knowledge.evidence[0].question == "Core question 2?"


def test_one_answer_is_limited_evidence() -> None:
    s = session(scored_t3=False)
    s.scores = [x for x in s.scores if x.thread_id in {"tw", "t1"}]
    [knowledge, communication] = build_report(s).dimensions
    assert knowledge.limited_evidence and knowledge.question_count == 1


# --- question by question ------------------------------------------------------------


def test_question_feedback() -> None:
    report = build_report(session())
    warm, t1, t2, t3 = report.questions

    assert not warm.counts_toward_bands and warm.scored
    assert [b.label for b in warm.bands] == ["Communication", "Motivation and fit"]
    assert t1.follow_up_count == 1
    assert t1.answer_seconds == 42.5  # main answer + follow-up
    assert t1.prompted == ["Tuples can be dict keys"]
    assert t1.prompted_note == (
        'You brought up "Tuples can be dict keys" only after being asked; '
        "next time, mention it yourself."
    )
    assert t2.missing == ["Lists are mutable, tuples are immutable"]  # core only
    assert t2.prompted_note is None
    assert t3.better_answer == "Better answer for t3."


def test_prompted_note_for_several_points() -> None:
    assert prompted_note(["A.", "B", "C"]) == (
        'You brought up "A", "B" and "C" only after being asked; next time, mention them yourself.'
    )


# --- with and without the final review ------------------------------------------------


def test_report_with_the_review() -> None:
    report = build_report(session(review=review()))
    assert report.review_available
    assert report.summary == "Good basics; add examples."
    assert report.top_three == ["Give examples.", "Use numbers.", "Answer first."]
    assert [(a.area, a.compared) for a in report.areas] == [
        ("Data types", Comparison.AT),
        ("Sets", Comparison.BELOW),
        ("Dicts", Comparison.ABOVE),
    ]
    assert report.contradictions[0].second_thread_id == "t2"
    assert report.recurring_gaps[0].gap == "No examples."
    assert report.your_questions == "Good question about the team."
    # review tips first, duplicates (ignoring case and the final dot) removed
    assert report.confidence_tips == ["Avoid 'maybe'.", "Say it with confidence."]
    assert report.notes == []
    assert (report.planned, report.answered) == (4, 4)
    assert not report.topic_tuned  # "python developer" isn't a tuned topic
    assert "less tested" in render_markdown(report)
    s2 = session(review=review())
    s2.setup = s2.setup.model_copy(update={"topic": "Backend developer"})
    tuned = build_report(s2)
    assert tuned.topic_tuned and "less tested" not in render_markdown(tuned)


def test_report_without_the_review_uses_the_scores() -> None:
    report = build_report(session())
    assert not report.review_available
    assert report.summary is None and report.areas == []
    # weakest dimensions first (with the gap of their weakest answer), then common gaps
    assert report.top_three == [
        "Topic knowledge: No example.",
        "Communication: No example.",
        "Too short.",
    ]
    assert report.notes == [
        "The overall review couldn't be prepared, so the summary and the level per area are "
        "missing."
    ]


def test_strong_interview_without_review_has_few_or_no_top_items() -> None:
    s = session()
    s.scores = [x.model_copy(update={"gaps": []}) for x in s.scores]
    for x in s.scores:
        x.dimension_scores = [d.model_copy(update={"score": 5}) for d in x.dimension_scores]
    assert build_report(s).top_three == []


def test_unscored_and_unanswered_questions_are_noted() -> None:
    s = session(review=review(), scored_t3=False)
    report = build_report(s)
    assert not report.questions[3].scored
    assert report.notes == ["1 answer couldn't be scored, so its feedback is missing."]

    s.plan.sections[1].question_count = 5  # 6 planned, 4 answered
    assert build_report(s).notes[0] == (
        "4 of the 6 planned questions were answered, so this report is based on less evidence."
    )


def test_nothing_answered() -> None:
    s = Session(
        setup=InterviewSetup(level="beginner", topic="python developer"),
        plan=InterviewPlan(**plan_data()),
        state="report",
    )
    report = build_report(s)
    assert report.answered == 0 and report.dimensions == [] and report.questions == []
    assert report.notes == ["No questions were answered, so there is nothing to report yet."]
    assert "nothing to report yet" in render_markdown(report)


# --- Markdown --------------------------------------------------------------------------


def test_markdown_has_every_part() -> None:
    text = render_markdown(build_report(session(review=review())))
    for part in [
        "# Interview report: python developer (intermediate)",
        "## Summary\n\nGood basics; add examples.",
        "## Top 3 things to work on\n\n1. Give examples.",
        "**Overall score: 63 / 100** (based on 3 answers)",
        "### Topic knowledge: 3.0 / 5 (Solid)",
        "### Communication: 3.3 / 5 (Solid)",
        "_based on 3 answers_",
        "- **2 / 5 (Needs work)** on: Core question 2?\n  > I am not sure, maybe a set?",
        "- **Dicts:** advanced (above your chosen level). deep",
        'You said "likes Python", but another answer says "maybe a set".',
        "- No examples. (2 answers)",
        "### 2. Core question 1?",
        "_core skills · difficulty 2 · 1 follow-up · 42 s_",
        "_warm-up · difficulty 1 · 30 s · not counted in the scores_",
        "**Score: 4 / 5**\n\nTopic knowledge: 4 / 5 (Strong) · Communication: 4 / 5 (Strong)",
        "**Key points not covered:**\n\n- Lists are mutable, tuples are immutable",
        "> Better answer for t3.",
        "## Confidence tips",
        "## Your questions",
    ]:
        assert part in text, part
