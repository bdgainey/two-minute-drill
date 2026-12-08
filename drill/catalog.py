"""Standalone, indexed SQLite football catalog built separately from gameplay."""

import gzip
import hashlib
import json
import sqlite3
from collections import defaultdict
from contextlib import closing, contextmanager

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE teams (id TEXT PRIMARY KEY, nickname TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE team_history (
    team_id TEXT NOT NULL REFERENCES teams, first_year INTEGER NOT NULL, last_year INTEGER NOT NULL,
    name TEXT NOT NULL, PRIMARY KEY (team_id, first_year)
) WITHOUT ROWID;
CREATE TABLE players (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, position TEXT NOT NULL, position_group TEXT NOT NULL,
    college TEXT, first_year INTEGER, last_year INTEGER, draft_year INTEGER, draft_round INTEGER,
    draft_pick INTEGER, stat_games INTEGER NOT NULL, prominence REAL NOT NULL
) WITHOUT ROWID;
CREATE INDEX players_name ON players (name);
CREATE TABLE aliases (
    player_id TEXT NOT NULL REFERENCES players, alias TEXT NOT NULL,
    PRIMARY KEY (player_id, alias)
) WITHOUT ROWID;
CREATE INDEX aliases_name ON aliases (alias);
CREATE TABLE seasons (year INTEGER PRIMARY KEY);
CREATE TABLE appearances (
    player_id TEXT NOT NULL REFERENCES players, team_id TEXT NOT NULL REFERENCES teams,
    year INTEGER NOT NULL REFERENCES seasons, PRIMARY KEY (player_id, team_id, year)
) WITHOUT ROWID;
CREATE INDEX appearances_team_year ON appearances (team_id, year);
CREATE TABLE career_stats (
    player_id TEXT PRIMARY KEY REFERENCES players, passing_yards INTEGER, passing_tds INTEGER,
    passing_interceptions INTEGER, rushing_yards INTEGER, rushing_tds INTEGER,
    receiving_yards INTEGER, receiving_tds INTEGER, receptions INTEGER, def_sacks REAL,
    def_interceptions INTEGER
) WITHOUT ROWID;
CREATE TABLE season_stats (
    player_id TEXT NOT NULL REFERENCES players, year INTEGER NOT NULL REFERENCES seasons,
    passing_yards INTEGER, passing_tds INTEGER, passing_interceptions INTEGER,
    rushing_yards INTEGER, rushing_tds INTEGER, receiving_yards INTEGER, receiving_tds INTEGER,
    receptions INTEGER, def_sacks REAL, def_interceptions INTEGER, PRIMARY KEY (player_id, year)
) WITHOUT ROWID;
CREATE TABLE question_templates (id TEXT PRIMARY KEY, category TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE questions (
    id TEXT PRIMARY KEY, template TEXT NOT NULL REFERENCES question_templates, text TEXT NOT NULL,
    criteria TEXT NOT NULL, scope TEXT NOT NULL, difficulty TEXT NOT NULL, legacy INTEGER NOT NULL
) WITHOUT ROWID;
CREATE INDEX questions_template ON questions (template, difficulty);
CREATE TABLE question_answers (
    question_id TEXT NOT NULL REFERENCES questions, player_id TEXT NOT NULL REFERENCES players,
    rarity_rank REAL NOT NULL CHECK (rarity_rank BETWEEN 0 AND 1),
    PRIMARY KEY (question_id, player_id)
) WITHOUT ROWID;
"""


def build_catalog(document):
    players = document["players"]
    questions = document["questions"]
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(SCHEMA)
        db.executemany(
            "INSERT INTO metadata VALUES (?, ?)",
            [(key, json.dumps(document[key], sort_keys=True)) for key in ("sources", "years")],
        )
        db.executemany(
            "INSERT INTO seasons VALUES (?)",
            [(year,) for year in range(document["years"][0], document["years"][1] + 1)],
        )
        db.executemany("INSERT INTO teams VALUES (?, ?)", sorted(document["teams"].items()))
        db.executemany(
            "INSERT INTO team_history VALUES (?, ?, ?, ?)",
            [(key, *row) for key, years in sorted(document["teamHistory"].items()) for row in years],
        )
        db.executemany(
            "INSERT INTO players VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    pid,
                    p["name"],
                    p["position"],
                    p["positionGroup"],
                    p.get("college"),
                    p.get("firstSeason"),
                    p.get("lastSeason"),
                    p.get("draftYear"),
                    p.get("draftRound"),
                    p.get("draftPick"),
                    p["statGames"],
                    p["prominence"],
                )
                for pid, p in sorted(players.items())
            ],
        )
        db.executemany(
            "INSERT INTO aliases VALUES (?, ?)",
            [(pid, alias) for pid, p in sorted(players.items()) for alias in p["aliases"]],
        )
        db.executemany(
            "INSERT INTO appearances VALUES (?, ?, ?)",
            [
                (pid, team, year)
                for pid, p in sorted(players.items())
                for team, years in sorted(p["teamSeasons"].items())
                for year in years
            ],
        )
        db.executemany(
            "INSERT INTO career_stats VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (pid, *(p["stats"].get(field) for field in document["statsFields"]))
                for pid, p in sorted(players.items())
                if p["stats"]
            ],
        )
        db.executemany(
            "INSERT INTO season_stats VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(pid, year, *stats) for pid, year, stats in document["seasons"]],
        )
        db.executemany(
            "INSERT INTO question_templates VALUES (?, ?)",
            sorted({(q["template"], q["category"]) for q in questions}),
        )
        db.executemany(
            "INSERT INTO questions VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    q["id"],
                    q["template"],
                    q["text"],
                    json.dumps(q["criteria"], sort_keys=True),
                    q["scope"],
                    q["difficulty"],
                    q["legacy"],
                )
                for q in questions
            ],
        )
        for question in questions:
            ranked = sorted(question["answers"], key=lambda pid: (players[pid]["prominence"], pid))
            last = len(ranked) - 1
            db.executemany(
                "INSERT INTO question_answers VALUES (?, ?, ?)",
                [(question["id"], pid, (last - index) / last) for index, pid in enumerate(ranked)],
            )
        db.commit()
        failures = db.execute("PRAGMA foreign_key_check").fetchall()
        if failures:
            raise ValueError(f"Catalog foreign key verification failed: {failures[:5]}")
        return db.serialize()


@contextmanager
def open_catalog(path, version):
    with gzip.open(path, "rb") as stream:
        data = stream.read()
    if hashlib.sha256(data).hexdigest()[:20] != version:
        raise ValueError("Football snapshot checksum does not match its version.")
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(data)
        db.execute("PRAGMA query_only = ON")
        db.row_factory = sqlite3.Row
        yield db


def load_indexes(db):
    players = {}
    for row in db.execute("SELECT * FROM players ORDER BY id"):
        players[row["id"]] = {
            "name": row["name"],
            "aliases": [],
            "position": row["position"],
            "positionGroup": row["position_group"],
            "firstSeason": row["first_year"],
            "lastSeason": row["last_year"],
            "prominence": row["prominence"],
            "statGames": row["stat_games"],
            "college": row["college"],
            "draftYear": row["draft_year"],
            "draftRound": row["draft_round"],
            "draftPick": row["draft_pick"],
            "teamSeasons": defaultdict(list),
        }
    for pid, alias in db.execute("SELECT * FROM aliases ORDER BY player_id, alias"):
        players[pid]["aliases"].append(alias)
    for pid, team, year in db.execute("SELECT * FROM appearances ORDER BY player_id, team_id, year"):
        players[pid]["teamSeasons"][team].append(year)
    questions = {}
    for row in db.execute(
        "SELECT q.*, t.category FROM questions q JOIN question_templates t ON q.template = t.id ORDER BY q.id"
    ):
        question = dict(row)
        question["criteria"] = json.loads(question["criteria"])
        question["answers"] = []
        questions[row["id"]] = question
    rarity = defaultdict(dict)
    for qid, pid, rank in db.execute("SELECT * FROM question_answers ORDER BY question_id, player_id"):
        rarity[qid][pid] = rank
        questions[qid]["answers"].append(pid)
    return players, questions, rarity
