from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from conftest import names_for, play, start, token, win
from sqlalchemy import func, select

from app import create_app
from drill.db import games, submissions
from drill.players import streaks


def test_health_launch_and_headers(client):
    assert client.get("/").status_code == 200
    assert client.get("/api/health").json == {"status": "ok"}
    assert client.get("/api/ready").json["status"] == "ready"
    assert "frame-ancestors 'none'" in client.get("/").headers["Content-Security-Policy"]
    assert client.get("/api/daily").headers["Cache-Control"] == "no-store"
    assert client.get("/sitemap.xml").mimetype == "application/xml"
    assert b"Disallow: /api/" in client.get("/robots.txt").data


def test_daily_same_sequence_and_official_attempt(app, client, corpus):
    first = start(client)
    other = app.test_client()
    second = start(other)
    assert first["question"] == second["question"]
    assert first["daily"] == second["daily"]
    assert first["id"] != second["id"]
    assert start(client)["id"] == first["id"]
    assert (
        client.post("/api/game/start", json={"mode": "daily_practice", "requestId": token()}).status_code == 409
    )
    final = win(client, corpus, first)
    assert start(client)["status"] == "touchdown"
    practice = start(client, "daily_practice")
    assert practice["question"] == first["question"] and practice["id"] != final["id"]


def test_idempotent_start_reused_active(client, clock):
    first = start(client, "unlimited")
    nonce = token()
    second = start(client, "unlimited", requestId=nonce)
    assert second["id"] == first["id"]
    clock.advance(121)
    assert start(client, "unlimited", requestId=nonce)["id"] == first["id"]
    assert start(client, "unlimited")["id"] != first["id"]


def test_owned_state_and_score_tampering(app, client, corpus):
    game = start(client, "unlimited")
    other = app.test_client()
    assert other.get("/api/game/state?id=" + game["id"]).status_code == 404
    assert play(other, game, answer="Baker Mayfield").status_code == 404
    assert play(client, game, answer="Baker Mayfield", yards=75, score=999).status_code == 400
    assert play(client, game, answer="Baker Mayfield", clockRemaining=99999).status_code == 400
    name, _ = next(names_for(corpus, game))
    state = play(client, game, answer=name).json
    assert 25 < state["ball"] <= 60
    assert state["score"] == {"home": 17, "away": 21}
    assert state["revision"] == 1 and state["question"]["id"] != game["question"]["id"]


def test_revision_and_duplicate_name(client, corpus):
    game = start(client, "unlimited")
    name, _ = next(names_for(corpus, game))
    nonce = token()
    next_state = play(client, game, answer=name, nonce=nonce).json
    duplicate_request = play(client, game, answer=name, nonce=nonce).json
    assert duplicate_request["ball"] == next_state["ball"]
    assert play(client, game, answer=name).status_code == 409
    duplicate_name = play(client, next_state, answer=name).json
    assert duplicate_name["feedback"]["kind"] == "duplicate"
    assert duplicate_name["ball"] == next_state["ball"]
    assert duplicate_name["question"] == next_state["question"]


def test_ambiguous_choices_are_neutral_and_clarifiable(client):
    game = start(client)
    hinted = play(client, game, answer="Steve Smith").json
    assert hinted["revision"] == 1 and hinted["ball"] == 25
    assert len(hinted["choices"]) >= 2
    assert all(set(choice) == {"id", "name", "detail"} for choice in hinted["choices"])
    assert play(client, hinted, "clarify", playerId="00-0033873").status_code == 400
    legacy_id = next(choice["id"] for choice in hinted["choices"] if not choice["id"].startswith("00-"))
    chosen = play(client, hinted, "clarify", playerId=legacy_id).json
    assert chosen["revision"] == 2 and not chosen["choices"]


def test_exact_ineligible_is_incomplete(client, corpus):
    game = start(client)
    prompt = corpus.questions[game["question"]["id"]]
    name = next(
        corpus.players[pid]["name"]
        for pid in corpus.players.keys() - set(prompt["answers"])
        if corpus.resolver.resolve(corpus.players[pid]["name"]).ids == (pid,)
    )
    wrong = play(client, game, answer=name).json
    assert wrong["wrong"] == 1 and wrong["yards"] == 0
    assert wrong["feedback"]["name"] is None
    assert "answers" not in wrong["question"]


