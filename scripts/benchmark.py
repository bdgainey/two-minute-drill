"""Measure immutable catalog startup, sequence selection, scoring and local HTTP paths."""

import argparse
import json
from http.cookiejar import CookieJar
from statistics import median
from time import perf_counter
from urllib.request import HTTPCookieProcessor, Request, build_opener
from uuid import uuid4

from drill.knowledge import current_version, load_knowledge
from drill.scoring import DEFAULT_RULES, score


def measure(action, runs):
    times = []
    for i in range(runs):
        before = perf_counter()
        action(i)
        times.append((perf_counter() - before) * 1000)
    return {
        "count": runs,
        "p50_ms": round(median(times), 3),
        "p95_ms": round(sorted(times)[int(0.95 * (runs - 1))], 3),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", help="Base URL of a disposable local test service")
    args = parser.parse_args()
    before = perf_counter()
    corpus = load_knowledge(current_version())
    result = {"catalog_startup_ms": round((perf_counter() - before) * 1000, 2)}
    qid = "td-00-0033873"
    pid = "00-0030506"
    result["daily_question_selection"] = measure(lambda i: corpus.sequence(f"benchmark-{i}"), 300)
    result["score"] = measure(lambda _: score(DEFAULT_RULES, corpus, qid, pid, 25, 0), 1000)

    if args.url:

        def fetch(opener, path, payload=None):
            data = json.dumps(payload).encode() if payload is not None else None
            headers = {"Content-Type": "application/json"} if data else {}
            with opener.open(Request(args.url + path, data=data, headers=headers), timeout=8) as response:
                body = response.read()
                return json.loads(body) if path.startswith("/api/") else body

        clients = [build_opener(HTTPCookieProcessor(CookieJar())) for _ in range(10)]
        for client in clients:
            fetch(client, "/api/daily")
        drives = []

        def start(i):
            drives.append(fetch(clients[i], "/api/game/start", {"mode": "practice", "requestId": str(uuid4())}))

        def play(i):
            client = clients[i % len(clients)]
            game = drives[i % len(drives)]
            payload = {
                "gameId": game["id"],
                "revision": game["revision"],
                "nonce": str(uuid4()),
                "answer": "Fake Player",
            }
            drives[i % len(drives)] = fetch(client, "/api/game/answer", payload)

        result["http_start"] = measure(start, len(clients))
        result["http_answer"] = measure(play, 50)
        result["http_leaderboard"] = measure(lambda i: fetch(clients[i % 10], "/api/leaderboard/daily"), 30)
        assets = (
            "/",
            "/static/css/style.css",
            "/static/js/api.js",
            "/static/js/game.js",
            "/static/js/field.js",
            "/static/fonts/barlow-condensed-700.woff2",
        )
        result["initial_asset_bytes"] = sum(len(fetch(clients[0], asset)) for asset in assets)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
