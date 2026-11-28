"""Running a whole interview with a scripted fake LLM (no network, temporary folder)."""

import logging
from pathlib import Path
from typing import Any

import pytest
from interview_factory import questions_for_any_section, score_for_any_thread
from llm_script import ScriptedLLM

from app.interview.errors import InvalidMove, PlanningError
from app.interview.flow import (
    ANYTHING_ELSE,
    ASK_FOR_QUESTIONS,
    CLOSING,
    REPLY_FALLBACK,
    FollowUpDraft,
    InterviewEngine,
    is_no_more_questions,
)
from app.interview.outline import BEHAVIORAL, CORE, WARM_UP
from app.llm import LLMRateLimited, LLMUnavailable
from app.models import (
    FollowUpReason,
    InterviewSetup,
    SessionState,
    Speaker,
)
from app.reports import render_markdown
from app.scoring.review import ReviewDraft
from app.storage import SessionStore

pytestmark = pytest.mark.anyio

S = SessionState
MOVE_ON = FollowUpDraft(action="move_on")
REVIEW = ReviewDraft(summary="A solid interview overall.", top_three=["Give examples."])


def follow_up(question: str = "Can you say more about collisions?", **kw: Any) -> FollowUpDraft:
    data = {"action": "follow_up", "reason": "missing_key_point", "key_point_id": "k2"}
    data.update(kw)
    return FollowUpDraft(question=question, **data)


def llm(**overrides: Any) -> ScriptedLLM:
    handlers: dict[str, Any] = {
        "QuestionsDraft": questions_for_any_section,
        "FollowUpDraft": MOVE_ON,
        "ScoreDraft": score_for_any_thread(),
        "ReviewDraft": REVIEW,
        "text": "The team works on payments APIs.",
    }
    handlers.update(overrides)
    return ScriptedLLM(**handlers)


@pytest.fixture
def store(tmp_path: Path) -> SessionStore:
    return SessionStore(tmp_path / "data")


def setup(**values: object) -> InterviewSetup:
    data = {"level": "intermediate", "topic": "backend developer"}
    data.update(values)
    return InterviewSetup(**data)


async def start(store: SessionStore, model: ScriptedLLM, **options: Any) -> InterviewEngine:
    options.setdefault("background", False)
    engine, _ = await InterviewEngine.start(setup(), model, store, **options)
    return engine


async def answer_all_questions(engine: InterviewEngine) -> None:
    n = 0
    while engine.session.state in {S.WARM_UP, S.QUESTION, S.FOLLOW_UP}:
        n += 1
        await engine.answer(f"My answer number {n} about hashing and buckets.")


# --- a whole interview -----------------------------------------------------------


async def test_full_interview_from_greeting_to_report(store: SessionStore) -> None:
    model = llm(FollowUpDraft=[follow_up(), MOVE_ON] + [MOVE_ON] * 10)
    engine, turn = await InterviewEngine.start(setup(), model, store, background=False)
    session = engine.session

    # greeting + warm-up question
    assert turn.state is S.WARM_UP
    assert turn.text.startswith(
        "Hello, and thanks for joining. This is an intermediate mock interview for backend"
    )
    assert "about 7 questions" in turn.text
    assert turn.text.endswith(session.threads[0].question.text)
    assert session.threads[0].question.section == WARM_UP

    # warm-up: never a follow-up; next comes the core section with an intro
    turn = await engine.answer("I studied computer science and like building APIs.")
    assert model.calls_for("FollowUpDraft") == []
    assert turn.state is S.QUESTION
    assert "Let's move on to some backend developer questions." in turn.text

    # first core answer gets a follow-up, the follow-up answer moves on
    turn = await engine.answer("A hash map stores keys in buckets.")
    assert turn.state is S.FOLLOW_UP
    assert turn.text == "Can you say more about collisions?"
    turn = await engine.answer("Collisions go into a list in the bucket.")
    assert turn.state is S.QUESTION

    await answer_all_questions(engine)
    assert session.state is S.CANDIDATE_QUESTIONS
    assert session.last_said_by(Speaker.INTERVIEWER).text.endswith(ASK_FOR_QUESTIONS)
    sections = [t.question.section for t in session.threads]
    assert sections == [WARM_UP] + [CORE] * 4 + [BEHAVIORAL] * 2

    # the candidate's questions, then the closing
    turn = await engine.answer("What does the team work on?")
    assert turn.text == f"The team works on payments APIs. {ANYTHING_ELSE}"
    turn = await engine.answer("No, thank you.")
    assert turn.done and turn.state is S.CLOSING
    assert turn.text == f"Thank you. {CLOSING}"
    assert session.candidate_questions[0].reply == "The team works on payments APIs."

    with pytest.raises(InvalidMove):
        engine.report()  # not before the interview is finished
    await engine.finish()
    assert session.state is S.REPORT
    assert len(session.scores) == 7
    for thread in session.threads:
        session.score_for(thread.id).check_matches(thread)

    # the final review sees the whole interview, and the report is built from it
    [review_call] = model.calls_for("ReviewDraft")
    assert "## Q7" in review_call.prompt and "- What does the team work on?" in review_call.prompt
    assert session.review.summary == "A solid interview overall."
    report = engine.report()
    assert report.summary == "A solid interview overall."
    assert report.answered == report.planned == 7
    assert len(report.questions) == 7 and report.dimensions

    # everything was saved
    saved = store.load(session.id)
    assert saved == session
    speakers = [e.speaker for e in saved.transcript]
    assert speakers[0] is Speaker.INTERVIEWER and speakers[-1] is Speaker.INTERVIEWER
    assert all(a is not b for a, b in zip(speakers, speakers[1:], strict=False))  # turns alternate


