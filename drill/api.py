"""Same-origin API with guest isolation and validated mutation contracts."""

import hashlib
import hmac
import re
import unicodedata
from datetime import date
from uuid import UUID, uuid4

from flask import Blueprint, current_app, g, jsonify, request, session
from sqlalchemy import select

from .db import guests, limits
from .game import EPOCH, MODES, GameError, day_at

api = Blueprint("api", __name__, url_prefix="/api")
NAME_CHARS = " ._'’-"
RATE_LIMITS = {"start": (12, 60), "play": (75, 300), "read": (150, 60), "profile": (12, 300), "share": (15, 60)}
PLAYER_ID = re.compile(r"^[A-Z0-9-]{3,24}$")


def services():
    return current_app.extensions["gameplay"], current_app.extensions["players"]


def guest():
    service, players = services()
    if "guest" in session:
        player_id = session["guest"]
        with service.db.engine.connect() as conn:
            if conn.scalar(select(guests.c.id).where(guests.c.id == player_id)):
                return player_id
    player_id = str(uuid4())
    players.register(player_id)
    session.clear()
    session.permanent = True
    session["guest"] = player_id
    return player_id


def throttle(scope, player=None):
    service, _ = services()
    if current_app.config.get("DISABLE_RATE_LIMIT"):
        return
    limit, seconds = RATE_LIMITS[scope]
    window = int(service.clock()) // seconds * seconds
    secret = current_app.secret_key.encode()
    address = request.remote_addr or "unknown"
    # Per-window salt makes stored address hashes unlinkable across windows.
    address_id = hmac.new(secret, f"{window}:{address}".encode(), hashlib.sha256).hexdigest()[:32]
    buckets = [(f"{scope}:ip:{address_id}", limit * 8)]
    if player:
        buckets.append((f"{scope}:guest:{player}", limit))
    blocked = False
    with service.db.write() as conn:
        for bucket, maximum in buckets:
            statement = service.db.upsert(limits).values(bucket=bucket, window=window, hits=1)
            hits = conn.scalar(
                statement.on_conflict_do_update(
                    index_elements=[limits.c.bucket, limits.c.window], set_={"hits": limits.c.hits + 1}
                ).returning(limits.c.hits)
            )
            blocked |= hits > maximum
    if blocked:
        raise GameError("rate_limit", "Too many requests. Try again shortly.", 429)


@api.before_request
def authorize():
    if request.endpoint in ("api.health", "api.ready"):
        return
    if request.method == "POST":
        expected = current_app.config["PUBLIC_URL"] or request.host_url.rstrip("/")
        origin = request.headers.get("Origin")
        if (origin and origin != expected) or request.headers.get("Sec-Fetch-Site") == "cross-site":
            raise GameError("forbidden", "This action must come from the game page.", 403)
        if not request.is_json:
            raise GameError("invalid_request", "Send a JSON request.", 415)
    scope = {
        "api.start": "start",
        "api.answer": "play",
        "api.clarify": "play",
        "api.skip": "play",
        "api.profile": "profile",
        "api.share": "share",
    }.get(request.endpoint, "read")
    if "guest" not in session:
        throttle(scope)
        g.player = guest()
    else:
        g.player = guest()
        throttle(scope, g.player)


def body(required):
    data = request.get_json()
    if not isinstance(data, dict) or set(data) != set(required):
        raise GameError("invalid_request", "The request fields are invalid.")
    return data


def uuid(value):
    try:
        parsed = UUID(value)
        if parsed.version == 4 and str(parsed) == value:
            return value
    except (ValueError, TypeError, AttributeError):
        pass
    raise GameError("invalid_id", "That identifier is invalid.")


def person_name(value):
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise GameError("invalid_name", "Enter a display name between 2 and 24 characters.")
    clean = " ".join(part for part in unicodedata.normalize("NFC", value).split(" ") if part)
    if (
        not 2 <= len(clean) <= 24
        or not any(char.isalnum() for char in clean)
        or not all(char.isalnum() or char in NAME_CHARS for char in clean)
    ):
        raise GameError(
            "invalid_name", "Use 2–24 letters, digits, spaces, apostrophes, periods, hyphens or underscores."
        )
    return clean


@api.get("/health")
def health():
    return {"status": "ok"}


@api.get("/ready")
def ready():
    from sqlalchemy import text

    from .knowledge import load_knowledge

    game, _ = services()
    try:
        with game.db.engine.connect() as conn:
            conn.execute(text("SELECT version FROM schema_versions")).scalar_one()
        return {"status": "ready", "dataVersion": load_knowledge(game.version).version}
    except Exception:
        current_app.logger.exception("readiness_failed")
        return {"status": "unavailable"}, 503


@api.post("/game/start")
def start():
    data = body(("mode", "requestId"))
    if data["mode"] not in MODES:
        raise GameError("invalid_mode", "Choose an available game mode.")
    game, _ = services()
    return game.start(g.player, data["mode"], uuid(data["requestId"]))


@api.get("/game/state")
def state():
    game, _ = services()
    return game.state(g.player, uuid(request.args.get("id")))


@api.get("/game/results")
def results():
    result = state()["result"]
    if result is None:
        raise GameError("active", "Your drive is still going.", 409)
    return result


def submit(action):
    field = {"answer": "answer", "clarify": "playerId"}.get(action)
    data = body(["gameId", "nonce", "revision"] + ([field] if field else []))
    uuid(data["gameId"])
    uuid(data["nonce"])
    if type(data["revision"]) is not int or not 0 <= data["revision"] < 500:
        raise GameError("invalid_revision", "The play number is invalid.")
    if action == "answer":
        answer = data["answer"]
        if (
            not isinstance(answer, str)
            or not 1 <= len(answer.strip()) <= 80
            or len(answer) > 80
            or any(unicodedata.category(char).startswith("C") for char in answer)
        ):
            raise GameError("invalid_answer", "Enter a player name up to 80 characters.")
    if action == "clarify" and (
        not isinstance(data["playerId"], str) or not PLAYER_ID.fullmatch(data["playerId"])
    ):
        raise GameError("invalid_choice", "Choose a player from the current list.")
    game, _ = services()
    return game.submit(g.player, data, action)


@api.post("/game/answer")
def answer():
    return submit("answer")


@api.post("/game/clarify")
def clarify():
    return submit("clarify")


@api.post("/game/skip")
def skip():
    return submit("skip")


@api.get("/daily")
def daily():
    _, player = services()
    return player.daily_status(g.player)


@api.get("/leaderboard/daily")
def leaderboard():
    game, player = services()
    today = day_at(game.clock())
    try:
        day = date.fromisoformat(request.args.get("day", today.isoformat()))
        page = int(request.args.get("page", "1"))
        if not EPOCH <= day <= today or not 1 <= page <= 100:
            raise ValueError
    except ValueError as error:
        raise GameError("invalid_page", "Choose a valid leaderboard date and page.") from error
    return player.leaderboard(day.isoformat(), page)


@api.get("/player/stats")
def stats():
    _, player = services()
    return player.stats(g.player)


@api.post("/player/profile")
def profile():
    _, player = services()
    value = person_name(body(("displayName",))["displayName"])
    player.name(g.player, value)
    return jsonify(displayName=value)


@api.post("/game/share")
def share():
    _, players = services()
    return players.share(g.player, uuid(body(("gameId",))["gameId"]))