def test_timer_runoff_and_expiry(client, clock, corpus):
    game = start(client)
    clock.advance(2)
    wrong = play(client, game, answer="Bobby Barbecue").json
    assert wrong["remaining"] == 113
    clock.advance(113)
    name, _ = next(names_for(corpus, wrong))
    closed = play(client, wrong, answer=name).json
    assert closed["status"] == "time_expired"
    assert closed["ball"] == 25 and closed["result"]["remaining"] == 0


def test_winning_play_before_deadline_is_good(client, clock, corpus, app):
    first = start(client, "unlimited")
    db = app.extensions["gameplay"].db
    with db.write() as conn:
        conn.execute(games.update().where(games.c.id == first["id"]).values(ball=98))
    clock.advance(119.9)
    name, _ = next(names_for(corpus, first))
    final = play(client, first, answer=name).json
    assert final["status"] == "touchdown" and final["score"]["home"] == 23
    assert final["remaining"] > 0 and final["longest"] == 2


def test_practice_review_without_timer(client, clock):
    game = start(client, "practice")
    assert game["remaining"] is None
    clock.advance(600)
    after = play(client, game, "skip").json
    assert after["status"] == "active" and after["revision"] == 1
    assert len(after["feedback"]["review"]["examples"]) == 4
    assert client.get("/api/player/stats").json["games"] == 0


def test_completed_game_score_leaderboard_and_share(client, corpus):
    client.post("/api/player/profile", json={"displayName": "Film Room"})
    final = win(client, corpus, start(client))
    assert final["result"]["yards"] == 75 and final["result"]["average"] > 0
    assert play(client, final, answer="Joe Montana").json["correct"] == final["correct"]
    assert client.get("/api/game/results?id=" + final["id"]).json["status"] == "touchdown"
    row = client.get("/api/leaderboard/daily").json["entries"][0]
    assert row["name"] == "Film Room" and row["rank"] == 1
    totals = client.get("/api/player/stats").json
    assert totals["wins"] == totals["games"] == totals["streak"] == 1
    public = client.post("/api/game/share", json={"gameId": final["id"]}).json
    assert "rarest" not in public and "guestId" not in public
    link = client.get("/r/" + public["shareId"])
    assert link.status_code == 200 and b"Touchdown!" in link.data
    assert client.get("/r/" + final["id"]).status_code == 404
    client.post("/api/player/profile", json={"displayName": ""})
    assert not any(r["name"] == "Film Room" for r in client.get("/api/leaderboard/daily").json["entries"])


def test_leaderboard_order_and_pagination(app, client, corpus, clock):
    slower = app.test_client()
    faster = app.test_client()
    first = start(slower)
    second = start(faster)
    clock.advance(5)
    third = start(client)
    for player, name in [(slower, "Slow"), (faster, "Fast"), (client, "Fastest")]:
        player.post("/api/player/profile", json={"displayName": name})
    win(slower, corpus, first)
    clock.advance(2)
    win(faster, corpus, second)
    win(client, corpus, third)
    data = app.extensions["players"].leaderboard(first["daily"]["date"], 1, 2)
    assert data["hasMore"] and data["entries"][0]["name"] == "Fastest"
    later = app.extensions["players"].leaderboard(first["daily"]["date"], 2, 2)
    assert later["entries"][0]["name"] == "Fast"


def test_persistence_across_app_factory(client, app):
    g = start(client, "unlimited")
    cookie = client.get_cookie("tmd").value
    recreated = create_app(app.config)
    again = recreated.test_client()
    again.set_cookie("tmd", cookie)
    assert again.get("/api/game/state?id=" + g["id"]).json["id"] == g["id"]
    recreated.extensions["gameplay"].db.engine.dispose()


def test_simultaneous_submissions_serialize(app, client, corpus):
    first = start(client)
    cookie = client.get_cookie("tmd").value
    name, _ = next(names_for(corpus, first))

    def request(nonce):
        with app.test_client() as other:
            other.set_cookie("tmd", cookie)
            return play(other, first, answer=name, nonce=nonce).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = sorted(pool.map(request, [token(), token()]))
    assert responses == [200, 409]
    db = app.extensions["gameplay"].db
    with db.engine.connect() as conn:
        assert (
            conn.scalar(
                select(func.count()).select_from(submissions).where(submissions.c.game_id == first["id"])
            )
            == 1
        )


