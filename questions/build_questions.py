"""Build structured prompts and verified answer sets from indexed evidence."""

import json
from collections import defaultdict
from pathlib import Path

from drill.teams import TEAMS, franchise

LEGACY = Path(__file__).with_name("questions.json")
PERIOD = "1999–2025"
MIN_ANSWERS = 8
POSITIONS = {
    "QB": "quarterback",
    "RB": "running back",
    "WR": "wide receiver",
    "TE": "tight end",
    "LB": "linebacker",
    "DB": "defensive back",
    "DL": "defensive lineman",
    "OL": "offensive lineman",
}
MILESTONES = {
    "passing_yards": ("passing yards", (4000, 4500, 5000), (10000, 20000, 30000)),
    "passing_tds": ("touchdown passes", (25, 30, 35), (75, 150, 250)),
    "rushing_yards": ("rushing yards", (1000, 1200, 1500), (3000, 5000, 8000)),
    "receiving_yards": ("receiving yards", (1000, 1200, 1400), (4000, 7000, 10000)),
    "receptions": ("receptions", (80, 100, 110), (300, 500, 700)),
    "def_sacks": ("sacks", (10, 12, 15), (30, 60, 90)),
    "def_interceptions": ("defensive interceptions", (5, 6, 7), (15, 25, 35)),
}


def generate(players, team_players, team_positions, opponent, touchdowns, seasons, careers):
    questions = {}
    legacy = {q["id"]: q for q in json.loads(LEGACY.read_text())}

    def add(key, title, family, category, criteria, eligible, scope):
        ids = sorted(set(eligible) & players.keys())
        if len(ids) >= MIN_ANSWERS:
            questions[key] = {
                "id": key,
                "text": title,
                "template": family,
                "category": category,
                "criteria": criteria,
                "scope": scope,
                "answers": ids,
                "difficulty": "hard" if len(ids) < 18 else "medium" if len(ids) < 45 else "easy",
                "legacy": key in legacy,
            }

    for key, q in legacy.items():
        params = q["params"]
        if q["template"] == "two_teams":
            a, b = map(franchise, (params["team_a"], params["team_b"]))
            if a == b or a not in TEAMS or b not in TEAMS:
                continue
            add(
                key,
                f"Name a player who played for both the {TEAMS[a]} and the {TEAMS[b]}.",
                "two_teams",
                "Franchise crossover",
                {"teams": [a, b]},
                team_players[a] & team_players[b],
                f"{PERIOD} · Regular season · Franchise history",
            )
        elif q["template"] == "hundred_yards":
            team, stat = franchise(params["opponent"]), params["stat"]
            add(
                key,
                f"Name a player with 100+ {stat} yards in a game against the {TEAMS[team]}.",
                "hundred_yards",
                "Single-game milestones",
                {"opponent": team, "stat": stat, "min": 100},
                opponent[team, stat],
                f"{PERIOD} · Regular season",
            )
        elif q["template"] == "td_from_qb" and params["qb_id"] in players:
            qb = params["qb_id"]
            add(
                key,
                f"Name a player who caught a touchdown pass from {players[qb]['name']}.",
                "td_from_qb",
                "Touchdown connections",
                {"passer": qb},
                touchdowns[qb],
                f"{PERIOD} · Regular season",
            )

    colleges = defaultdict(set)
    drafts = defaultdict(set)
    eras = defaultdict(set)
    for (team, pos), ids in sorted(team_positions.items()):
        if pos not in POSITIONS:
            continue
        label = POSITIONS[pos]
        add(
            f"position-{team}-{pos}",
            f"Name a {label} who played for the {TEAMS[team]}.",
            "team_position",
            "Positional matchups",
            {"team": team, "position": pos},
            ids,
            f"{PERIOD} · Regular season · Listed position",
        )
        for player in ids:
            for year in players[player]["teamSeasons"][team]:
                if 2000 <= year <= 2025:
                    era = year // 10 * 10
                    eras[team, pos, era].add(player)
    for (team, pos, era), ids in sorted(eras.items()):
        if era == 2020:  # The partial decade is communicated explicitly.
            continue
        add(
            f"era-{team}-{pos}-{era}",
            f"Name a {POSITIONS[pos]} who played for the {TEAMS[team]} in the {era}s.",
            "team_position_era",
            "Football eras",
            {"team": team, "position": pos, "decade": era},
            ids,
            "Regular season · Listed position",
        )

    for pid, player in players.items():
        for team in player["teamSeasons"]:
            if player.get("college"):
                colleges[team, player["college"]].add(pid)
        if player.get("draftRound") and 1999 <= (player.get("draftYear") or 0) <= 2025:
            drafts[player["draftRound"], player["positionGroup"]].add(pid)
    for (team, college), ids in sorted(colleges.items()):
        add(
            f"college-{team}-{college.lower().replace(' ', '-')}",
            f"Name a player listed from {college} who played for the {TEAMS[team]}.",
            "college_team",
            "College pipeline",
            {"team": team, "college": college},
            ids,
            f"{PERIOD} · Regular season · Listed college",
        )
    for (round_no, position), ids in sorted(drafts.items()):
        if position not in POSITIONS or not 1 <= round_no <= 7:
            continue
        add(
            f"draft-{round_no}-{position}",
            f"Name a {POSITIONS[position]} selected in round {round_no} of the NFL Draft.",
            "draft_round",
            "Draft room",
            {"round": round_no, "position": position},
            ids,
            "1999–2025 drafts · Listed position",
        )

    for stat, (label, single, career) in MILESTONES.items():
        for threshold in single:
            ids = {pid for (pid, _), totals in seasons.items() if totals.get(stat, 0) >= threshold}
            add(
                f"season-{stat}-{threshold}",
                f"Name a player with {threshold:,}+ {label} in one season.",
                "season_threshold",
                "Season milestones",
                {"stat": stat, "min": threshold},
                ids,
                f"{PERIOD} · Regular season",
            )
        for threshold in career:
            ids = {pid for pid, totals in careers.items() if totals.get(stat, 0) >= threshold}
            add(
                f"career-{stat}-{threshold}",
                f"Name a player with {threshold:,}+ {label} across their career.",
                "career_threshold",
                "Career milestones",
                {"stat": stat, "min": threshold},
                ids,
                "Only games since 1999 through 2025 · Regular season",
            )

    return [questions[key] for key in sorted(questions)]
