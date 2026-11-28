"""The hand-scored set and the scorer consistency check (fake LLM, no network)."""

import json
from pathlib import Path
from typing import Any

import pytest
from llm_script import ScriptedLLM

from app.evals import check
from app.evals.check import Comparison, compare, format_report, summarize
from app.evals.hand_scored import DEFAULT_DIR, load_sets, to_thread
from app.llm import LLMUnavailable
from app.scoring.scorer import DimensionDraft, KeyPointCheck, ScoreDraft
from app.topics import TUNED_TOPICS


def test_every_tuned_topic_has_a_valid_set() -> None:
    sets = load_sets()
    assert set(sets) == {t.slug for t in TUNED_TOPICS}
    for topic_set in sets.values():
        answers = [a for q in topic_set.questions for a in q.answers]
        assert len(answers) >= 10
        assert all(not a.reviewed for a in answers)  # drafts until a person confirms them
        assert any(a.follow_ups for a in answers)  # the "prompted" rule is exercised
        for item in topic_set.questions:
            for answer in item.answers:
                thread = to_thread(item, answer)
                assert thread.answer is not None
                assert len(thread.follow_ups) == len(answer.follow_ups)


def test_expected_scores_follow_the_cap_rule() -> None:
    """A 5 needs every core key point given without a follow-up (drafts must follow the
    same rule as the scorer, or they could never agree)."""
    for topic_set in load_sets().values():
        for item in topic_set.questions:
            for answer in item.answers:
                if answer.follow_ups:
                    assert max(answer.expected.values()) <= 4, answer.id


def scorer_answer(scores: dict[str, int]) -> Any:
    """Gives every asked dimension the score in `scores` (default 3), quoting the answer."""

    def answer(call: Any) -> ScoreDraft:
        prompt = call.prompt
        ids = [line[2:].split(":")[0] for line in prompt.splitlines() if line.startswith("- k")]
        dims = prompt.split("Dimensions to score: ")[1].split("\n")[0].split(", ")
        quote = prompt.split("Candidate: ")[1].split("\n")[0][:40]
        return ScoreDraft(
            key_points=[KeyPointCheck(key_point_id=i, status="unprompted") for i in ids],
            dimensions=[
                DimensionDraft(dimension=d, evidence=[quote], reason="r", score=scores.get(d, 3))
                for d in dims
            ],
            better_answer="b",
        )

    return answer


@pytest.mark.anyio
async def test_compare_and_summarize() -> None:
    sets = {"data_analyst": load_sets()["data_analyst"]}
    llm = ScriptedLLM(ScoreDraft=scorer_answer({"knowledge": 4, "communication": 4}))
    results = await compare(sets, llm, repeat=2)
    by_id = {(r.answer_id, r.dimension): r for r in results}
    assert by_id[("da-03", "knowledge")].got == [4, 4]  # expected 4
    assert by_id[("da-01", "knowledge")].expected == 1

    summary = summarize(results)
    assert summary.compared == len(results) and summary.failed == 0
    assert summary.stable == 1.0  # the fake scorer always agrees with itself
    assert 0 < summary.exact < 1
    assert summary.by_dimension["knowledge"]["count"] == 7
    text = format_report(results, summary)
    assert "da-01" in text and "off by 2+" in text and "stable across repeats: 100%" in text


@pytest.mark.anyio
async def test_unscored_answers_are_counted_as_failed() -> None:
    sets = {"data_analyst": load_sets()["data_analyst"]}
    results = await compare(sets, ScriptedLLM(ScoreDraft=LLMUnavailable("busy")))
    summary = summarize(results)
    assert summary.compared == 0 and summary.failed == len(results)
    assert "not scored" in format_report(results, summary)


def test_summary_numbers() -> None:
    results = [
        Comparison("t", "a1", "knowledge", 3, [3]),
        Comparison("t", "a2", "knowledge", 3, [4]),
        Comparison("t", "a3", "knowledge", 2, [5]),
        Comparison("t", "a4", "knowledge", 4, []),
    ]
    summary = summarize(results)
    assert (summary.compared, summary.failed) == (3, 1)
    assert summary.exact == 0.33 and summary.within_one == 0.67
    assert summary.bias == 1.33 and summary.mean_abs_diff == 1.33
    assert summary.stable is None


def test_main_runs_one_topic_and_writes_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    llm = ScriptedLLM(ScoreDraft=scorer_answer({}))
    monkeypatch.setattr(check, "get_provider", lambda settings: llm)
    out = tmp_path / "result.json"
    assert check.main(["--topic", "general_behavioral", "--json", str(out)]) == 0
    assert "gb-01" in capsys.readouterr().out
    payload = json.loads(out.read_text())
    assert payload["summary"]["compared"] == 24  # 4×3 + 3×2 + 3×2 dimensions


def test_main_without_files(tmp_path: Path) -> None:
    assert check.main(["--dir", str(tmp_path)]) == 1


def test_default_folder_is_in_the_repo() -> None:
    assert DEFAULT_DIR.is_dir()
