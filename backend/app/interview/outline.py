"""The interview outline: a fixed template in code, so every interview has a reliable shape.

The LLM only writes the questions for each section (see planner.py).
"""

from app.models import Dimension, InterviewPlan, InterviewSetup, Level, PlanSection
from app.topics import find_topic

WARM_UP = "warm-up"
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


def build_outline(setup: InterviewSetup) -> InterviewPlan:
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
