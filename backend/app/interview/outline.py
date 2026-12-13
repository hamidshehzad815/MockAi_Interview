"""The interview outline: a fixed template in code, so every interview has a reliable shape.

The LLM only writes the questions for each section (see planner.py).

- Everything (the default): a warm-up, then a mix of sections.
- Only some skills: every question tests (and is judged on) just those. There is no
  warm-up; the first question is an easier one about the chosen skills.
"""

from app.interview.errors import InvalidSkills
from app.models import Dimension, InterviewPlan, InterviewSetup, Level, PlanSection
from app.models.common import DIMENSION_LABELS
from app.topics import find_topic

WARM_UP = "warm-up"
OPENING = "opening"  # the first question when only some skills are chosen
CORE = "core skills"
EXPERIENCE = "experience"
BEHAVIORAL = "behavioral"
MOTIVATION = "motivation"

# What each section is for (given to the LLM when it writes the questions).
SECTION_PURPOSE = {
    WARM_UP: (
        "An easy opening question to settle in, such as the candidate's background and "
        "why this role or topic interests them."
    ),
    CORE: "The main skills of the topic or role: concepts, how things work, and solving problems.",
    EXPERIENCE: (
        "The candidate's own work from their resume: ask about one specific project, job or "
        "claim, and how and why they did it."
    ),
    BEHAVIORAL: (
        "Past situations: teamwork, conflict, mistakes, pressure, ownership. Expect a story "
        "(situation, task, action, result)."
    ),
    MOTIVATION: (
        "Why this kind of role, what the candidate wants to learn, and where they're heading."
    ),
}

# Target difficulty (1–5) of the main sections for each level. The warm-up is always 1.
LEVEL_DIFFICULTY = {Level.BEGINNER: 2, Level.INTERMEDIATE: 3, Level.ADVANCED: 4}

K, PS, C, B, COL, M = (
    Dimension.KNOWLEDGE,
    Dimension.PROBLEM_SOLVING,
    Dimension.COMMUNICATION,
    Dimension.BEHAVIORAL,
    Dimension.COLLABORATION,
    Dimension.MOTIVATION,
)


def is_behavioral_topic(topic: str) -> bool:
    folded = topic.casefold()
    if "behavioral" in folded or "behavioural" in folded:
        return True
    tuned = find_topic(topic)
    return tuned is not None and tuned.slug == "general_behavioral"


# What the questions of each section can test.
TESTS = {
    CORE: [K, PS, C],
    EXPERIENCE: [K, C],
    BEHAVIORAL: [B, COL, C],
    MOTIVATION: [M, C],
}
# Questions per kind when only some skills are chosen (the first includes the opening).
FOCUSED_COUNTS = {
    (CORE,): [6],
    (BEHAVIORAL,): [5],
    (MOTIVATION,): [3],
    (CORE, BEHAVIORAL): [4, 2],
    (CORE, MOTIVATION): [4, 2],
    (BEHAVIORAL, MOTIVATION): [4, 2],
    (CORE, BEHAVIORAL, MOTIVATION): [3, 2, 1],
}


def available_skills(topic: str) -> list[Dimension]:
    """The skills an interview on this topic can test. A behavioral topic has no subject
    knowledge or problems to solve."""
    return [C, B, COL, M] if is_behavioral_topic(topic) else [K, PS, C, B, COL, M]


def build_outline(setup: InterviewSetup) -> InterviewPlan:
    """Raises `InvalidSkills` if a chosen skill can't be tested with the topic."""
    if setup.skills is not None:
        return _focused_outline(setup, set(setup.skills))
    target = LEVEL_DIFFICULTY[setup.level]

    def section(name: str, dims: list[Dimension], count: int, difficulty: int) -> PlanSection:
        return PlanSection(name=name, dimensions=dims, difficulty=difficulty, question_count=count)

    sections = [section(WARM_UP, [C, M], 1, 1)]
    if is_behavioral_topic(setup.topic):
        sections += [
            section(BEHAVIORAL, [B, COL, C], 4, target),
            section(MOTIVATION, [M, C], 1, target),
        ]
    else:
        sections.append(section(CORE, [K, PS, C], 4, target))
        if setup.resume_markdown or setup.profile:
            sections.append(section(EXPERIENCE, [K, C], 1, target))
        sections.append(section(BEHAVIORAL, [B, COL, C], 2, target))
    return InterviewPlan(sections=sections)


def _focused_outline(setup: InterviewSetup, skills: set[Dimension]) -> InterviewPlan:
    missing = skills - set(available_skills(setup.topic))
    if missing:
        names = " and ".join(DIMENSION_LABELS[d] for d in Dimension if d in missing)
        raise InvalidSkills(
            f"{names} can't be tested with a behavioral topic. Choose other skills."
        )

    if skills == {C}:  # any question shows how someone communicates
        kinds = (BEHAVIORAL, MOTIVATION) if is_behavioral_topic(setup.topic) else (CORE, BEHAVIORAL)
    else:
        kinds = tuple(
            kind
            for kind, needs in ((CORE, {K, PS}), (BEHAVIORAL, {B, COL}), (MOTIVATION, {M}))
            if skills & needs
        )
    counts = dict(zip(kinds, FOCUSED_COUNTS[kinds], strict=True))
    target = LEVEL_DIFFICULTY[setup.level]

    def section(name: str, kind: str, count: int, difficulty: int) -> PlanSection:
        dims = [d for d in TESTS[kind] if d in skills]
        return PlanSection(name=name, dimensions=dims, difficulty=difficulty, question_count=count)

    # One question is ready much sooner than a whole section, so the interview starts fast.
    sections = [section(OPENING, kinds[0], 1, max(1, target - 1))]
    counts[kinds[0]] -= 1
    for kind, count in counts.items():
        sections.append(section(kind, kind, count, target))
        about_resume = setup.resume_markdown or setup.profile
        if kind == CORE and about_resume and (K in skills or skills == {C}):
            sections.append(section(EXPERIENCE, EXPERIENCE, 1, target))
    return InterviewPlan(sections=sections)


def section_purpose(plan: InterviewPlan, name: str) -> str:
    """What the section's questions are for, as told to the LLM."""
    if name == OPENING:  # always the same kind as the section after it
        return "The first question, an easier one to settle in. " + SECTION_PURPOSE.get(
            plan.sections[1].name if len(plan.sections) > 1 else CORE, ""
        )
    return SECTION_PURPOSE.get(name, name)


def skill_names(skills: list[Dimension]) -> str:
    """For a sentence, e.g. "problem solving, motivation and fit" (a plain list, because
    some names have an "and" in them)."""
    return ", ".join(DIMENSION_LABELS[d].lower() for d in Dimension if d in skills)
