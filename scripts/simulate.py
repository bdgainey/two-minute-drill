"""Compare clock rules under modeled knowledge and pace; no player telemetry is used."""

import argparse
import json
from collections import Counter
from random import Random
from statistics import mean

from drill.knowledge import current_version, load_knowledge
from drill.scoring import DEFAULT_RULES, hail_available, score

MODELS = {
    "casual": {"accuracy": 0.59, "rarity": 0.55, "seconds": 7.3, "hail_attempt": 0.002},
    "regular": {"accuracy": 0.78, "rarity": 1.08, "seconds": 5.4, "hail_attempt": 0.006},
    "expert": {"accuracy": 0.93, "rarity": 2.0, "seconds": 4.0, "hail_attempt": 0.025},
}
DIFFICULTY = {"easy": 0.065, "medium": -0.055, "hard": -0.16}
FAMILY = {
    "college_team": -0.10,
    "team_position_era": -0.05,
    "season_threshold": 0.02,
    "td_from_qb": 0.06,
    "team_position": 0.06,
}


def drive(corpus, seq, rng, model, rules):
    clock = rules["seconds"]
    ball, correct, wrong, longest, hail = 25, 0, 0, 0, False
    used = set()
    for question in seq:
        q = corpus.questions[question]
        difficulty = DIFFICULTY[q["difficulty"]] + FAMILY.get(q["template"], 0)
        clock -= max(1, rng.gauss(model["seconds"] - difficulty * 3, 1.7))
        if clock <= 0:
            break
        ranks = corpus.rarity[question]
        ranked = sorted(ranks, key=ranks.get)
        if rng.random() < model["accuracy"] + difficulty:
            target = rng.betavariate(model["rarity"], 3.7)
            position = round(target * (len(ranked) - 1))
            pid = next((p for p in ranked[position:] if p not in used), None)
            if (
                len(ranks) >= rules["hailMinAnswers"]
                and hail_available(rules, correct, ball)
                and rng.random() < model["hail_attempt"]
            ):
                pid = next(
                    (
                        p
                        for p in reversed(ranked)
                        if p not in used
                        and ranks[p] >= rules["hailFrom"]
                        and corpus.players[p]["prominence"] >= rules["hailMinProminence"]
                    ),
                    pid,
                )
            play, _ = score(rules, corpus, question, pid, ball, correct)
            if play["correct"]:
                correct += 1
                used.add(pid)
                ball = play["ballOn"]
                longest = max(longest, play["play"]["yards"])
                hail = play["rarity"] == "hail_mary"
                if ball == 100:
                    break
        else:
            wrong += 1
        clock -= rules["runoff"]
        if clock <= 0:
            break
    return (ball - 25, correct, wrong, longest, hail, max(0, clock))


def simulate(corpus, sequences, model, rules):
    rng = Random(340)
    results = [drive(corpus, seq, rng, model, rules) for seq in sequences]
    wins = [r for r in results if r[0] == 75]
    average = lambda numbers: round(mean(numbers), 2)  # noqa: E731
    return {
        "drives": len(results),
        "win_percent": round(100 * len(wins) / len(results), 2),
        "average_yards": average(r[0] for r in results),
        "yards_per_correct": round(sum(r[0] for r in results) / max(1, sum(r[1] for r in results)), 2),
        "correct_to_win": dict(sorted(Counter(r[1] for r in wins).items())),
        "average_correct_to_win": average(r[1] for r in wins) if wins else None,
        "average_incorrect": average(r[2] for r in results),
        "hail_marys": sum(r[4] for r in results),
        "average_seconds_left_on_wins": average(r[5] for r in wins) if wins else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drives", type=int, default=5000)
    args = parser.parse_args()
    corpus = load_knowledge(current_version())
    sequences = [corpus.sequence(f"balance-{index % 240}") for index in range(args.drives)]
    output = {
        str(runoff): {
            name: simulate(corpus, sequences, model, DEFAULT_RULES | {"runoff": runoff})
            for name, model in MODELS.items()
        }
        for runoff in (5, 8, 10)
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
