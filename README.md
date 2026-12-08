# Two Minute Drill

Two minutes, 75 yards, down 21–17. Name an eligible NFL player to move the ball. Familiar answers gain 5–10 yards, rarer answers can go for 35, and a qualifying long shot can win on a Hail Mary.

- **Daily Drive** gives everyone the same question order and scoring rules. The first drive counts, unranked replays follow, and the challenge resets at 00:00 UTC.
- **Unlimited Play** rotates through new questions and categories.
- **Practice** has no game clock and offers eligible answer examples after each question.

Guests can play immediately. A cookie keeps your drives, streaks and personal records in the same browser. Use each player once per drive. Non-scoring plays, misses and skips run five seconds off by default. The clock keeps running while you type and while the play animates.

![Two Minute Drill landing page](docs/screenshots/desktop-landing.png)

## Run locally

Python 3.12 is required. Node is needed only for JavaScript syntax checks.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/flask --app app migrate
.venv/bin/flask --app app check-data
.venv/bin/flask --app app run
```

Open [the local game](http://127.0.0.1:5000). The checked-in SQLite football catalog contains 2,161 questions and 26,512 player identities. Game data is saved separately in `instance/game.sqlite3`.

```bash
docker compose up --build --wait
curl -fsS http://127.0.0.1:8080/api/ready
```

Compose runs Gunicorn and PostgreSQL. The database lives in a named volume. The Compose app port binds to loopback.

## Contribute

Use an isolated test database, keep the production question answers on the server, and add a regression test for gameplay changes. Submit changes through a topic branch and pull request.

```bash
make setup
make lint
make test
make evaluate
make simulate
```

For Playwright on Linux with missing system libraries, run `.venv/bin/python -m playwright install --with-deps chromium`. To regenerate a licensed source snapshot, run `make ingest` and review the provenance and validation in [DATA.md](docs/DATA.md).

## Stack and release

Flask, Gunicorn, SQLAlchemy, PostgreSQL in production, SQLite locally, RapidFuzz, and vanilla JavaScript with a Canvas football field. The read-only football catalog is a separate indexed SQLite database. Gameplay requires no live football feed or LLM.

- [Architecture and state transitions](docs/ARCHITECTURE.md)
- [API](docs/API.md)
- [Football data and attribution](docs/DATA.md)
- [Name recognition and rarity](docs/AI_ARCHITECTURE.md)
- [Measured evaluation and simulations](docs/EVALUATION.md)
- [Security](docs/SECURITY.md)
- [Deploy, back up and roll back](docs/DEPLOYMENT.md)
- [Product roadmap](docs/PRODUCT_ROADMAP.md)

Two Minute Drill is an independent football trivia game with no NFL affiliation. Football facts were adapted from [nflverse contributors](https://github.com/nflverse/nflverse-data) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Draft facts in the player catalog are credited to Pro Football Reference via nflverse. The Barlow Condensed font is covered by the bundled [SIL Open Font License](static/fonts/OFL.txt).