def test_different_day_and_streak(client, clock):
    first = start(client)
    play(client, first, "skip")
    clock.advance(86400)
    second = start(client)
    assert second["daily"]["number"] == first["daily"]["number"] + 1
    assert second["id"] != first["id"]
    assert client.get("/api/player/stats").json["streak"] == 1
    assert streaks(["2026-01-01", "2026-01-02", "2026-01-04"], clock_day()) == (0, 2)


def clock_day():
    from datetime import date

    return date(2026, 1, 6)


def test_validation_and_rate_limits(client, app, monkeypatch):
    assert client.get("/api/game/state?id=invalid").status_code == 400
    assert client.get("/api/game/state?id=" + str(uuid4())).status_code == 404
    assert client.get("/api/leaderboard/daily?page=NaN").status_code == 400
    assert client.post("/api/game/start", data="x").status_code == 415
    assert (
        client.post(
            "/api/game/start",
            json={"mode": "unlimited", "requestId": token()},
            headers={"Origin": "https://example.net"},
        ).status_code
        == 403
    )
    assert client.post("/api/player/profile", json={"displayName": "<script>"}).status_code == 400
    assert client.post("/api/player/profile", json={"displayName": "\u202eEric"}).status_code == 400
    assert client.post("/api/game/start", json={"mode": "x" * 4400, "requestId": token()}).status_code == 413
    assert not client.options("/api/game/start").headers.get("Access-Control-Allow-Origin")
    game = start(client)
    assert play(client, game, answer="Bad\x00Input").status_code == 400
    app.config["DISABLE_RATE_LIMIT"] = False
    from drill.api import RATE_LIMITS

    monkeypatch.setitem(RATE_LIMITS, "start", (2, 60))
    assert start(client)["status"] == "active"
    assert start(client)["status"] == "active"
    assert client.post("/api/game/start", json={"mode": "daily", "requestId": token()}).status_code == 429


def test_partial_name_asks_for_detail_without_advancing(client):
    before = start(client)
    after = play(client, before, answer="Smith").json
    assert after["feedback"]["kind"] == "needs_detail"
    assert after["revision"] == 1
    assert after["deadline"] == before["deadline"] and after["question"] == before["question"]


def test_unlimited_review_is_available_only_after_completion(client, clock):
    game = start(client, "unlimited")
    played = play(client, game, answer="Bobby Barbecue").json
    assert "review" not in played["feedback"]
    assert client.get("/api/game/results?id=" + game["id"]).status_code == 409
    clock.advance(130)
    result = client.get("/api/game/results?id=" + game["id"]).json
    assert result["review"][0]["question"] == game["question"]["text"]
    assert len(result["review"][0]["examples"]) == 4


def test_daily_rules_are_frozen(app, client):
    game = start(client)
    gameplay = app.extensions["gameplay"]
    gameplay.rules = {**gameplay.rules, "seconds": 90, "runoff": 3}
    later = start(app.test_client())
    assert later["question"] == game["question"]
    assert later["remaining"] == game["remaining"] == 120
    assert later["runoff"] == game["runoff"]


def test_verified_hail_mary_ends_drive(client, corpus, app):
    game = start(client, "unlimited")
    service = app.extensions["gameplay"]
    db = service.db
    question = None
    hail_name = None
    from drill.scoring import hail_candidate

    for q, ranks in corpus.rarity.items():
        for pid, rank in ranks.items():
            name = corpus.players[pid]["name"]
            if hail_candidate(service.rules, corpus, q, pid, rank) and corpus.resolver.resolve(name).ids == (
                pid,
            ):
                question, hail_name = q, name
                break
        if question:
            break
    assert question and hail_name
    with db.write() as conn:
        seq = conn.scalar(select(games.c.sequence).where(games.c.id == game["id"]))
        conn.execute(
            games.update()
            .where(games.c.id == game["id"])
            .values(sequence=[question, *seq[1:]], ball=47, correct=2)
        )
    final = play(client, game, answer=hail_name).json
    assert final["feedback"]["play"]["yards"] == 53
    assert final["status"] == "touchdown"
    assert final["result"]["hailMary"] and final["score"]["home"] == 23
