"""Report smoothed answer frequencies from completed official drives for offline review."""

import argparse
import json
from collections import Counter

from sqlalchemy import select

from app import create_app
from drill.db import games, submissions
from drill.knowledge import load_knowledge

PRIOR_WEIGHT = 40
MIN_SAMPLE = 80


def report(app, question_id):
    service = app.extensions["gameplay"]
    version = service.version
    corpus = load_knowledge(version)
    question = corpus.questions[question_id]
    joined = submissions.join(games, games.c.id == submissions.c.game_id)
    query = (
        select(games.c.guest_id, submissions.c.player_id)
        .select_from(joined)
        .where(
            submissions.c.question_id == question_id,
            games.c.data_version == version,
            games.c.official_day.is_not(None),
            games.c.finished_at.is_not(None),
            submissions.c.result == "correct",
        )
        .order_by(submissions.c.recorded_at, submissions.c.game_id)
    )
    per_guest = {}
    with service.db.engine.connect() as conn:
        for guest, pid in conn.execute(query):
            per_guest.setdefault(guest, pid)
    observed = Counter(per_guest.values())
    total = len(per_guest)
    weights = {pid: 0.2 + (1 - rarity) ** 2 for pid, rarity in corpus.rarity[question_id].items()}
    mass = sum(weights.values())

    def row(pid):
        smoothed = (observed[pid] + PRIOR_WEIGHT * weights[pid] / mass) / (total + PRIOR_WEIGHT)
        return {
            "id": pid,
            "n": observed[pid],
            "initialRarityRank": corpus.rarity[question_id][pid],
            "smoothedShareAmongCorrect": round(smoothed, 6) if total >= MIN_SAMPLE else None,
        }

    return {
        "questionId": question["id"],
        "dataVersion": version,
        "uniqueCorrectGuests": total,
        "minimumGuests": MIN_SAMPLE,
        "priorWeight": PRIOR_WEIGHT,
        "answers": [row(pid) for pid in question["answers"]],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question_id")
    args = parser.parse_args()
    try:
        print(json.dumps(report(create_app(), args.question_id), indent=2))
    except KeyError:
        parser.error("Question ID was not found in the active snapshot.")


if __name__ == "__main__":
    main()
