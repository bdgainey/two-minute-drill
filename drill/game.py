"""Game rules and transactional drive state."""

from datetime import UTC, date, datetime, time, timedelta
from uuid import uuid4

from sqlalchemy import select

from .db import daily, events, games, guests, start_requests, submissions
from .knowledge import load_knowledge
from .scoring import hail_available, hail_candidate, score

EPOCH = date(2026, 1, 1)
MODES = ("daily", "unlimited", "practice", "daily_practice")


class GameError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code, self.status = code, status


def day_at(now):
    return datetime.fromtimestamp(now, UTC).date()


def challenge_info(day):
    date_value = date.fromisoformat(day)
    return {
        "date": day,
        "number": (date_value - EPOCH).days + 1,
        "nextReset": datetime.combine(date_value + timedelta(days=1), time(), UTC).timestamp(),
    }


def remaining(game, now):
    if game["status"] != "active":
        return game["remaining"]
    return None if game["deadline"] is None else max(0, game["deadline"] - now)


def public_result(game):
    return {
        "mode": game["mode"],
        "status": game["status"],
        "ball": game["ball"],
        "yards": game["ball"] - 25,
        "score": {"home": 23 if game["status"] == "touchdown" else 17, "away": 21},
        "correct": game["correct"],
        "wrong": game["wrong"],
        "longest": game["longest"],
        "remaining": game["remaining"],
        "hailMary": bool(game["hail"]),
        "daily": challenge_info(game["challenge_day"]) if game["challenge_day"] else None,
    }


def result_summary(game):
    correct = game["correct"]
    return {
        **public_result(game),
        "average": round((game["ball"] - 25) / correct, 1) if correct else 0,
        "rarest": game["best"],
        "shareId": game["share_id"],
    }