async def test_answers_record_the_time_taken(store: SessionStore) -> None:
    engine = await start(store, llm())
    await engine.answer("My background is in APIs.")
    assert engine.session.threads[0].answer.metadata.duration_seconds is not None


async def test_background_mode_scores_everything_by_the_end(store: SessionStore) -> None:
    engine = await start(store, llm(), background=True)
    await answer_all_questions(engine)
    await engine.answer("no")
    await engine.finish()
    assert engine.session.state is S.REPORT
    assert len(engine.session.scores) == len(engine.session.threads) == 7


# --- follow-ups --------------------------------------------------------------------


async def test_at_most_two_follow_ups_per_question(store: SessionStore) -> None:
    model = llm(FollowUpDraft=follow_up())
    engine = await start(store, model)
    await engine.answer("warm-up answer")
    await engine.answer("core answer")
    await engine.answer("follow-up answer 1")
    turn = await engine.answer("follow-up answer 2")
    assert turn.state is S.QUESTION  # moved on after two
    assert len(engine.session.threads[1].follow_ups) == 2
    assert len(model.calls_for("FollowUpDraft")) == 2  # not asked a third time


async def test_follow_up_with_an_unknown_key_point_becomes_a_depth_question(
    store: SessionStore,
) -> None:
    engine = await start(store, llm(FollowUpDraft=[follow_up(key_point_id="k99"), MOVE_ON]))
    await engine.answer("warm-up answer")
    await engine.answer("core answer")
    fu = engine.session.threads[1].follow_ups[0]
    assert fu.reason is FollowUpReason.DEPTH and fu.key_point_id is None


async def test_follow_up_prompt_has_key_points_and_the_answer(store: SessionStore) -> None:
    model = llm()
    engine = await start(store, model)
    await engine.answer("warm-up answer")
    await engine.answer("Buckets hold the keys.")
    prompt = model.calls_for("FollowUpDraft")[0].prompt
    assert "- k1: Hashing maps keys to buckets (core)" in prompt
    assert "Candidate: Buckets hold the keys." in prompt
    assert "Follow-ups left for this question: 2" in prompt


@pytest.mark.parametrize(
    "decision", [LLMUnavailable("down"), FollowUpDraft(action="follow_up", question="  ")]
)
async def test_failed_or_empty_decision_just_moves_on(store: SessionStore, decision: Any) -> None:
    engine = await start(store, llm(FollowUpDraft=decision))
    await engine.answer("warm-up answer")
    turn = await engine.answer("core answer")
    assert turn.state is S.QUESTION
    assert engine.session.threads[1].follow_ups == []


# --- difficulty adjustment ---------------------------------------------------------


