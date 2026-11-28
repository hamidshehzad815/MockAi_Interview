"""Resume / job posting pipeline: convert → redact → extract. Uses FakeProvider (no network)."""

import pytest
from documents_factory import (
    FAKE_ADDRESS,
    FAKE_EMAIL,
    FAKE_LINK,
    FAKE_NAME,
    FAKE_PHONE,
    JOB_TEXT,
    RESUME_TEXT,
    make_docx,
    make_text_pdf,
)
from factories import question_data

from app.documents import DocumentKind, DocumentType, RedactionKind, prepare_document
from app.documents.errors import DocumentEmpty
from app.documents.extract import (
    EducationDraft,
    ExperienceDraft,
    JobDraft,
    ProfileDraft,
    job_from_draft,
    profile_from_draft,
)
from app.llm import LLMInvalidOutput, LLMRateLimited
from app.llm.fake import FakeProvider
from app.models import InterviewSetup, Question, Session
from app.prompts import load_prompt

pytestmark = pytest.mark.anyio

SECRETS = [FAKE_NAME, FAKE_EMAIL, FAKE_PHONE, FAKE_LINK, FAKE_ADDRESS, "Alex", "Testperson"]

PROFILE = ProfileDraft(
    summary="Backend developer with two years of API work.",
    skills=["Python", "FastAPI", "python", " PostgreSQL ", "[LINK]", ""],
    experience=[
        ExperienceDraft(
            title="Backend Developer",
            company="Acme Corp",
            start="2023",
            end="2025",
            highlights=["Built REST APIs in Python and FastAPI used by 20,000 users"],
        ),
        ExperienceDraft(title="  ", company="ghost entry"),  # no title: dropped
    ],
    education=[EducationDraft(degree="BS Computer Science", school="[NAME]", year="2023")],
    years_of_experience=2,
)


# --- the LLM never sees personal details -----------------------------------------


@pytest.mark.parametrize(
    ("data", "filename", "kind"),
    [
        (RESUME_TEXT.encode(), "resume.txt", DocumentKind.TEXT),
        (make_docx(), "resume.docx", DocumentKind.DOCX),
        (make_text_pdf(), "resume.pdf", DocumentKind.PDF),
    ],
)
async def test_resume_is_redacted_before_the_llm_sees_it(
    data: bytes, filename: str, kind: DocumentKind
) -> None:
    llm = FakeProvider(PROFILE)
    doc = await prepare_document(data, filename, DocumentType.RESUME, llm)

    assert doc.kind is kind
    sent = llm.calls[0]
    for secret in SECRETS:
        assert secret not in sent.prompt
        assert secret not in doc.markdown
    assert "Acme Corp" in sent.prompt
    assert sent.prompt.startswith("<document>")
    assert sent.system == load_prompt("extract_profile")
    assert sent.schema_name == "ProfileDraft"
    assert sent.temperature == 0.1
    assert doc.redactions[RedactionKind.EMAIL] == 1


async def test_typed_names_are_removed_too() -> None:
    text = "Resume\nMentored by Sara Example at Acme."
    llm = FakeProvider(PROFILE)
    doc = await prepare_document(
        text.encode(), "r.txt", DocumentType.RESUME, llm, known_names=["Sara Example"]
    )
    assert "Sara" not in llm.calls[0].prompt
    assert "[NAME]" in doc.markdown


# --- results -----------------------------------------------------------------------


async def test_resume_profile_is_cleaned_up() -> None:
    doc = await prepare_document(
        RESUME_TEXT.encode(), "r.txt", DocumentType.RESUME, FakeProvider(PROFILE)
    )
    profile = doc.profile
    assert profile is not None and doc.job is None and doc.extraction_error is None
    assert profile.skills == ["Python", "FastAPI", "PostgreSQL"]  # repeats, labels, blanks gone
    assert [e.title for e in profile.experience] == ["Backend Developer"]
    assert profile.education[0].school is None  # a bare label isn't a school
    assert profile.years_of_experience == 2


async def test_job_posting_gives_requirements_and_keeps_its_title() -> None:
    draft = JobDraft(
        title="Junior Backend Engineer",
        must_have=["Python", "REST APIs", "SQL"],
        nice_to_have=["Docker"],
        responsibilities=["Build and maintain APIs"],
        seniority="junior",
    )
    llm = FakeProvider(draft)
    doc = await prepare_document(JOB_TEXT.encode(), "job.md", DocumentType.JOB_POSTING, llm)

    assert doc.job is not None and doc.profile is None
    assert doc.job.must_have == ["Python", "REST APIs", "SQL"]
    assert "# Junior Backend Engineer" in doc.markdown  # title isn't mistaken for a name
    assert llm.calls[0].system == load_prompt("extract_job")


async def test_without_an_llm_only_local_steps_run() -> None:
    doc = await prepare_document(RESUME_TEXT.encode(), "r.txt", DocumentType.RESUME, None)
    assert doc.profile is None and doc.extraction_error is None
    assert FAKE_EMAIL not in doc.markdown


@pytest.mark.parametrize(
    "error",
    [LLMRateLimited("Gemini rate limit or quota reached."), LLMInvalidOutput("bad output")],
)
async def test_llm_failure_keeps_the_redacted_markdown(error: Exception) -> None:
    doc = await prepare_document(
        RESUME_TEXT.encode(), "r.txt", DocumentType.RESUME, FakeProvider(error)
    )
    assert doc.profile is None
    assert doc.extraction_error == str(error)
    assert "Acme Corp" in doc.markdown


async def test_unusable_file_raises_before_any_llm_call() -> None:
    llm = FakeProvider(PROFILE)
    with pytest.raises(DocumentEmpty):
        await prepare_document(b"   ", "r.txt", DocumentType.RESUME, llm)
    assert llm.calls == []


def test_prepared_document_repr_hides_the_text() -> None:
    import asyncio

    doc = asyncio.run(prepare_document(RESUME_TEXT.encode(), "r.txt", DocumentType.RESUME, None))
    assert "Acme" not in repr(doc)


# --- clean-up of LLM drafts --------------------------------------------------------


def test_drafts_with_silly_values_become_valid_models() -> None:
    profile = profile_from_draft(ProfileDraft(years_of_experience=-3, skills=["  "] * 5))
    assert profile.years_of_experience is None
    assert profile.skills == []
    job = job_from_draft(JobDraft(title="[NAME]", must_have=["x"] * 100))
    assert job.title is None
    assert job.must_have == ["x"]


# --- stored on the setup -----------------------------------------------------------


async def test_results_fit_on_the_setup_and_survive_saving() -> None:
    resume = await prepare_document(
        RESUME_TEXT.encode(), "r.txt", DocumentType.RESUME, FakeProvider(PROFILE)
    )
    job = await prepare_document(
        JOB_TEXT.encode(), "j.md", DocumentType.JOB_POSTING, FakeProvider(JobDraft(title="Junior"))
    )
    setup = InterviewSetup(
        level="beginner",
        topic="backend developer",
        resume_markdown=resume.markdown,
        job_posting_markdown=job.markdown,
        profile=resume.profile,
        job=job.job,
    )
    assert "Acme" not in repr(setup)
    session = Session(setup=setup)
    assert Session.model_validate_json(session.model_dump_json()) == session


def test_sessions_saved_before_profiles_existed_still_load() -> None:
    old = {"level": "beginner", "topic": "backend"}
    assert InterviewSetup.model_validate(old).profile is None
    assert Question(**question_data())  # other models unchanged
