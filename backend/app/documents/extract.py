"""Ask the LLM for a structured profile / job requirements from REDACTED Markdown.

The LLM fills small, loose "draft" schemas (no ids, no strict limits, which some providers
reject). The code then cleans them up into the strict stored models.
"""

import re

from pydantic import BaseModel

from app.llm import LLMProvider
from app.models import (
    CandidateProfile,
    Education,
    ExperienceEntry,
    JobRequirements,
    Project,
)
from app.prompts import load_prompt, wrap_document

TEMPERATURE = 0.1  # facts, not creativity
MAX_ITEMS = 40
MAX_HIGHLIGHTS = 8

# --- what the LLM fills in --------------------------------------------------------


class ExperienceDraft(BaseModel):
    title: str = ""
    company: str | None = None
    start: str | None = None
    end: str | None = None
    highlights: list[str] = []


class ProjectDraft(BaseModel):
    name: str = ""
    description: str | None = None
    skills: list[str] = []


class EducationDraft(BaseModel):
    degree: str = ""
    school: str | None = None
    year: str | None = None


class ProfileDraft(BaseModel):
    summary: str | None = None
    skills: list[str] = []
    experience: list[ExperienceDraft] = []
    projects: list[ProjectDraft] = []
    education: list[EducationDraft] = []
    years_of_experience: float | None = None


class JobDraft(BaseModel):
    title: str | None = None
    must_have: list[str] = []
    nice_to_have: list[str] = []
    responsibilities: list[str] = []
    seniority: str | None = None


# --- calls -------------------------------------------------------------------------


async def extract_profile(llm: LLMProvider, redacted_resume: str) -> CandidateProfile:
    draft = await llm.generate_json(
        system=load_prompt("extract_profile"),
        prompt=wrap_document(redacted_resume),
        schema=ProfileDraft,
        temperature=TEMPERATURE,
    )
    return profile_from_draft(draft)


async def extract_job(llm: LLMProvider, redacted_posting: str) -> JobRequirements:
    draft = await llm.generate_json(
        system=load_prompt("extract_job"),
        prompt=wrap_document(redacted_posting),
        schema=JobDraft,
        temperature=TEMPERATURE,
    )
    return job_from_draft(draft)


# --- clean-up ------------------------------------------------------------------------

_LABEL = re.compile(r"\[(?:NAME|EMAIL|PHONE|LINK|ADDRESS)\]")


def _text(value: str | None) -> str | None:
    """Trimmed text, or None if empty or only a redaction label."""
    if value is None:
        return None
    value = " ".join(value.split())
    if not _LABEL.sub("", value).strip(" ,.-|"):
        return None
    return value


def _texts(values: list[str], limit: int = MAX_ITEMS) -> list[str]:
    """Trimmed, non-empty, without repeats (any capitalisation), at most `limit`."""
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = _text(value)
        if text and text.casefold() not in seen:
            seen.add(text.casefold())
            result.append(text)
    return result[:limit]


def profile_from_draft(draft: ProfileDraft) -> CandidateProfile:
    years = draft.years_of_experience
    return CandidateProfile(
        summary=_text(draft.summary),
        skills=_texts(draft.skills),
        experience=[
            ExperienceEntry(
                title=title,
                company=_text(e.company),
                start=_text(e.start),
                end=_text(e.end),
                highlights=_texts(e.highlights, MAX_HIGHLIGHTS),
            )
            for e in draft.experience[:MAX_ITEMS]
            if (title := _text(e.title))
        ],
        projects=[
            Project(name=name, description=_text(p.description), skills=_texts(p.skills))
            for p in draft.projects[:MAX_ITEMS]
            if (name := _text(p.name))
        ],
        education=[
            Education(degree=degree, school=_text(e.school), year=_text(e.year))
            for e in draft.education[:MAX_ITEMS]
            if (degree := _text(e.degree))
        ],
        years_of_experience=years if years is not None and 0 <= years <= 60 else None,
    )


def job_from_draft(draft: JobDraft) -> JobRequirements:
    return JobRequirements(
        title=_text(draft.title),
        must_have=_texts(draft.must_have),
        nice_to_have=_texts(draft.nice_to_have),
        responsibilities=_texts(draft.responsibilities),
        seniority=_text(draft.seniority),
    )