async def test_strong_answers_make_the_next_questions_harder(store: SessionStore) -> None:
    engine = await start(store, llm(ScoreDraft=score_for_any_thread(score=5)))
    await engine.answer("warm-up")  # warm-up scores don't move the difficulty
    assert engine.session.difficulty_shift == 0
    first_core = engine.session.current_thread.question
    assert first_core.difficulty == 3  # intermediate target
    await engine.answer("strong core answer")
    assert engine.session.difficulty_shift == 1
    assert engine.session.current_thread.question.difficulty == 4


async def test_weak_answers_make_the_next_questions_easier(store: SessionStore) -> None:
    engine = await start(store, llm(ScoreDraft=score_for_any_thread(score=1, kp_status="missing")))
    await engine.answer("warm-up")
    await engine.answer("I don't know")
    assert engine.session.difficulty_shift == -1
    assert engine.session.current_thread.question.difficulty == 2
    for _ in range(3):
        await engine.answer("I don't know")
    assert engine.session.difficulty_shift == -2  # never below -2


# --- candidate's questions -----------------------------------------------------------


async def test_up_to_three_candidate_questions_then_closing(store: SessionStore) -> None:
    engine = await start(store, llm())
    await answer_all_questions(engine)
    await engine.answer("What is the stack?")
    await engine.answer("How big is the team?")
    turn = await engine.answer("What are the next steps?")
    assert turn.done and turn.state is S.CLOSING
    assert turn.text == f"The team works on payments APIs. {CLOSING}"
    assert len(engine.session.candidate_questions) == 3


async def test_reply_failure_uses_a_neutral_fallback(store: SessionStore) -> None:
    model = llm(text=LLMRateLimited("quota"))
    engine = await start(store, model)
    await answer_all_questions(engine)
    turn = await engine.answer("What is the salary?")
    assert turn.text == f"{REPLY_FALLBACK} {ANYTHING_ELSE}"
    assert "<question>\nWhat is the salary?\n</question>" in model.calls_for("text")[0].prompt


@pytest.mark.parametrize(
    ("text", "done"),
    [
        ("No", True),
        ("no thanks!", True),
        ("Nope, that's all", True),
        ("Nothing else, thank you.", True),
        ("I'm good, thanks", True),
        ("   ", True),
        ("No, but what does the team build?", False),
        ("What is the tech stack", False),
        ("Not really sure what to ask, but how long is onboarding?", False),
    ],
)
def test_no_more_questions(text: str, done: bool) -> None:
    assert is_no_more_questions(text) is done


# --- ending early, invalid moves, failures --------------------------------------------


async def test_ending_early_scores_only_answered_questions(store: SessionStore) -> None:
    engine = await start(store, llm())
    await engine.answer("warm-up")
    await engine.answer("core 1")
    turn = await engine.end_interview()
    assert turn.done and turn.text == CLOSING
    await engine.finish()
    session = engine.session
    assert session.state is S.REPORT
    assert len(session.threads) == 3  # the third was asked but not answered
    assert len(session.scores) == 2
    assert "## Q3" not in engine.llm.calls_for("ReviewDraft")[0].prompt
    assert engine.report().notes == [
        "2 of the 7 planned questions were answered, so this report is based on less evidence."
    ]


async def test_invalid_moves_are_refused(store: SessionStore) -> None:
    engine = await start(store, llm())
    with pytest.raises(InvalidMove):
        await engine.finish()  # still interviewing
    await engine.end_interview()
    with pytest.raises(InvalidMove):
        await engine.answer("too late")
    with pytest.raises(InvalidMove):
        await engine.end_interview()


async def test_first_question_failure_is_reported(store: SessionStore) -> None:
    with pytest.raises(PlanningError):
        await InterviewEngine.start(
            setup(), llm(QuestionsDraft=LLMUnavailable("down")), store, background=False
        )


async def test_a_section_that_cant_be_prepared_is_skipped(store: SessionStore) -> None:
    def questions(call: Any) -> Any:
        if "Section: behavioral" in call.prompt:
            raise LLMUnavailable("down")
        return questions_for_any_section(call)

    engine = await start(store, llm(QuestionsDraft=questions))
    await answer_all_questions(engine)
    assert engine.session.state is S.CANDIDATE_QUESTIONS
    assert {t.question.section for t in engine.session.threads} == {WARM_UP, CORE}


