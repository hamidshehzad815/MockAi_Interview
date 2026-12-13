"""The report as Markdown, to read or save before (and besides) the report screen."""

from app.models import Comparison, Report

LESS_TESTED = (
    "This topic isn't one of the tuned topics yet, so its questions and scores are less tested."
)
_COMPARED = {
    Comparison.BELOW: "below your chosen level",
    Comparison.AT: "at your chosen level",
    Comparison.ABOVE: "above your chosen level",
}


def render_markdown(report: Report) -> str:
    level = report.level.value
    out = [f"# Interview report: {report.topic} ({level})", ""]
    out += [f"_{report.created_at:%Y-%m-%d %H:%M} UTC_", ""]
    if report.judged_on:
        out += [f"Judged only on: {', '.join(report.judged_on)}", ""]
    notes = list(report.notes)
    if not report.topic_tuned:
        notes.append(LESS_TESTED)
    for note in notes:
        out.append(f"> {note}")
    if notes:
        out.append("")

    if report.overall_score is not None:
        out += [
            f"**Overall score: {report.overall_score} / 100** "
            f"({_based_on(report.overall_answers)})",
            "",
        ]
    if report.summary:
        out += ["## Summary", "", report.summary, ""]
    if report.top_three:
        out += ["## Top 3 things to work on", ""]
        out += [f"{n}. {item}" for n, item in enumerate(report.top_three, start=1)]
        out.append("")

    if report.dimensions:
        out += ["## How you did", ""]
        for d in report.dimensions:
            basis = _based_on(d.question_count)
            if d.limited_evidence:
                basis += ", limited evidence"
            out += [f"### {d.label}: {d.score:.1f} / 5 ({d.band.label})", "", f"_{basis}_", ""]
            for e in d.evidence:
                out.append(f"- **{e.score} / 5 ({e.band.label})** on: {e.question}")
                out += [f"  > {q}" for q in e.quotes]
                out.append(f"  {e.reason}")
            out.append("")

    if report.areas:
        out += ["## Level by area", ""]
        for a in report.areas:
            out.append(f"- **{a.area}:** {a.level.value} ({_COMPARED[a.compared]}). {a.reason}")
        out.append("")

    if report.contradictions:
        out += ["## Consistency", ""]
        for c in report.contradictions:
            where = "your resume" if c.from_resume else "another answer"
            out.append(f'- You said "{c.first_quote}", but {where} says "{c.second_quote}".')
            out.append(f"  {c.note}")
        out.append("")

    if report.recurring_gaps or report.communication_habits:
        out += ["## Patterns", ""]
        out += [f"- {g.gap} ({len(g.thread_ids)} answers)" for g in report.recurring_gaps]
        out += [f"- {h}" for h in report.communication_habits]
        out.append("")

    if report.questions:
        out += ["## Question by question", ""]
        for n, q in enumerate(report.questions, start=1):
            out += [f"### {n}. {q.question}", ""]
            facts = [q.section, f"difficulty {q.difficulty}"]
            if q.follow_up_count:
                facts.append(f"{q.follow_up_count} follow-up{'s' if q.follow_up_count > 1 else ''}")
            if q.answer_seconds is not None:
                facts.append(_duration(q.answer_seconds))
            if not q.counts_toward_bands:
                facts.append("not counted in the scores")
            out += [f"_{' · '.join(facts)}_", ""]
            if not q.scored:
                out += ["This answer couldn't be scored.", ""]
                continue
            out += [f"**Score: {q.score} / 5**", ""]
            out.append(" · ".join(f"{b.label}: {b.score} / 5 ({b.band.label})" for b in q.bands))
            out.append("")
            out += _list("What was good", q.strengths)
            out += _list("What was missing", q.gaps)
            if q.prompted_note:
                out += [q.prompted_note, ""]
            out += _list("Key points not covered", q.missing)
            if q.better_answer:
                out += ["**A stronger answer:**", "", f"> {q.better_answer}", ""]

    out += _list("Confidence tips", report.confidence_tips, heading="##")
    if report.your_questions:
        out += ["## Your questions", "", report.your_questions, ""]
    return "\n".join(out).rstrip() + "\n"


def _list(title: str, items: list[str], heading: str = "") -> list[str]:
    if not items:
        return []
    head = f"{heading} {title}" if heading else f"**{title}:**"
    return [head, "", *(f"- {i}" for i in items), ""]


def _based_on(answers: int) -> str:
    return f"based on {answers} answer{'' if answers == 1 else 's'}"


def _duration(seconds: float) -> str:
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes} min {rest} s" if minutes else f"{rest} s"
