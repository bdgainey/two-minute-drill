"""Application configuration and production startup requirements."""

import json
import os
from urllib.parse import urlsplit

from .scoring import DEFAULT_RULES


def configuration(instance):
    production = os.getenv("APP_ENV") == "production"
    site = os.getenv("PUBLIC_URL", "").rstrip("/")
    secret = os.getenv("SECRET_KEY", "")
    database = os.getenv("DATABASE_URL", "")
    proxy_hops = int(os.getenv("PROXY_HOPS", "0"))
    public = urlsplit(site)
    if site and (
        public.scheme not in {"https", "http"}
        or not public.hostname
        or public.path
        or public.username
        or public.query
        or public.fragment
    ):
        raise RuntimeError("PUBLIC_URL must be an origin such as https://example.com.")
    if production and (len(secret) < 32 or public.scheme != "https" or not database):
        raise RuntimeError("Production requires SECRET_KEY, HTTPS PUBLIC_URL and DATABASE_URL.")
    rules = DEFAULT_RULES | json.loads(os.getenv("GAME_RULES", "{}"))
    if (
        set(rules) != set(DEFAULT_RULES)
        or not 0 < rules["seconds"] <= 300
        or not 0 < rules["runoff"] < rules["seconds"]
        or not 0 < rules["commonBelow"] < rules["rareFrom"] < rules["hailFrom"] <= 1
        or rules["hailMinAnswers"] < 8
        or rules["hailMinCorrect"] < 1
        or not 1 <= rules["hailMinDistance"] <= 75
        or rules["hailMinProminence"] < 0
    ):
        raise RuntimeError("Invalid GAME_RULES configuration.")
    return {
        "SECRET_KEY": secret or "two-minute-drill-local-only",
        "DATABASE_URL": database or f"sqlite:///{instance}/game.sqlite3",
        "PRODUCTION": production,
        "PUBLIC_URL": site,
        "PROXY_HOPS": proxy_hops,
        "FEEDBACK_URL": os.getenv("FEEDBACK_URL", "https://github.com/bdgainey/two-minute-drill/issues"),
        "MAX_CONTENT_LENGTH": 4096,
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SECURE": production,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_NAME": "__Host-tmd" if production else "tmd",
        "PERMANENT_SESSION_LIFETIME": 365 * 24 * 3600,
        "SESSION_REFRESH_EACH_REQUEST": False,
        "GAME_RULES": rules,
        "TRUSTED_HOSTS": ([public.hostname] + os.getenv("ADDITIONAL_HOSTS", "").split())
        if production
        else None,
    }
