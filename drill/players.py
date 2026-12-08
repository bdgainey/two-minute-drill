"""Player history, daily standings, and intentionally public result summaries."""

from datetime import date, timedelta
from uuid import uuid4

from sqlalchemy import case, func, select

from .db import games, guests
from .game import GameError, challenge_info, day_at, public_result


def ranking():
    return (
        games.c.ball.desc(),
        games.c.remaining.desc(),
        games.c.accuracy.desc(),
        games.c.finished_at,
        games.c.id,
    )


class PlayerService:
    def __init__(self, gameplay):
        self.gameplay = gameplay
        self.db, self.clock = gameplay.db, gameplay.clock

    def register(self, player):
        with self.db.write() as conn:
            statement = self.db.upsert(guests).values(id=player, created_at=self.clock())
            conn.execute(statement.on_conflict_do_nothing(index_elements=[guests.c.id]))

    def name(self, player, value):
        with self.db.write() as conn:
            conn.execute(guests.update().where(guests.c.id == player).values(display_name=value))

    def daily_status(self, player):
        now = self.clock()
        day = day_at(now).isoformat()
        with self.db.write() as conn:
            self.gameplay.sweep_expired(conn, now, player=player)
            current = conn.execute(
                select(games.c.id, games.c.status).where(
                    games.c.guest_id == player, games.c.official_day == day
                )
            ).first()
        return {
            **challenge_info(day),
            "serverTime": now,
            "gameId": current.id if current else None,
            "status": current.status if current else "not_started",
        }

    def leaderboard(self, day, page, size=20):
        now = self.clock()
        with self.db.write() as conn:
            self.gameplay.sweep_expired(conn, now, day=day)
            eligible = games.join(guests, games.c.guest_id == guests.c.id)
            matches = (
                games.c.official_day == day,
                games.c.finished_at.is_not(None),
                guests.c.display_name.is_not(None),
                games.c.cursor > 0,
            )
            total = conn.scalar(select(func.count()).select_from(eligible).where(*matches))
            rows = conn.execute(
                select(games, guests.c.display_name)
                .select_from(eligible)
                .where(*matches)
                .order_by(*ranking())
                .offset((page - 1) * size)
                .limit(size)
            ).mappings()
            standings = [
                {
                    "rank": (page - 1) * size + i,
                    "name": row["display_name"],
                    "yards": row["ball"] - 25,
                    "touchdown": row["status"] == "touchdown",
                    "remaining": row["remaining"],
                    "accuracy": round(row["accuracy"] * 100),
                }
                for i, row in enumerate(rows, 1)
            ]
        return {**challenge_info(day), "page": page, "hasMore": total > page * size, "entries": standings}

    def stats(self, player):
        now = self.clock()
        today = day_at(now)
        criteria = (
            games.c.guest_id == player,
            games.c.finished_at.is_not(None),
            games.c.mode.in_(("daily", "unlimited")),
            games.c.cursor > 0,
        )
        with self.db.write() as conn:
            self.gameplay.sweep_expired(conn, now, player=player)
            sums = (
                conn.execute(
                    select(
                        func.count().label("games"),
                        func.sum(case((games.c.status == "touchdown", 1), else_=0)).label("wins"),
                        func.sum(games.c.ball - 25).label("yards"),
                        func.sum(games.c.correct).label("correct"),
                        func.max(games.c.longest).label("longest"),
                        func.sum(games.c.hail).label("hailMarys"),
                    ).where(*criteria)
                )
                .mappings()
                .one()
            )
            days = conn.scalars(
                select(games.c.official_day)
                .where(*criteria, games.c.official_day.is_not(None))
                .order_by(games.c.official_day)
            ).all()
            best = conn.execute(select(games).where(*criteria).order_by(*ranking()).limit(1)).mappings().first()
            daily_best = (
                conn.execute(
                    select(games)
                    .where(*criteria, games.c.official_day.is_not(None))
                    .order_by(*ranking())
                    .limit(1)
                )
                .mappings()
                .first()
            )
            name = conn.scalar(select(guests.c.display_name).where(guests.c.id == player))
        streak, longest_streak = streaks(days, today)
        metrics = {key: value or 0 for key, value in sums.items()}
        count = metrics["games"]
        return {
            **metrics,
            "streak": streak,
            "longestStreak": longest_streak,
            "displayName": name,
            "winPercentage": round(100 * metrics["wins"] / count) if count else 0,
            "averageYards": round(metrics["yards"] / count, 1) if count else 0,
            "averageCorrect": round(metrics["correct"] / count, 1) if count else 0,
            "best": record(best),
            "dailyBest": record(daily_best),
        }

    def share(self, player, game_id):
        with self.db.write() as conn:
            game = self.gameplay.row(conn, player, game_id)
            now = self.clock()
            self.gameplay.expire(conn, game, now)
            if game["status"] == "active":
                raise GameError("active", "Finish the drive before sharing it.", 409)
            if not game["share_id"]:
                self.gameplay.change(conn, game, share_id=str(uuid4()))
                self.gameplay.log_event(conn, now, "share_created")
            return {"shareId": game["share_id"], **public_result(game)}

    def shared(self, share_id):
        with self.db.engine.connect() as conn:
            game = conn.execute(select(games).where(games.c.share_id == share_id)).mappings().first()
        if not game:
            raise GameError("not_found", "That result could not be found.", 404)
        return public_result(game)


def record(game):
    if not game:
        return None
    result = public_result(game)
    return {"gameId": game["id"], **result, "elapsed": round(game["rules"]["seconds"] - result["remaining"], 1)}


def streaks(days, today):
    current = longest = 0
    previous = None
    for value in days:
        day = date.fromisoformat(value)
        current = current + 1 if previous and (day - previous).days == 1 else 1
        longest = max(longest, current)
        previous = day
    if not previous or today - previous > timedelta(days=1):
        current = 0
    return current, longest
