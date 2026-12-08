"""Import public nflverse release assets into a versioned, content-addressed snapshot."""

import argparse
import csv
import gzip
import hashlib
import json
import math
import shutil
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

import pyarrow.parquet as pq

from drill.catalog import build_catalog
from drill.teams import HISTORY, TEAMS, franchise
from questions.build_questions import generate

BASE = "https://github.com/nflverse/nflverse-data/releases/download/"
YEARS = range(1999, 2026)
STATS = (
    "passing_yards",
    "passing_tds",
    "passing_interceptions",
    "rushing_yards",
    "rushing_tds",
    "receiving_yards",
    "receiving_tds",
    "receptions",
    "def_sacks",
    "def_interceptions",
)
NAME_ALIASES = {"00-0033873": ["Pat Mahomes II", "Pat Mahomes"], "00-0035662": ["Hollywood Brown"]}


def assets():
    yield "players.csv.gz", "players/players.csv.gz"
    for year in YEARS:
        yield f"week-{year}.csv.gz", f"stats_player/stats_player_week_{year}.csv.gz"
        yield f"pbp-{year}.parquet", f"pbp/play_by_play_{year}.parquet"


def fetch(cache, item):
    name, path = item
    filename = cache / name
    url = BASE + path
    if not filename.exists():
        temp = filename.with_suffix(".download")
        with urlopen(url, timeout=120) as response, temp.open("wb") as stream:
            shutil.copyfileobj(response, stream)
        temp.replace(filename)
    with filename.open("rb") as stream:
        return {"name": name, "url": url, "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}


def rows(path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def integer(value):
    return int(float(value)) if value and value != "NA" else None


def load_players(cache):
    players = {}
    for row in rows(cache / "players.csv.gz"):
        pid, name = row["gsis_id"], row["display_name"]
        if not pid or not name:
            continue
        alternatives = {
            row["football_name"] if " " in row["football_name"] else "",
            row["short_name"],
            f"{row['common_first_name']} {row['last_name']}".strip() if row["common_first_name"] else "",
            *NAME_ALIASES.get(pid, []),
        }
        players[pid] = {
            "name": name,
            "aliases": sorted(alternatives - {"", name}),
            "position": row["position"],
            "positionGroup": row["position_group"],
            "college": row["college_name"],
            "firstSeason": integer(row["rookie_season"]),
            "lastSeason": integer(row["last_season"]),
            "draftYear": integer(row["draft_year"]),
            "draftRound": integer(row["draft_round"]),
            "draftPick": integer(row["draft_pick"]),
            "teamSeasons": {},
        }
    return players


def build(cache, sources):
    players = load_players(cache)
    team_players, team_positions = defaultdict(set), defaultdict(set)
    opponent, touchdowns, games = defaultdict(set), defaultdict(set), defaultdict(set)
    seasons, careers = defaultdict(Counter), defaultdict(Counter)
    team_seasons = defaultdict(lambda: defaultdict(set))
    for year in YEARS:
        weekly = rows(cache / f"week-{year}.csv.gz")
        for row in weekly:
            pid, team = row["player_id"], franchise(row["team"])
            if row["season_type"] != "REG" or not pid or not row["player_display_name"] or team not in TEAMS:
                continue
            player = players.setdefault(
                pid,
                {
                    "name": row["player_display_name"],
                    "aliases": [],
                    "position": row["position"],
                    "positionGroup": row["position_group"],
                    "teamSeasons": {},
                },
            )
            if row["game_id"] in games[pid]:
                raise ValueError(f"Duplicate player-game row: {pid}, {row['game_id']}")
            games[pid].add(row["game_id"])
            team_players[team].add(pid)
            team_positions[team, player["positionGroup"] or row["position_group"]].add(pid)
            team_seasons[pid][team].add(year)
            values = {key: float(row.get(key) or 0) for key in STATS}
            seasons[pid, year].update(values)
            careers[pid].update(values)
            for stat in ("rushing", "receiving"):
                if values[f"{stat}_yards"] >= 100:
                    opponent[franchise(row["opponent_team"]), stat].add(pid)
        columns = [
            "season_type",
            "pass_touchdown",
            "play_type",
            "passer_player_id",
            "receiver_player_id",
            "td_player_id",
        ]
        plays = pq.read_table(
            cache / f"pbp-{year}.parquet",
            columns=columns,
            filters=[("season_type", "=", "REG"), ("pass_touchdown", "=", 1)],
        )
        for play in plays.to_pylist():
            receiver = play["receiver_player_id"]
            if play["play_type"] == "pass" and receiver and receiver == play["td_player_id"]:
                touchdowns[play["passer_player_id"]].add(receiver)

    for pid, player in players.items():
        player["teamSeasons"] = {team: sorted(yrs) for team, yrs in team_seasons[pid].items()}
        player["statGames"] = len(games[pid])
        player["stats"] = dict(careers.get(pid, {}))
        years = {y for team_years in player["teamSeasons"].values() for y in team_years}
        totals = player["stats"]
        # Games with recorded statistics, peak career production and a modest recency adjustment.
        production = max(
            totals.get("passing_yards", 0) / 350,
            totals.get("rushing_yards", 0) / 95,
            totals.get("receiving_yards", 0) / 100,
            totals.get("def_sacks", 0) * 1.5,
            totals.get("def_interceptions", 0) * 2,
            0,
        )
        player["prominence"] = round(
            math.log1p(player["statGames"])
            + 0.65 * math.log1p(production)
            + 0.08 * len(years)
            + 0.025 * max(0, max(years, default=2000) - 2000),
            5,
        )
    bank = generate(players, team_players, team_positions, opponent, touchdowns, seasons, careers)
    assert len({q["id"] for q in bank}) == len(bank) >= 600
    return {
        "years": [min(YEARS), max(YEARS)],
        "sources": sources,
        "players": players,
        "teams": TEAMS,
        "teamHistory": HISTORY,
        "statsFields": STATS,
        "seasons": [[pid, year, [totals[k] for k in STATS]] for (pid, year), totals in sorted(seasons.items())],
        "questions": bank,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path("instance/nflverse"))
    parser.add_argument("--output", type=Path, default=Path("data"))
    parser.add_argument("--expected", type=Path, help="Require exact input checksums from an existing manifest")
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    args.output.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        sources = list(pool.map(lambda item: fetch(args.cache, item), assets()))
    if args.expected and sources != json.loads(args.expected.read_text())["sources"]:
        parser.error("Source data changed. Use the original cached inputs or generate a new version.")
    data = build(args.cache, sources)
    encoded = build_catalog(data)
    version = hashlib.sha256(encoded).hexdigest()[:20]
    (args.output / f"{version}.sqlite3.gz").write_bytes(gzip.compress(encoded, mtime=0))
    manifest = {
        "version": version,
        "players": len(data["players"]),
        "questions": len(data["questions"]),
        "legacyQuestions": sum(q["legacy"] for q in data["questions"]),
        "families": dict(Counter(q["template"] for q in data["questions"])),
        "sources": sources,
    }
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({k: v for k, v in manifest.items() if k != "sources"}, indent=2))


if __name__ == "__main__":
    main()