async def test_scoring_failures_are_retried_at_the_end(store: SessionStore) -> None:
    good = score_for_any_thread()
    attempts = {"n": 0}

    def flaky(call: Any) -> Any:
        attempts["n"] += 1
        if attempts["n"] <= 2:
            raise LLMUnavailable("busy")
        return good(call)

    engine = await start(store, llm(ScoreDraft=flaky))
    await engine.answer("warm-up")
    await engine.answer("core 1")
    assert len(engine.session.scores) == 0 and len(engine.scoring_failures) == 2
    await engine.end_interview()
    await engine.finish()
    assert len(engine.session.scores) == 2


# --- saving and continuing -----------------------------------------------------------


async def test_interview_continues_after_a_restart(store: SessionStore) -> None:
    engine = await start(store, llm())
    await engine.answer("warm-up")
    asked = engine.session.current_thread.question.text

    again = await InterviewEngine.resume(engine.session.id, llm(), store, background=False)
    assert again.session == engine.session
    turn = again.current_turn()
    assert turn.state is S.QUESTION and turn.text.endswith(asked)
    await again.answer("core 1")
    assert len(again.session.threads) == 3
    assert store.load(again.session.id).threads[1].answer.text == "core 1"


async def test_past_questions_are_avoided(store: SessionStore) -> None:
    first = await start(store, llm())
    old_question = first.session.threads[0].question.text
    model = llm()
    await start(store, model)
    assert f"- {old_question}" in model.calls_for("QuestionsDraft")[0].prompt


# --- privacy -------------------------------------------------------------------------


async def test_logs_never_contain_answers(
    store: SessionStore, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    secret = "I was fired from Acme for arguing with my boss"
    engine = await start(store, llm(FollowUpDraft=LLMUnavailable("down")))
    await engine.answer(secret)
    await engine.answer(secret)
    engine.llm.on("ReviewDraft", LLMUnavailable("down"))
    await engine.end_interview()
    await engine.finish()
    assert render_markdown(engine.report())  # the report has the answers; logs must not
    assert caplog.records
    assert secret not in caplog.text
    assert secret not in repr(engine.session)


# --- final review and report ---------------------------------------------------------


async def test_failed_review_doesnt_block_the_report(store: SessionStore) -> None:
    model = llm(ReviewDraft=LLMUnavailable("down"))
    engine = await start(store, model)
    await engine.answer("warm-up")
    await engine.answer("core 1")
    await engine.end_interview()
    await engine.finish()

    assert engine.session.state is S.REPORT
    assert engine.session.review is None and engine.review_failed
    assert len(model.calls_for("ReviewDraft")) == 2  # tried twice
    report = engine.report()
    assert not report.review_available and report.questions

    model.on("ReviewDraft", REVIEW)  # the provider is back
    assert await engine.retry_review()
    assert not engine.review_failed
    assert store.load(engine.session.id).review.summary == "A solid interview overall."
    assert await engine.retry_review()  # already there: no new call
    assert len(model.calls_for("ReviewDraft")) == 3


async def test_review_without_summary_is_tried_again(store: SessionStore) -> None:
    model = llm(ReviewDraft=[ReviewDraft(summary=" "), REVIEW])
    engine = await start(store, model)
    await engine.answer("warm-up")
    await engine.end_interview()
    await engine.finish()
    assert engine.session.review.summary == "A solid interview overall."


async def test_nothing_answered_means_no_review(store: SessionStore) -> None:
    model = llm()
    engine = await start(store, model)
    await engine.end_interview()
    await engine.finish()
    assert model.calls_for("ReviewDraft") == [] and not engine.review_failed
    assert engine.report().notes == [
        "No questions were answered, so there is nothing to report yet."
    ]


async def test_retry_review_only_after_the_interview(store: SessionStore) -> None:
    engine = await start(store, llm())
    with pytest.raises(InvalidMove):
        await engine.retry_review()


async def test_finish_continues_after_a_restart_during_scoring(store: SessionStore) -> None:
    engine = await start(store, llm())
    await engine.answer("warm-up")
    await engine.end_interview()
    engine.session.state = S.SCORING_FINAL  # stopped while scoring
    engine.store.save(engine.session)

    again = await InterviewEngine.resume(engine.session.id, llm(), store, background=False)
    await again.finish()
    assert again.session.state is S.REPORT and again.session.review is not None