class GameService:
    def __init__(self, db, version, clock, rules):
        self.db, self.version, self.clock, self.rules = db, version, clock, rules

    def log_event(self, conn, now, name):
        stmt = self.db.upsert(events).values(day=day_at(now).isoformat(), event=name, count=1)
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=[events.c.day, events.c.event], set_={"count": events.c.count + 1}
            )
        )

    def row(self, conn, player, game_id):
        game = (
            conn.execute(
                select(games).where(games.c.id == game_id, games.c.guest_id == player).with_for_update()
            )
            .mappings()
            .first()
        )
        if game is None:
            raise GameError("not_found", "That drive could not be found.", 404)
        return dict(game)

    def change(self, conn, game, **values):
        conn.execute(games.update().where(games.c.id == game["id"]).values(**values))
        game.update(values)

    def finish(self, conn, game, status, now, **values):
        deadline = values.get("deadline", game["deadline"])
        left = max(0, deadline - now) if deadline is not None else 0
        finished_at = min(now, deadline) if status == "time_expired" else now
        self.change(conn, game, status=status, finished_at=finished_at, remaining=left, **values)
        self.log_event(conn, now, "game_won" if status == "touchdown" else "game_lost")
        if game["official_day"]:
            self.log_event(conn, now, "daily_completed")

    def expire(self, conn, game, now):
        if game["status"] == "active" and game["deadline"] is not None and game["deadline"] <= now:
            self.finish(conn, game, "time_expired", now, pending=None)
        return game

    def sweep_expired(self, conn, now, player=None, day=None):
        stmt = select(games).where(games.c.status == "active", games.c.deadline <= now)
        if player:
            stmt = stmt.where(games.c.guest_id == player)
        if day:
            stmt = stmt.where(games.c.official_day == day)
        stmt = stmt.order_by(games.c.id).limit(100).with_for_update(skip_locked=True)
        for row in conn.execute(stmt).mappings().all():
            self.expire(conn, dict(row), now)

    def daily_row(self, conn, day):
        challenge = conn.execute(select(daily).where(daily.c.day == day)).mappings().first()
        if challenge:
            return challenge
        corpus = load_knowledge(self.version)
        stmt = self.db.upsert(daily).values(
            day=day, data_version=corpus.version, sequence=corpus.sequence(day), rules=self.rules
        )
        conn.execute(stmt.on_conflict_do_nothing(index_elements=[daily.c.day]))
        return conn.execute(select(daily).where(daily.c.day == day)).mappings().one()

    def start(self, player, mode, request_id):
        with self.db.write() as conn:
            conn.execute(select(guests.c.id).where(guests.c.id == player).with_for_update()).one()
            now = self.clock()
            day = day_at(now).isoformat()
            query = select(games).where(games.c.guest_id == player).with_for_update()
            replay_id = conn.scalar(
                select(start_requests.c.game_id).where(
                    start_requests.c.guest_id == player, start_requests.c.nonce == request_id
                )
            )
            if replay_id:
                replay = self.row(conn, player, replay_id)
                return self.view(self.expire(conn, replay, now), now)
            official = None
            if mode in ("daily", "daily_practice"):
                official = conn.execute(query.where(games.c.official_day == day)).mappings().first()
                if mode == "daily" and official:
                    return self.started(conn, self.expire(conn, dict(official), now), request_id, now)
                if mode == "daily_practice" and (
                    not official or self.expire(conn, dict(official), now)["status"] == "active"
                ):
                    raise GameError("daily_in_progress", "Finish your official Daily Drive first.", 409)
            existing = (
                conn.execute(
                    query.where(games.c.mode == mode, games.c.status == "active")
                    .order_by(games.c.created_at.desc())
                    .limit(1)
                )
                .mappings()
                .first()
            )
            if existing and (mode != "daily_practice" or existing["challenge_day"] == day):
                existing = self.expire(conn, dict(existing), now)
                if existing["status"] == "active":
                    return self.started(conn, existing, request_id, now)

            corpus = load_knowledge(self.version)
            game_id = str(uuid4())
            rules = self.rules
            challenge_day = day if mode.startswith("daily") else None
            if challenge_day:
                challenge = self.daily_row(conn, day)
                version, sequence, rules = challenge["data_version"], challenge["sequence"], challenge["rules"]
            else:
                version = corpus.version
                previous = conn.execute(
                    select(games.c.sequence, games.c.cursor)
                    .where(games.c.guest_id == player)
                    .order_by(games.c.created_at.desc())
                    .limit(8)
                )
                recent = {key for sequence, cursor in previous for key in sequence[: cursor + 1]}
                sequence = corpus.sequence(game_id, recent)
            game = {
                "id": game_id,
                "guest_id": player,
                "mode": mode,
                "official_day": day if mode == "daily" else None,
                "challenge_day": challenge_day,
                "data_version": version,
                "sequence": sequence,
                "rules": rules,
                "created_at": now,
                "deadline": None if mode == "practice" else now + rules["seconds"],
                "status": "active",
                "cursor": 0,
                "revision": 0,
                "ball": 25,
                "correct": 0,
                "wrong": 0,
                "accuracy": 0,
                "longest": 0,
                "best": None,
                "hail": 0,
                "remaining": rules["seconds"],
                "last": None,
                "pending": None,
                "share_id": None,
            }
            conn.execute(games.insert().values(**game))
            self.log_event(conn, now, "game_started")
            return self.started(conn, game, request_id, now)

    def started(self, conn, game, nonce, now):
        conn.execute(
            start_requests.insert().values(
                guest_id=game["guest_id"], nonce=nonce, game_id=game["id"], created_at=now
            )
        )
        return self.view(game, now)

    def state(self, player, game_id):
        with self.db.write() as conn:
            game = self.row(conn, player, game_id)
            now = self.clock()
            view = self.view(self.expire(conn, game, now), now)
            if view["result"] and game["mode"] == "unlimited":
                view["result"]["review"] = self.missed_questions(conn, game)
            return view

    def missed_questions(self, conn, game):
        corpus = load_knowledge(game["data_version"])
        query = (
            select(submissions.c.question_id)
            .where(submissions.c.game_id == game["id"], submissions.c.result.in_(("wrong", "skipped")))
            .order_by(submissions.c.revision)
            .limit(8)
        )
        return [self.examples(corpus, key) for key in conn.scalars(query)]

    @staticmethod
    def examples(corpus, question):
        q = corpus.questions[question]
        sample = sorted(q["answers"], key=corpus.rarity[question].get)[:4]
        return {
            "question": q["text"],
            "scope": q["scope"],
            "examples": [corpus.players[p]["name"] for p in sample],
        }

    def view(self, game, now):
        corpus = load_knowledge(game["data_version"])
        info = public_result(game)
        active = game["status"] == "active"
        question = None
        choices = None
        if active:
            prompt = corpus.questions[game["sequence"][game["cursor"]]]
            question = {k: prompt[k] for k in ("id", "text", "category", "difficulty", "scope")}
            if game["pending"]:
                choices = [self.candidate(corpus, pid) for pid in game["pending"]]
        return {
            **info,
            "id": game["id"],
            "revision": game["revision"],
            "question": question,
            "remaining": remaining(game, now),
            "serverTime": now,
            "deadline": game["deadline"],
            "playNumber": game["cursor"] + (1 if active else 0),
            "choices": choices,
            "hailAvailable": bool(question)
            and hail_available(game["rules"], game["correct"], game["ball"])
            and any(
                hail_candidate(game["rules"], corpus, question["id"], pid, rank)
                for pid, rank in corpus.rarity[question["id"]].items()
            ),
            "feedback": game["last"],
            "runoff": game["rules"]["runoff"],
            "result": None if active else result_summary(game),
        }

    @staticmethod
    def candidate(corpus, pid):
        p = corpus.players[pid]
        era = "–".join(str(year) for year in (p.get("firstSeason"), p.get("lastSeason")) if year)
        return {"id": pid, "name": p["name"], "detail": " · ".join(filter(None, (p["position"], era)))}

    def submit(self, player, payload, action):
        with self.db.write() as conn:
            game = self.row(conn, player, payload["gameId"])
            now = self.clock()
            self.expire(conn, game, now)
            saved = conn.execute(
                select(submissions.c.feedback, submissions.c.revision).where(
                    submissions.c.game_id == game["id"], submissions.c.nonce == payload["nonce"]
                )
            ).first()
            if saved:
                view = self.view(game, now)
                if game["revision"] == saved.revision:
                    view["feedback"] = saved.feedback
                return view
            if game["status"] != "active":
                return self.view(game, now)
            if payload["revision"] != game["revision"]:
                raise GameError("stale", "The drive advanced. Refreshing the current play.", 409)
            corpus = load_knowledge(game["data_version"])
            question = game["sequence"][game["cursor"]]
            revision = game["revision"] + 1
            pid = None
            if action == "clarify":
                pid = payload["playerId"]
                if pid not in (game["pending"] or ()):
                    raise GameError("invalid_choice", "Choose a player from the current list.")
            elif action == "answer":
                match = corpus.resolver.resolve(payload["answer"])
                if match.status == "ambiguous":
                    feedback = {"kind": "ambiguous", "message": "Which player did you mean?"}
                    self.change(conn, game, pending=list(match.ids), revision=revision, last=feedback)
                    self.record(conn, game, question, payload, now, feedback)
                    return self.view(game, now)
                if match.status == "incomplete":
                    feedback = {"kind": "needs_detail", "message": "Enter a more specific player name."}
                    self.change(conn, game, pending=None, revision=revision, last=feedback)
                    self.record(conn, game, question, payload, now, feedback)
                    return self.view(game, now)
                if match.status == "matched":
                    pid = match.ids[0]
            self.apply_play(conn, game, corpus, question, pid, payload, now, action, revision)
            return self.view(game, now)

    def apply_play(self, conn, game, corpus, question, pid, payload, now, action, revision):
        if pid and conn.scalar(
            select(submissions.c.player_id)
            .where(
                submissions.c.game_id == game["id"],
                submissions.c.player_id == pid,
                submissions.c.result == "correct",
            )
            .limit(1)
        ):
            feedback = {"kind": "duplicate", "message": "You already used that player on this drive."}
            self.change(conn, game, pending=None, revision=revision, last=feedback)
            self.record(conn, game, question, payload, now, feedback, pid)
            return

        play, rarity = score(game["rules"], corpus, question, pid, game["ball"], game["correct"])
        correct = game["correct"] + int(play["correct"])
        wrong = game["wrong"] + int(not play["correct"] and action != "skip")
        yards = play["play"]["yards"]
        feedback = {
            "kind": "correct" if play["correct"] else "skipped" if action == "skip" else "wrong",
            "play": play["play"],
            "name": play["matchedName"],
            "tier": play["rarity"],
        }
        if not play["correct"]:
            feedback["message"] = "Next question." if action == "skip" else "That answer doesn’t qualify."
        if game["mode"] == "practice":
            feedback["review"] = self.examples(corpus, question)

        best = game["best"]
        if rarity is not None and (not best or rarity > best["percentile"]):
            best = {"name": play["matchedName"], "tier": play["rarity"], "percentile": rarity}
        hail = play["rarity"] == "hail_mary"
        deadline = game["deadline"]
        if deadline is not None and not play["touchdown"]:
            deadline -= game["rules"]["runoff"]
        cursor = game["cursor"] + 1
        values = {
            "cursor": cursor,
            "revision": revision,
            "pending": None,
            "last": feedback,
            "ball": play["ballOn"],
            "deadline": deadline,
            "correct": correct,
            "wrong": wrong,
            "accuracy": correct / (correct + wrong) if correct + wrong else 0,
            "longest": max(game["longest"], yards),
            "best": best,
            "hail": int(hail),
        }
        if play["touchdown"]:
            self.finish(conn, game, "touchdown", now, **values)
        elif deadline is not None and deadline <= now:
            self.finish(conn, game, "time_expired", now, **values)
        elif cursor == len(game["sequence"]):
            self.finish(conn, game, "plays_used", now, **values)
        else:
            self.change(conn, game, **values)
        self.record(conn, game, question, payload, now, feedback, pid, rarity)
        if hail:
            self.log_event(conn, now, "hail_mary")

    @staticmethod
    def record(conn, game, question, payload, now, feedback, pid=None, rarity=None):
        conn.execute(
            submissions.insert().values(
                game_id=game["id"],
                nonce=payload["nonce"],
                revision=game["revision"],
                question_id=question,
                player_id=pid,
                result=feedback["kind"],
                yards=feedback.get("play", {}).get("yards", 0),
                rarity=rarity,
                recorded_at=now,
                feedback=feedback,
            )
        )
