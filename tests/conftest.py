import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from app import create_app
from drill.knowledge import current_version, load_knowledge


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 7, 13, tzinfo=UTC).timestamp()

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture(scope="session")
def corpus():
    return load_knowledge(current_version())


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def test_database(tmp_path):
    shared = os.getenv("TEST_DATABASE_URL")
    if not shared:
        yield f"sqlite:///{tmp_path}/drive.sqlite3"
        return
    url = make_url(shared)
    if url.drivername == "postgresql":
        url = url.set(drivername="postgresql+psycopg")
    schema = "tmd_test_" + uuid4().hex
    engine = create_engine(url, hide_parameters=True)
    with engine.begin() as conn:
        conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    try:
        yield url.update_query_dict({"options": f"-csearch_path={schema}"}).render_as_string(
            hide_password=False
        )
    finally:
        with engine.begin() as conn:
            conn.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        engine.dispose()


@pytest.fixture
def app(test_database, clock):
    test = create_app(
        {
            "TESTING": True,
            "DATABASE_URL": test_database,
            "CLOCK": clock,
            "DISABLE_RATE_LIMIT": True,
            "SECRET_KEY": "testing-secret",
            "AUTO_MIGRATE": True,
        }
    )
    yield test
    db = test.extensions["gameplay"].db
    db.engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()


def token():
    return str(uuid4())


def start(client, mode="daily", **overrides):
    response = client.post("/api/game/start", json={"mode": mode, "requestId": token(), **overrides})
    assert response.status_code == 200, response.json
    return response.json


def play(client, game, action="answer", **payload):
    return client.post(
        "/api/game/" + action,
        json={
            "gameId": game["id"],
            "nonce": token(),
            "revision": game["revision"],
            **payload,
        },
    )


def names_for(corpus, game, used=()):
    question = game["question"]["id"]
    for pid, rarity in sorted(corpus.rarity[question].items(), key=lambda entry: -entry[1]):
        name = corpus.players[pid]["name"]
        match = corpus.resolver.resolve(name)
        if name not in used and match.ids == (pid,):
            yield name, rarity


def win(client, corpus, game):
    used = set()
    for _ in range(10):
        name, _ = next(names_for(corpus, game, used))
        used.add(name)
        response = play(client, game, answer=name)
        assert response.status_code == 200, response.json
        game = response.json
        if game["status"] == "touchdown":
            return game
    raise AssertionError("Expected a touchdown")
