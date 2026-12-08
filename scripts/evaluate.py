"""Compare canonical exact matching with the production resolver on labeled inputs."""

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median
from time import perf_counter_ns

from drill.knowledge import current_version, load_knowledge
from drill.resolver import Match


def rate(numerator, denominator):
    return round(numerator / denominator, 4) if denominator else 0


def percentile(values, percent):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int((len(ordered) - 1) * percent))]


def evaluate(examples, engine, corpus):
    outcomes = Counter()
    by_category = defaultdict(Counter)
    times = []
    failures = []
    # Warm the process and collect latency independently of metrics serialization.
    for row in examples:
        engine(row["input"])
    for _ in range(50):
        for row in examples:
            start = perf_counter_ns()
            engine(row["input"])
            times.append((perf_counter_ns() - start) / 1000)
    for row in examples:
        expected = row["expected"]
        has_id = expected not in {"reject", "partial", "ambiguous"}
        result = engine(row["input"])
        resolved = result.ids[0] if result.status == "matched" else None
        real_id = resolved == expected if has_id else False
        if row["question"]:
            expected_eligible = expected in corpus.rarity[row["question"]]
            eligible = resolved in corpus.rarity[row["question"]]
            outcomes["eligibility_total"] += 1
            outcomes["eligibility_correct"] += int(eligible == expected_eligible)
        passed = (
            real_id
            if has_id
            else result.status == "ambiguous"
            if expected == "ambiguous"
            else result.status == "incomplete"
            if expected == "partial"
            else result.status in {"unknown", "incomplete"}
        )
        outcomes["correct"] += int(passed)
        outcomes["tp"] += int(real_id)
        outcomes["fp"] += int(bool(resolved) and not real_id)
        outcomes["fn"] += int(has_id and not real_id)
        outcomes["negatives"] += int(not has_id)
        outcomes["false_accepts"] += int(not has_id and bool(resolved))
        outcomes["ambiguities"] += int(expected == "ambiguous")
        outcomes["shown_choices"] += int(result.status == "ambiguous")
        outcomes["ambiguity_tp"] += int(expected == "ambiguous" and result.status == "ambiguous")
        by_category[row["category"]].update(total=1, correct=int(passed))
        if not passed:
            failures.append(
                {"input": row["input"], "expected": expected, "status": result.status, "ids": result.ids}
            )

    return {
        "accuracy": rate(outcomes["correct"], len(examples)),
        "precision": rate(outcomes["tp"], outcomes["tp"] + outcomes["fp"]),
        "recall": rate(outcomes["tp"], outcomes["tp"] + outcomes["fn"]),
        "f1": rate(2 * outcomes["tp"], 2 * outcomes["tp"] + outcomes["fp"] + outcomes["fn"]),
        "false_positive_rate": rate(outcomes["false_accepts"], outcomes["negatives"]),
        "false_negative_rate": rate(outcomes["fn"], outcomes["tp"] + outcomes["fn"]),
        "ambiguity_precision": rate(outcomes["ambiguity_tp"], outcomes["shown_choices"]),
        "ambiguity_recall": rate(outcomes["ambiguity_tp"], outcomes["ambiguities"]),
        "eligibility_cases_correct": outcomes["eligibility_correct"],
        "eligibility_cases": outcomes["eligibility_total"],
        "latency_us": {
            "mean": round(mean(times), 2),
            "median": round(median(times), 2),
            "p95": round(percentile(times, 0.95), 2),
            "p99": round(percentile(times, 0.99), 2),
        },
        "categories": by_category,
        "failures": failures,
    }


def main():
    corpus = load_knowledge(current_version())
    exact = defaultdict(set)
    for pid, player in corpus.players.items():
        exact[" ".join(player["name"].casefold().split())].add(pid)

    def baseline(value):
        ids = tuple(sorted(exact.get(" ".join(value.casefold().split()), ())))
        return Match("matched" if len(ids) == 1 else "ambiguous" if ids else "unknown", ids)

    report = {}
    directory = Path(__file__).resolve().parent.parent / "evaluation"
    for split in ("development", "heldout"):
        with (directory / f"{split}.tsv").open() as stream:
            examples = list(csv.DictReader(stream, delimiter="\t"))
        for row in examples:
            expected = row["expected"]
            if expected not in {"reject", "partial", "ambiguous"} and expected not in corpus.players:
                raise ValueError(f"Unknown label {expected!r} for {row['input']!r}")
        report[split] = {
            "cases": len(examples),
            "baseline": evaluate(examples, baseline, corpus),
            "production": evaluate(examples, corpus.resolver.resolve, corpus),
        }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
