"""Compare the scorer with the hand-scored set: `uv run python -m app.evals.check`.

Scores every answer with the real scorer (uses the configured LLM and your quota) and
prints how often it agrees with the expected scores:
- exact: the same band
- within one: at most one band apart
- bias: on average, is the scorer harsher (−) or kinder (+) than people?
- stable: with `--repeat 2` or more, how often repeated scoring gives the same score

Options: `--topic backend_developer` (one file), `--repeat N`, `--runs N` (median of
N runs per score, like the app's option), `--reviewed-only`, `--json out.json`.
"""

import argparse
import asyncio
import json
import statistics
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from app.core.user_settings import effective_settings
from app.evals.hand_scored import DEFAULT_DIR, TopicSet, load_sets, to_thread
from app.llm import LLMError, LLMProvider, get_provider
from app.scoring import ScoringError, score_thread


@dataclass
class Comparison:
    topic: str
    answer_id: str
    dimension: str
    expected: int
    got: list[int]  # one score per repeat (empty: couldn't be scored)

    @property
    def scored(self) -> bool:
        return bool(self.got)

    @property
    def first(self) -> int | None:
        return self.got[0] if self.got else None


@dataclass
class Summary:
    compared: int = 0
    failed: int = 0
    exact: float = 0.0
    within_one: float = 0.0
    bias: float = 0.0
    mean_abs_diff: float = 0.0
    stable: float | None = None  # share of repeated scores that were all the same
    by_dimension: dict[str, dict[str, float]] = field(default_factory=dict)


async def compare(
    sets: dict[str, TopicSet],
    llm: LLMProvider,
    *,
    repeat: int = 1,
    runs: int = 1,
    reviewed_only: bool = False,
) -> list[Comparison]:
    results: list[Comparison] = []
    for name, topic_set in sets.items():
        for item in topic_set.questions:
            for answer in item.answers:
                if reviewed_only and not answer.reviewed:
                    continue
                scores: dict[str, list[int]] = {d: [] for d in answer.expected}
                for _ in range(repeat):
                    try:
                        score = await score_thread(
                            to_thread(item, answer), item.level, llm, runs=runs
                        )
                    except ScoringError:
                        continue
                    for dimension in answer.expected:
                        result = score.score_for(dimension)
                        if result is not None:
                            scores[dimension].append(result.score)
                for dimension, expected in answer.expected.items():
                    results.append(
                        Comparison(name, answer.id, dimension, expected, scores[dimension])
                    )
    return results


def summarize(results: list[Comparison]) -> Summary:
    scored = [r for r in results if r.scored]
    summary = Summary(compared=len(scored), failed=len(results) - len(scored))
    if not scored:
        return summary
    diffs = [r.first - r.expected for r in scored]  # type: ignore[operator]
    summary.exact = _share(d == 0 for d in diffs)
    summary.within_one = _share(abs(d) <= 1 for d in diffs)
    summary.bias = round(statistics.mean(diffs), 2)
    summary.mean_abs_diff = round(statistics.mean(abs(d) for d in diffs), 2)
    repeated = [r for r in scored if len(r.got) > 1]
    if repeated:
        summary.stable = _share(len(set(r.got)) == 1 for r in repeated)
    for dimension in sorted({r.dimension for r in scored}):
        dim_diffs = [r.first - r.expected for r in scored if r.dimension == dimension]  # type: ignore[operator]
        summary.by_dimension[dimension] = {
            "count": len(dim_diffs),
            "exact": _share(d == 0 for d in dim_diffs),
            "within_one": _share(abs(d) <= 1 for d in dim_diffs),
            "bias": round(statistics.mean(dim_diffs), 2),
        }
    return summary


def _share(flags: object) -> float:
    values = list(flags)  # type: ignore[call-overload]
    return round(sum(values) / len(values), 2) if values else 0.0


def format_report(results: list[Comparison], summary: Summary) -> str:
    lines = [f"{'answer':<12} {'dimension':<16} expected  got"]
    for r in results:
        got = ", ".join(map(str, r.got)) if r.got else "not scored"
        flag = "" if not r.scored or abs(r.first - r.expected) <= 1 else "  <-- off by 2+"  # type: ignore[operator]
        lines.append(f"{r.answer_id:<12} {r.dimension:<16} {r.expected:>8}  {got}{flag}")
    lines += [
        "",
        f"compared: {summary.compared}  not scored: {summary.failed}",
        f"exact: {summary.exact:.0%}  within one band: {summary.within_one:.0%}  "
        f"bias: {summary.bias:+.2f}  mean difference: {summary.mean_abs_diff:.2f}",
    ]
    if summary.stable is not None:
        lines.append(f"stable across repeats: {summary.stable:.0%}")
    for dimension, stats in summary.by_dimension.items():
        lines.append(
            f"  {dimension:<16} n={int(stats['count']):<3} exact {stats['exact']:.0%}  "
            f"within one {stats['within_one']:.0%}  bias {stats['bias']:+.2f}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--topic", help="one file name, e.g. backend_developer")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--reviewed-only", action="store_true")
    parser.add_argument("--json", type=Path, help="also write the results as JSON")
    args = parser.parse_args(argv)

    sets = load_sets(args.dir)
    if args.topic:
        sets = {k: v for k, v in sets.items() if k == args.topic}
    if not sets:
        print("No hand-scored files found.", file=sys.stderr)
        return 1
    try:
        llm = get_provider(effective_settings())
        results = asyncio.run(
            compare(
                sets,
                llm,
                repeat=max(1, args.repeat),
                runs=args.runs,
                reviewed_only=args.reviewed_only,
            )
        )
    except LLMError as exc:
        print(f"LLM problem: {exc}", file=sys.stderr)
        return 1
    summary = summarize(results)
    print(format_report(results, summary))
    if args.json:
        payload = {"summary": asdict(summary), "results": [asdict(r) for r in results]}
        args.json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
