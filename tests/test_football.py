import pytest

from drill.resolver import normalize
from drill.scoring import DEFAULT_RULES, score
from drill.teams import HISTORY, franchise
from rarity import evaluate_play


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  D’Ándre   Swift  ", "dandre swift"),
        ("T.J. Watt", "t j watt"),
        ("Amon–Ra St. Brown", "amon ra st brown"),
        ("Robert Griffin III", "robert griffin iii"),
    ],
)
def test_normalize(raw, expected):
    assert normalize(raw) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Patrick Mahomes", "Patrick Mahomes"),
        ("PATRICK   MAHOMES", "Patrick Mahomes"),
        ("Pat Mahomes", "Patrick Mahomes"),
        ("Patrick Mahoms", "Patrick Mahomes"),
        ("Patrcik Mahomes", "Patrick Mahomes"),
        ("Mahomes", "Patrick Mahomes"),
        ("Hollywood Brown", "Marquise Brown"),
        ("T J Watt", "T.J. Watt"),
        ("TJ Watt", "T.J. Watt"),
        ("Odell Beckham", "Odell Beckham Jr."),
        ("D’Andre Swift", "D'Andre Swift"),
    ],
)
def test_resolution(corpus, value, expected):
    match = corpus.resolver.resolve(value)
    assert match.status == "matched"
    assert corpus.players[match.ids[0]]["name"] == expected


@pytest.mark.parametrize(
    ("value", "kind"),
    [
        ("Steve Smith", "ambiguous"),
        ("Adrian Peterson", "ambiguous"),
        ("Josh Allen", "ambiguous"),
        ("Bob McTouchdown", "unknown"),
        ("Smith", "incomplete"),
        ("W", "incomplete"),
        ("Odell Beckham IV", "unknown"),
    ],
)
def test_uncertain_inputs(corpus, value, kind):
    assert corpus.resolver.resolve(value).status == kind


def test_bank_and_historical_associations(corpus):
    assert len(corpus.questions) >= 2000
    assert sum(q["legacy"] for q in corpus.questions.values()) == 600
    for question in corpus.questions.values():
        ids = question["answers"]
        assert len(ids) >= 8 and len(set(ids)) == len(ids)
        assert set(ids) <= corpus.players.keys()
        assert question["difficulty"] in corpus.pools
    mayfield = corpus.resolver.resolve("Baker Mayfield").ids[0]
    assert mayfield in corpus.rarity["teams-CAR-CLE"]
    assert 2022 in corpus.players[mayfield]["teamSeasons"]["CAR"]
    assert franchise("OAK") == "LV" and franchise("STL") == "LA"
    assert HISTORY["LA"][0][:2] == (1999, 2015)
    kelce = corpus.resolver.resolve("Travis Kelce").ids[0]
    assert kelce in corpus.rarity["td-00-0033873"]


def test_deterministic_diverse_sequence(corpus):
    seq = corpus.sequence("2026-12-07")
    assert len(seq) == len(set(seq)) == 36
    assert len({corpus.questions[key]["template"] for key in seq}) >= 6
    assert seq == corpus.sequence("2026-12-07")
    other = corpus.sequence("2026-12-08", seq)
    assert not set(seq) & set(other)


def test_scoring_order_and_bounds(corpus):
    question = "td-00-0033873"
    kelce = corpus.resolver.resolve("Travis Kelce").ids[0]
    watson = corpus.resolver.resolve("Justin Watson").ids
    watson_id = next(pid for pid in watson if pid in corpus.rarity[question])
    common, common_rank = score(DEFAULT_RULES, corpus, question, kelce, 25, 0)
    uncommon, uncommon_rank = score(DEFAULT_RULES, corpus, question, watson_id, 25, 0)
    assert common_rank < uncommon_rank and common["play"]["yards"] < uncommon["play"]["yards"]
    assert score(DEFAULT_RULES, corpus, question, "missing", 25, 0)[0]["ballOn"] == 25
    near_goal = evaluate_play("rare", 99, draw=lambda low, high: high)
    assert near_goal["touchdown"] and near_goal["play"]["yards"] == 1


def test_hail_mary_conditions(corpus):
    question, pid = next(
        (q, p)
        for q, ranks in corpus.rarity.items()
        if len(ranks) >= 40
        for p, rarity in ranks.items()
        if rarity >= 0.985 and corpus.players[p]["prominence"] >= 1.8
    )
    assert score(DEFAULT_RULES, corpus, question, pid, 40, 2)[0]["rarity"] == "hail_mary"
    assert score(DEFAULT_RULES, corpus, question, pid, 40, 1)[0]["rarity"] == "rare"
    assert score(DEFAULT_RULES, corpus, question, pid, 71, 2)[0]["rarity"] == "rare"
