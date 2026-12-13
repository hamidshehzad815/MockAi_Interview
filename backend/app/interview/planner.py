"""Write the questions for one outline section, each with its rubric and key points.

Rubric and key points are written together with the question, before any answer exists,
so scoring is always against a fixed standard. The LLM fills a loose draft schema; the code
cleans it into strict `Question`s.
"""

import json
import logging
from collections.abc import Iterable

from pydantic import BaseModel

from app.interview.errors import PlanningError
from app.interview.outline import section_purpose, skill_names
from app.llm import LLMError, LLMProvider
from app.models import (
    Dimension,
    InterviewPlan,
    InterviewSetup,
    KeyPoint,
    Level,
    PlanSection,
    Question,
    Rubric,
    new_id,
)
from app.prompts import load_prompt
from app.topics import find_topic

logger = logging.getLogger(__name__)

TEMPERATURE = 0.7  # some variety between interviews
EXTRA_QUESTIONS = 2  # spare questions in multi-question sections, for difficulty changes
MAX_KEY_POINTS = 6
MAX_AVOID = 60

LEVEL_DESCRIPTION = {
    Level.BEGINNER: "a student, new graduate or someone in their first job",
    Level.INTERMEDIATE: "someone with about 2–5 years of experience",
    Level.ADVANCED: "an experienced senior person (5+ years) who leads work",
}

# --- what the LLM fills in --------------------------------------------------------


class KeyPointDraft(BaseModel):
    text: str = ""
    core: bool = True


class RubricDraft(BaseModel):
    weak: str = ""
    solid: str = ""
    excellent: str = ""


class QuestionDraft(BaseModel):
    text: str = ""
    difficulty: int = 0
    dimensions: list[str] = []
    rubric: RubricDraft = RubricDraft()
    key_points: list[KeyPointDraft] = []


class QuestionsDraft(BaseModel):
    questions: list[QuestionDraft] = []


# --- planning -----------------------------------------------------------------------


def pool_size(section: PlanSection) -> int:
    extra = EXTRA_QUESTIONS if section.question_count > 1 else 0
    return section.question_count + extra


def difficulty_spread(section: PlanSection) -> list[int]:
    """Difficulties to ask for: around the section's target, e.g. 3 → [3, 2, 4, 3, 2, 4]."""
    if pool_size(section) == 1:
        return [section.difficulty]
    offsets = [0, -1, 1]
    return [min(5, max(1, section.difficulty + offsets[i % 3])) for i in range(pool_size(section))]


async def generate_section(
    setup: InterviewSetup,
    plan: InterviewPlan,
    section_name: str,
    llm: LLMProvider,
    *,
    avoid: Iterable[str] = (),
) -> list[Question]:
    """Write the section's questions and add them to `plan`. Returns the new questions.

    `avoid`: questions asked in earlier sessions (from storage), newest first, so they
    aren't repeated.
    """
    section = next((s for s in plan.sections if s.name == section_name), None)
    if section is None:
        raise PlanningError(f"The plan has no section called {section_name!r}")

    taken = [q.text for q in plan.questions]
    avoid_list = [*dict.fromkeys([*taken, *avoid])][:MAX_AVOID]
    prompt = load_prompt("generate_questions_input").format(
        level=setup.level.value,
        level_description=LEVEL_DESCRIPTION[setup.level],
        topic=setup.topic,
        section=section.name,
        purpose=section_purpose(plan, section.name),
        focus=_focus(setup),
        dimensions=", ".join(d.value for d in section.dimensions),
        count=pool_size(section),
        difficulties=", ".join(str(d) for d in difficulty_spread(section)),
        profile=_as_json(setup.profile),
        job=_as_json(setup.job),
        avoid="\n".join(f"- {text}" for text in avoid_list) or "(none)",
        guide=_guide(setup.topic),
    )
    try:
        draft = await llm.generate_json(
            system=load_prompt("generate_questions"),
            prompt=prompt,
            schema=QuestionsDraft,
            temperature=TEMPERATURE,
        )
    except LLMError as exc:
        raise PlanningError(f"Could not prepare the {section.name} questions: {exc}") from exc

    questions = questions_from_draft(draft, section, avoid=avoid_list)
    if not questions:
        raise PlanningError(f"The model gave no usable {section.name} questions. Try again.")
    for question in questions:
        plan.add_question(question)
    logger.debug("planned section=%s questions=%d", section.name, len(questions))
    return questions


NO_FOCUS = "(none: the interview covers everything)"


def _focus(setup: InterviewSetup) -> str:
    if setup.skills is None:
        return NO_FOCUS
    return (
        f"only {skill_names(setup.skills)}. The candidate chose to be judged on nothing else, "
        "so the question, its rubric and its key points must be about this alone."
    )


def _as_json(model: BaseModel | None) -> str:
    if model is None:
        return "(none)"
    return json.dumps(model.model_dump(mode="json", exclude_none=True), ensure_ascii=False)


# --- clean-up ------------------------------------------------------------------------


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


NO_GUIDE = "(none: this topic isn't one of the tuned topics)"


def _guide(topic: str) -> str:
    tuned = find_topic(topic)
    return tuned.guide if tuned else NO_GUIDE


def questions_from_draft(
    draft: QuestionsDraft, section: PlanSection, *, avoid: Iterable[str] = ()
) -> list[Question]:
    """Strict questions from the draft. Drafts without a full rubric or key points are skipped."""
    seen = {_norm(text) for text in avoid}
    allowed = list(section.dimensions)
    spread = difficulty_spread(section)
    questions: list[Question] = []

    for draft_q in draft.questions:
        if len(questions) >= pool_size(section):
            break
        text = " ".join(draft_q.text.split())
        if not text or _norm(text) in seen:
            continue
        rubric = draft_q.rubric
        anchors = [" ".join(a.split()) for a in (rubric.weak, rubric.solid, rubric.excellent)]
        if not all(anchors):
            continue
        key_points = _key_points(draft_q.key_points)
        if not key_points:
            continue

        dims = [d for d in _dimensions(draft_q.dimensions) if d in allowed] or allowed
        difficulty = draft_q.difficulty
        if not 1 <= difficulty <= 5:
            difficulty = spread[len(questions) % len(spread)]

        seen.add(_norm(text))
        questions.append(
            Question(
                id=new_id(),
                text=text,
                section=section.name,
                difficulty=difficulty,
                dimensions=list(dict.fromkeys(dims)),
                rubric=Rubric(weak=anchors[0], solid=anchors[1], excellent=anchors[2]),
                key_points=key_points,
            )
        )
    return questions


def _dimensions(values: list[str]) -> list[Dimension]:
    result = []
    for value in values:
        try:
            result.append(Dimension(value.strip().lower()))
        except ValueError:
            continue
    return result


def _key_points(drafts: list[KeyPointDraft]) -> list[KeyPoint]:
    points: list[KeyPoint] = []
    seen: set[str] = set()
    for draft in drafts:
        text = " ".join(draft.text.split())
        if text and _norm(text) not in seen:
            seen.add(_norm(text))
            points.append(KeyPoint(id=f"k{len(points) + 1}", text=text, core=draft.core))
        if len(points) == MAX_KEY_POINTS:
            break
    if points and not any(p.core for p in points):
        points[0] = points[0].model_copy(update={"core": True})
    return points
