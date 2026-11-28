"""What was learned from the (redacted) resume and job posting."""

from pydantic import Field

from app.models.common import AppModel, NonEmptyStr


class ExperienceEntry(AppModel):
    title: NonEmptyStr
    company: str | None = None
    start: str | None = None  # as written, e.g. "2023" or "Jan 2023"
    end: str | None = None  # "present" if still there
    highlights: list[NonEmptyStr] = Field(default_factory=list)


class Project(AppModel):
    name: NonEmptyStr
    description: str | None = None
    skills: list[NonEmptyStr] = Field(default_factory=list)


class Education(AppModel):
    degree: NonEmptyStr
    school: str | None = None
    year: str | None = None


class CandidateProfile(AppModel):
    summary: str | None = None
    skills: list[NonEmptyStr] = Field(default_factory=list)
    experience: list[ExperienceEntry] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    years_of_experience: float | None = Field(default=None, ge=0, le=60)


class JobRequirements(AppModel):
    title: str | None = None
    must_have: list[NonEmptyStr] = Field(default_factory=list)
    nice_to_have: list[NonEmptyStr] = Field(default_factory=list)
    responsibilities: list[NonEmptyStr] = Field(default_factory=list)
    seniority: str | None = None  # as the posting says it, e.g. "junior", "3+ years"
