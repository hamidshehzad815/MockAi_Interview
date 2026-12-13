"""Run one interview: warm-up → questions (+ follow-ups) → candidate's questions → closing.

- The outline and the warm-up question are ready right away; the other sections are
  written in the background while the candidate answers.
- After each answer the LLM decides whether to follow up (a missing core key point, or
  more depth), at most twice per question. If that call fails, the interview moves on.
- Finished threads are scored quietly in the background. Scores nudge the difficulty
  of the next questions up or down within the level.
- The session is saved after every step, so an interview can continue after a restart.
- At the end, `finish()` waits for the scores, writes the final review across all
  answers, and the report is built from both (`report()`).

Interviewer lines that don't need the LLM (greeting, transitions, closing) are fixed
texts. The LLM writes only follow-ups and replies to the candidate's own questions.
"""

import asyncio
import logging
import re
import statistics
from collections.abc import Coroutine
from dataclasses import dataclass
from typing import Any, TypeVar

from pydantic import BaseModel

from app.interview import outline
from app.interview.errors import InvalidMove, PlanningError
from app.interview.planner import generate_section
from app.llm import LLMError, LLMProvider
from app.models import (
    MAX_FOLLOW_UPS,
    Answer,
    AnswerMetadata,
    CandidateQuestion,
    FollowUp,
    FollowUpReason,
    InterviewSetup,
    Question,
    QuestionThread,
    Report,
    Session,
    SessionState,
    Speaker,
    utc_now,
)
from app.models.session import MAX_DIFFICULTY_SHIFT
from app.prompts import load_prompt
from app.reports import build_report
from app.scoring import ReviewError, ScoringError, review_interview, score_thread
from app.scoring.scorer import transcript as thread_transcript
from app.storage import SessionStore

logger = logging.getLogger(__name__)
R = TypeVar("R")

S = SessionState
INTERVIEW_STATES = {S.WARM_UP, S.QUESTION, S.FOLLOW_UP}
ALLOWED_MOVES: dict[SessionState, set[SessionState]] = {
    S.PREPARING: {S.WARM_UP, S.QUESTION},
    S.WARM_UP: {S.QUESTION, S.CANDIDATE_QUESTIONS, S.CLOSING},
    S.QUESTION: {S.QUESTION, S.FOLLOW_UP, S.CANDIDATE_QUESTIONS, S.CLOSING},
    S.FOLLOW_UP: {S.QUESTION, S.FOLLOW_UP, S.CANDIDATE_QUESTIONS, S.CLOSING},
    S.CANDIDATE_QUESTIONS: {S.CANDIDATE_QUESTIONS, S.CLOSING},
    S.CLOSING: {S.SCORING_FINAL},
    S.SCORING_FINAL: {S.REPORT},
    S.REPORT: set(),
}

MAX_CANDIDATE_QUESTIONS = 3
FOLLOW_UP_TEMPERATURE = 0.3
REPLY_TEMPERATURE = 0.5
RAISE_AT = 4.5  # thread average at or above: next questions a bit harder
LOWER_AT = 2.0  # at or below: a bit easier
REVIEW_ATTEMPTS = 2  # the provider already retries busy errors; this covers bad output

THANKS = ["Thank you.", "Thanks.", "Okay, thank you.", "Got it, thanks."]
SECTION_INTROS = {
    outline.CORE: "Let's move on to some {topic} questions.",
    outline.EXPERIENCE: "I'd like to ask about your own experience.",
    outline.BEHAVIORAL: "Now a few questions about situations from your past.",
    outline.MOTIVATION: "One last question about what you're looking for.",
}
MOTIVATION_INTRO = "Now a couple of questions about what you're looking for."
ASK_FOR_QUESTIONS = (
    "That's all the questions I have. Do you have any questions for me about the role or the work?"
)
ANYTHING_ELSE = "Is there anything else you'd like to ask?"
REPLY_FALLBACK = (
    "That's a good question for the hiring team; I don't have the details on that here."
)
CLOSING = (
    "Thank you for your time today. That's the end of the interview. Your report is being prepared."
)
_NO_WORDS = {"no", "nope", "nah", "none", "nothing", "not"}
_DONE_PHRASES = {"i'm good", "im good", "that's all", "thats all", "all good", "i am good"}


@dataclass(frozen=True)
class InterviewerTurn:
    """What the interviewer says next."""

    text: str
    state: SessionState
    done: bool = False  # True once the conversation part is over (closing)


