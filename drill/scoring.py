"""Deterministic yardage, with the original play types and bounded gains."""

from rarity import evaluate_play

DEFAULT_RULES = {
    "seconds": 120,
    "runoff": 5,
    "commonBelow": 0.34,
    "rareFrom": 0.80,
    "hailFrom": 0.985,
    "hailMinAnswers": 40,
    "hailMinCorrect": 2,
    "hailMinDistance": 30,
    "hailMinProminence": 1.8,
}


def hail_available(rules, correct, ball):
    return correct >= rules["hailMinCorrect"] and 100 - ball >= rules["hailMinDistance"]


def hail_candidate(rules, corpus, question, player_id, rank):
    return (
        rank >= rules["hailFrom"]
        and len(corpus.rarity[question]) >= rules["hailMinAnswers"]
        and corpus.players[player_id]["prominence"] >= rules["hailMinProminence"]
    )


def score(rules, knowledge, question, pid, ball, correct):
    rarity = knowledge.rarity[question].get(pid)
    if rarity is None:
        return evaluate_play(None, ball), None
    if hail_available(rules, correct, ball) and hail_candidate(rules, knowledge, question, pid, rarity):
        tier, base, top = "hail_mary", 0, 1
    elif rarity >= rules["rareFrom"]:
        tier, base, top = "rare", rules["rareFrom"], 1
    elif rarity >= rules["commonBelow"]:
        tier, base, top = "uncommon", rules["commonBelow"], rules["rareFrom"]
    else:
        tier, base, top = "common", 0, rules["commonBelow"]

    def yards(low, high):
        percentile = (rarity - base) / (top - base)
        return round(low + (high - low) * percentile)

    return evaluate_play(tier, ball, knowledge.players[pid]["name"], draw=yards), rarity
