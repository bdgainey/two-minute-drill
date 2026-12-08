"""Flask app factory and server-rendered entry points."""

import json
import time
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, Response, jsonify, redirect, render_template, request, url_for
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from drill.api import api, uuid
from drill.cards import card
from drill.config import configuration
from drill.db import Database, limits, start_requests
from drill.game import GameError, GameService
from drill.knowledge import current_version, load_knowledge
from drill.players import PlayerService


def create_app(config=None):
    app = Flask(__name__)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    app.config.update(configuration(app.instance_path))
    app.config.update(config or {})
    if app.config["PROXY_HOPS"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=app.config["PROXY_HOPS"], x_proto=app.config["PROXY_HOPS"])

    database = Database(app.config["DATABASE_URL"])
    version = current_version()
    if app.config.get("AUTO_MIGRATE", not app.config["PRODUCTION"]):
        database.migrate()
    game = GameService(database, version, app.config.get("CLOCK", time.time), app.config["GAME_RULES"])
    app.extensions.update(gameplay=game, players=PlayerService(game))
    app.register_blueprint(api)

    @app.before_request
    def canonical_host():
        origin = app.config["PUBLIC_URL"]
        if (
            app.config["PRODUCTION"]
            and origin
            and request.host != urlsplit(origin).netloc
            and request.endpoint in {"index", "share_page", "share_image", "sitemap", "robots"}
        ):
            return redirect(origin + request.full_path.removesuffix("?"), code=308)
        return None

    @app.cli.command("migrate")
    def migrate():
        database.migrate()
        print("Schema is current.")

    @app.cli.command("check-data")
    def check_data():
        corpus = load_knowledge(version)
        print(f"Snapshot {version}: {len(corpus.players):,} players, {len(corpus.questions):,} questions.")

    @app.cli.command("maintenance")
    def maintenance():
        now = game.clock()
        with database.write() as conn:
            game.sweep_expired(conn, now)
            conn.execute(limits.delete().where(limits.c.window < now - 3600))
            conn.execute(start_requests.delete().where(start_requests.c.created_at < now - 604800))

    def site_url():
        return app.config["PUBLIC_URL"] or request.url_root.rstrip("/")

    def render(shared=None, status=200):
        default_title = "Two Minute Drill · Daily Football Trivia"
        default_description = (
            "Two minutes. 75 yards. Name NFL players to move the chains in a daily football trivia game."
        )
        segment = url_for("share_page", token=request.view_args["token"]) if shared else "/"
        title = default_title
        if shared:
            title = (
                "Touchdown! · Two Minute Drill"
                if shared["status"] == "touchdown"
                else "Final Drive · Two Minute Drill"
            )
        feedback = app.config["FEEDBACK_URL"]
        if urlsplit(feedback).scheme != "https":
            feedback = ""
        return render_template(
            "index.html",
            title=title,
            description=default_description,
            canonical=site_url() + segment,
            rules=app.config["GAME_RULES"],
            image=site_url()
            + (
                url_for("share_image", token=request.view_args["token"])
                if shared
                else url_for("static", filename="social.png")
            ),
            shared=shared,
            feedback_url=feedback,
            error=status == 404,
        ), status

    @app.get("/")
    def index():
        return render()

    @app.get("/r/<token>")
    def share_page(token):
        try:
            shared = app.extensions["players"].shared(uuid(token))
        except GameError:
            return render(status=404)
        return render(shared)

    @lru_cache(maxsize=64)
    def cached_card(token):
        return card(app.extensions["players"].shared(token))

    @app.get("/r/<token>/card.png")
    def share_image(token):
        return Response(cached_card(uuid(token)), mimetype="image/png")

    @app.get("/robots.txt")
    def robots():
        return Response(
            f"User-agent: *\nDisallow: /api/\nSitemap: {site_url()}/sitemap.xml\n",
            mimetype="text/plain",
        )

    @app.get("/sitemap.xml")
    def sitemap():
        from markupsafe import escape

        return Response(
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            f"<url><loc>{escape(site_url())}/</loc></url></urlset>",
            mimetype="application/xml",
        )

    @app.errorhandler(GameError)
    def game_error(error):
        return jsonify(error={"code": error.code, "message": str(error)}), error.status

    @app.errorhandler(HTTPException)
    def http_error(error):
        if request.path.startswith("/api/"):
            return jsonify(
                error={"code": error.name.lower().replace(" ", "_"), "message": error.description}
            ), error.code
        return error

    @app.errorhandler(Exception)
    def unexpected(error):
        app.logger.error(
            json.dumps(
                {
                    "event": "application_error",
                    "route": request.endpoint,
                    "exception": type(error).__name__,
                    "time": datetime.now().astimezone().isoformat(),
                }
            )
        )
        return jsonify(error={"code": "server_error", "message": "The game is temporarily unavailable."}), 500

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if app.config["PRODUCTION"]:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        if request.path.startswith(("/api/", "/r/")):
            response.headers["X-Robots-Tag"] = "noindex"
            response.headers["Cache-Control"] = (
                "public, max-age=86400"
                if request.endpoint == "share_image" and response.status_code == 200
                else "no-store"
            )
        return response

    return app