class FollowUpDraft(BaseModel):
    """What the LLM fills in when deciding on a follow-up."""

    action: str = "move_on"  # "follow_up" or "move_on"
    reason: str = ""  # "missing_key_point" or "depth"
    key_point_id: str = ""
    question: str = ""


class InterviewEngine:
    def __init__(
        self,
        session: Session,
        llm: LLMProvider,
        store: SessionStore,
        *,
        background: bool = True,
        scoring_runs: int = 1,
    ) -> None:
        self.session = session
        self.llm = llm
        self.store = store
        self.background = background
        self.scoring_runs = scoring_runs
        self._avoid: list[str] = []
        self._section_tasks: dict[str, asyncio.Task[list[Question]]] = {}
        self._score_tasks: dict[str, asyncio.Task[None]] = {}
        self.scoring_failures: set[str] = set()  # thread ids that couldn't be scored
        self.review_failed = False  # the final review couldn't be written

    # --- starting and continuing -------------------------------------------------

    @classmethod
    async def start(
        cls,
        setup: InterviewSetup,
        llm: LLMProvider,
        store: SessionStore,
        **options: object,
    ) -> tuple["InterviewEngine", InterviewerTurn]:
        """Create the session, prepare the first question and greet the candidate.

        Raises `PlanningError` if the first question can't be prepared, and
        `InvalidSkills` if a chosen skill can't be tested with the topic.
        """
        plan = outline.build_outline(setup)
        session = Session(setup=setup)
        engine = cls(session, llm, store, **options)  # type: ignore[arg-type]
        engine._avoid = store.past_questions(setup.topic, setup.level)
        session.plan = plan
        store.save(session)

        first = plan.sections[0].name  # the warm-up or the opening: a single question
        await engine._ensure_section(first)
        if engine.background:
            engine.prepare_ahead()
        question = await engine._pick_next_question()
        if question is None:
            raise PlanningError("The first question could not be prepared. Try again.")
        engine._move(S.WARM_UP if first == outline.WARM_UP else S.QUESTION)
        thread = engine._open_thread(question)
        total = sum(s.question_count for s in session.plan.sections)
        focus = f", focused on {outline.skill_names(setup.skills)}" if setup.skills else ""
        greeting = (
            f"Hello, and thanks for joining. This is {_article(setup.level.value)} "
            f"{setup.level.value} mock interview for "
            f"{setup.topic}{focus}. I'll ask you about {total} questions, "
            "sometimes with a follow-up. "
            "Take your time and answer as you would in a real interview. Let's start. "
        )
        return engine, engine._say(greeting + question.text, thread.id)

    @classmethod
    async def resume(
        cls, session_id: str, llm: LLMProvider, store: SessionStore, **options: object
    ) -> "InterviewEngine":
        """Continue a saved interview. `current_turn()` gives the last interviewer message."""
        session = store.load(session_id)
        engine = cls(session, llm, store, **options)  # type: ignore[arg-type]
        engine._avoid = store.past_questions(session.setup.topic, session.setup.level)
        if engine.background and session.state in INTERVIEW_STATES:
            engine.prepare_ahead()
        return engine

    def current_turn(self) -> InterviewerTurn | None:
        entry = self.session.last_said_by(Speaker.INTERVIEWER)
        if entry is None:
            return None
        state = self.session.state
        return InterviewerTurn(entry.text, state, done=state not in _CONVERSATION_STATES)

    def prepare_ahead(self) -> None:
        """Start writing the questions of all remaining sections in the background."""
        plan = self.session.plan
        if plan is None:
            return
        for section in plan.sections:
            if not self._has_questions(section.name) and section.name not in self._section_tasks:
                self._section_tasks[section.name] = _background(self._write_section(section.name))

    def close(self) -> None:
        """Stop all background work (before the session is deleted or the app stops)."""
        for task in [*self._section_tasks.values(), *self._score_tasks.values()]:
            task.cancel()
        self._section_tasks.clear()
        self._score_tasks.clear()

    # --- the conversation ----------------------------------------------------------

    async def answer(self, text: str) -> InterviewerTurn:
        """The candidate's message: an answer, or a question at the end."""
        state = self.session.state
        if state in INTERVIEW_STATES:
            return await self._answer_question(text)
        if state is S.CANDIDATE_QUESTIONS:
            return await self._candidate_asks(text)
        raise InvalidMove(f"The interview isn't waiting for an answer (it is at '{state}')")

    async def end_interview(self) -> InterviewerTurn:
        """Stop early: skip to the closing. Answered questions are still scored."""
        if self.session.state not in _CONVERSATION_STATES:
            raise InvalidMove("The interview has already ended")
        return self._close(prefix="")

    async def finish(self) -> None:
        """After the closing: wait for all scores (retrying failed ones), write the final
        review, then `report`. A failed review doesn't block the report."""
        if self.session.state is S.CLOSING:
            self._move(S.SCORING_FINAL)
            self._save()
        if self.session.state is not S.SCORING_FINAL:
            raise InvalidMove("The interview isn't finished yet")
        if self._score_tasks:
            await asyncio.gather(*self._score_tasks.values(), return_exceptions=True)
        for task in self._section_tasks.values():
            task.cancel()
        self.scoring_failures.clear()
        for thread in self.session.threads:
            if thread.answer is not None and self.session.score_for(thread.id) is None:
                await self._score(thread.id)  # never scored, or failed in the background
        await self._review()
        self._move(S.REPORT)
        self._save()

    async def retry_review(self) -> bool:
        """Try the final review again (after it failed). True if the session now has one."""
        if self.session.state is not S.REPORT:
            raise InvalidMove("The interview isn't finished yet")
        if self.session.review is None:
            await self._review()
            self._save()
        return self.session.review is not None

    def report(self) -> Report:
        """The report, built from the scores and the final review."""
        if self.session.state is not S.REPORT:
            raise InvalidMove("The report is ready only after the interview is finished")
        return build_report(self.session)

    async def _review(self) -> None:
        self.review_failed = False
        if self.session.review is not None:
            return
        if not any(t.answer is not None for t in self.session.threads):
            return  # nothing to review
        for _attempt in range(REVIEW_ATTEMPTS):
            try:
                self.session.review = await review_interview(self.session, self.llm)
                return
            except ReviewError as exc:
                logger.warning("final review failed: %s", type(exc.__cause__ or exc).__name__)
        self.review_failed = True

    # --- answering questions -------------------------------------------------------

    async def _answer_question(self, text: str) -> InterviewerTurn:
        thread = self.session.current_thread
        if thread is None:
            raise InvalidMove("There is no open question")
        answer = Answer(
            text=text, metadata=AnswerMetadata(duration_seconds=self._seconds_since_asked())
        )
        if self.session.state is S.FOLLOW_UP and thread.follow_ups:
            *earlier, last = thread.follow_ups
            thread.follow_ups = [*earlier, last.model_copy(update={"answer": answer})]
        else:
            thread.answer = answer
        self.session.say(Speaker.CANDIDATE, answer.text, thread.id)
        self._save()

        if thread.question.section != outline.WARM_UP and len(thread.follow_ups) < MAX_FOLLOW_UPS:
            follow_up = await self._decide_follow_up(thread)
            if follow_up is not None:
                thread.add_follow_up(follow_up)
                self._move(S.FOLLOW_UP)
                return self._say(follow_up.text, thread.id)

        await self._thread_done(thread)
        return await self._ask_next()

    async def _ask_next(self) -> InterviewerTurn:
        previous = self.session.current_thread
        question = await self._pick_next_question()
        thanks = THANKS[len(self.session.threads) % len(THANKS)]
        if question is None:
            self.session.current_thread_id = None
            self._move(S.CANDIDATE_QUESTIONS)
            return self._say(f"{thanks} {ASK_FOR_QUESTIONS}")
        intro = self._section_intro(question.section, previous)
        self._move(S.QUESTION)
        thread = self._open_thread(question)
        return self._say(" ".join(p for p in (thanks, intro, question.text) if p), thread.id)

    def _section_intro(self, section: str, previous: QuestionThread | None) -> str:
        before = previous.question.section if previous else None
        # The opening is already a question of the next section's kind.
        if section == before or before == outline.OPENING:
            return ""
        plan = self.session.plan
        count = (
            next((s.question_count for s in plan.sections if s.name == section), 1) if plan else 1
        )
        if section == outline.MOTIVATION and count > 1:
            return MOTIVATION_INTRO
        return SECTION_INTROS.get(section, "").format(topic=self.session.setup.topic)

    async def _decide_follow_up(self, thread: QuestionThread) -> FollowUp | None:
        question = thread.question
        asked_about = [f.key_point_id for f in thread.follow_ups if f.key_point_id]
        prompt = load_prompt("follow_up_input").format(
            level=self.session.setup.level.value,
            topic=self.session.setup.topic,
            question=question.text,
            key_points="\n".join(
                f"- {p.id}: {p.text} ({'core' if p.core else 'extra'})" for p in question.key_points
            ),
            asked_about=", ".join(asked_about) or "(none)",
            left=MAX_FOLLOW_UPS - len(thread.follow_ups),
            transcript=thread_transcript(thread),
        )
        try:
            draft = await self.llm.generate_json(
                system=load_prompt("follow_up"),
                prompt=prompt,
                schema=FollowUpDraft,
                temperature=FOLLOW_UP_TEMPERATURE,
            )
        except LLMError as exc:
            logger.warning("follow-up decision failed: %s", type(exc).__name__)
            return None
        return follow_up_from_draft(draft, thread)

    # --- candidate's questions and closing -----------------------------------------

    async def _candidate_asks(self, text: str) -> InterviewerTurn:
        entry = self.session.say(Speaker.CANDIDATE, text)
        self._save()
        if is_no_more_questions(entry.text):
            return self._close(prefix="Thank you.")

        reply = await self._reply_to(entry.text)
        self.session.candidate_questions = [
            *self.session.candidate_questions,
            CandidateQuestion(question=entry.text, reply=reply),
        ]
        if len(self.session.candidate_questions) >= MAX_CANDIDATE_QUESTIONS:
            return self._close(prefix=reply)
        self._move(S.CANDIDATE_QUESTIONS)
        return self._say(f"{reply} {ANYTHING_ELSE}")

    async def _reply_to(self, question: str) -> str:
        job = self.session.setup.job
        prompt = load_prompt("candidate_reply_input").format(
            topic=self.session.setup.topic,
            level=self.session.setup.level.value,
            job=job.model_dump_json(exclude_none=True) if job else "(none)",
            question=question,
        )
        try:
            reply = await self.llm.generate_text(
                system=load_prompt("candidate_reply"), prompt=prompt, temperature=REPLY_TEMPERATURE
            )
        except LLMError as exc:
            logger.warning("candidate reply failed: %s", type(exc).__name__)
            return REPLY_FALLBACK
        return " ".join(reply.split()) or REPLY_FALLBACK

    def _close(self, prefix: str) -> InterviewerTurn:
        self.session.current_thread_id = None
        self._move(S.CLOSING)
        turn = self._say(f"{prefix} {CLOSING}".strip())
        return InterviewerTurn(turn.text, turn.state, done=True)

    # --- picking and preparing questions -------------------------------------------

    async def _pick_next_question(self) -> Question | None:
        """The next unasked question: next section with room, closest to the difficulty."""
        plan = self.session.plan
        assert plan is not None
        asked = {t.question.id for t in self.session.threads}
        for section in plan.sections:
            in_section = [t for t in self.session.threads if t.question.section == section.name]
            if len(in_section) >= section.question_count:
                continue
            if not await self._ensure_section(section.name):
                continue  # couldn't be prepared: skip it rather than stop the interview
            unasked = [q for q in plan.questions if q.section == section.name and q.id not in asked]
            if not unasked:
                continue
            target = section.difficulty
            if section.name != outline.WARM_UP:
                target = min(5, max(1, target + self.session.difficulty_shift))
            return min(unasked, key=lambda q: abs(q.difficulty - target))  # first on ties
        return None

    def _has_questions(self, section_name: str) -> bool:
        plan = self.session.plan
        return plan is not None and any(q.section == section_name for q in plan.questions)

    async def _ensure_section(self, section_name: str) -> bool:
        """Make sure the section has questions (waiting for or starting the writing, with one
        retry). False if it couldn't be done."""
        for attempt in range(2):
            if self._has_questions(section_name):
                return True
            task = self._section_tasks.get(section_name)
            if task is None or (task.done() and attempt > 0):
                task = _background(self._write_section(section_name))
                self._section_tasks[section_name] = task
            try:
                await asyncio.shield(task)
            except PlanningError as exc:
                logger.warning("section %s not prepared: %s", section_name, exc)
                self._section_tasks.pop(section_name, None)
        return self._has_questions(section_name)

    async def _write_section(self, section_name: str) -> list[Question]:
        if self._has_questions(section_name):
            return []
        plan = self.session.plan
        assert plan is not None
        questions = await generate_section(
            self.session.setup, plan, section_name, self.llm, avoid=self._avoid
        )
        self._save()
        return questions

    def _open_thread(self, question: Question) -> QuestionThread:
        thread = QuestionThread(question=question)
        self.session.add_thread(thread)
        self.session.current_thread_id = thread.id
        return thread

    # --- quiet scoring and difficulty ----------------------------------------------

    async def _thread_done(self, thread: QuestionThread) -> None:
        if self.background:
            self._score_tasks[thread.id] = _background(self._score(thread.id))
        else:
            await self._score(thread.id)

    async def _score(self, thread_id: str) -> None:
        thread = self.session.thread(thread_id)
        if thread is None or thread.answer is None or self.session.score_for(thread_id):
            return
        try:
            score = await score_thread(
                thread, self.session.setup.level, self.llm, runs=self.scoring_runs
            )
        except ScoringError as exc:
            self.scoring_failures.add(thread_id)
            logger.warning("scoring failed thread=%s: %s", thread_id, type(exc).__name__)
            return
        self.session.add_score(score)
        if thread.question.section != outline.WARM_UP:
            self._adjust_difficulty([s.score for s in score.dimension_scores])
        self._save()

    def _adjust_difficulty(self, scores: list[int]) -> None:
        average = statistics.mean(scores)
        shift = self.session.difficulty_shift
        if average >= RAISE_AT:
            shift += 1
        elif average <= LOWER_AT:
            shift -= 1
        self.session.difficulty_shift = max(-MAX_DIFFICULTY_SHIFT, min(MAX_DIFFICULTY_SHIFT, shift))

    # --- small helpers ---------------------------------------------------------------

    def _move(self, state: SessionState) -> None:
        current = self.session.state
        if state not in ALLOWED_MOVES[current]:
            raise InvalidMove(f"Can't go from '{current}' to '{state}'")
        self.session.state = state

    def _say(self, text: str, thread_id: str | None = None) -> InterviewerTurn:
        self.session.say(Speaker.INTERVIEWER, text, thread_id)
        self._save()
        return InterviewerTurn(text, self.session.state)

    def _save(self) -> None:
        self.store.save(self.session)

    def _seconds_since_asked(self) -> float | None:
        entry = self.session.last_said_by(Speaker.INTERVIEWER)
        if entry is None:
            return None
        return round(max(0.0, (utc_now() - entry.at).total_seconds()), 1)


_CONVERSATION_STATES = INTERVIEW_STATES | {S.CANDIDATE_QUESTIONS}


def _background(coroutine: Coroutine[Any, Any, R]) -> "asyncio.Task[R]":
    """Start a background task whose error is always collected (and logged by type only)."""
    task = asyncio.create_task(coroutine)
    task.add_done_callback(_collect_error)
    return task


def _collect_error(task: asyncio.Task[Any]) -> None:
    if not task.cancelled() and (error := task.exception()) is not None:
        logger.debug("background task failed: %s", type(error).__name__)


def _article(word: str) -> str:
    return "an" if word[:1].lower() in "aeiou" else "a"


def follow_up_from_draft(draft: FollowUpDraft, thread: QuestionThread) -> FollowUp | None:
    """A valid follow-up from the LLM's decision, or None to move on."""
    text = " ".join(draft.question.split())
    if draft.action.strip().lower() != "follow_up" or not text:
        return None
    reason = draft.reason.strip().lower()
    point_id = draft.key_point_id.strip()
    if reason == FollowUpReason.MISSING_KEY_POINT and thread.question.key_point(point_id):
        return FollowUp(text=text, reason=FollowUpReason.MISSING_KEY_POINT, key_point_id=point_id)
    return FollowUp(text=text, reason=FollowUpReason.DEPTH)


def is_no_more_questions(text: str) -> bool:
    """'No', 'no thanks', "that's all"… but not a real question."""
    if "?" in text:
        return False
    lowered = text.strip().lower()
    words = re.findall(r"[a-z']+", lowered)
    if not words:
        return True
    if any(phrase in lowered for phrase in _DONE_PHRASES) and len(words) <= 6:
        return True
    return words[0] in _NO_WORDS and len(words) <= 6
