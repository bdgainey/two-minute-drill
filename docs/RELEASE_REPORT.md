# Engineering release report

## Status

Two Minute Drill has an integrated, deployable release candidate. Its home page, timed drive, untimed practice, official daily attempt, and result flow run against verified football data. Public hosting and the domain remain owner-controlled. There is no automatic deployment.

The local starting point was a Flask template route, a timed frontend mock with five answers, a standalone rarity function, and 600 unverified prompt definitions. The code starts from upstream main at a603dbc, including the merged contributor typo work. The release retains the Canvas animations, the original prompt IDs, the short-gain and deep-pass bands, and the deletion-index idea. [Repository assessment](REPOSITORY_ASSESSMENT.md)

## Product

Daily Drive freezes question order and rules at challenge creation and locks the official result to the first drive. Subsequent replays are unranked. Unlimited rotates categories and avoids recently encountered prompts. Practice offers examples after each play without the clock. The scoreboard, clock, position and scoring are authoritative on the server. Explicit player choices distinguish identical names. Refreshes resume a drive and failed answer responses can be retried using the saved nonce.

The site includes an original football diagram, broadcast-inspired scoreboard, mobile entry form, accessible game feedback, keyboard operation, reduced motion, statistics, a daily leaderboard and link cards. A share card shows only the result. An opted-in display name enables leaderboard placement. Guests need no login.

| Desktop | Mobile |
|---|---|
| [Landing page](screenshots/desktop-landing.png) | [Landing page](screenshots/mobile-landing.png) |
| [Drive](screenshots/desktop-drive.png) | [Drive](screenshots/mobile-drive.png) |
| [Touchdown](screenshots/desktop-touchdown.png) | |

## Engineering and data

The Flask service has a versioned read-only SQLite football database and a separate transactional gameplay database. SQLite runs locally and PostgreSQL runs in the container setup. The schema covers guest sessions, frozen daily challenges, games, submissions, shares, rate windows and aggregate counts. The catalog contains 2,161 playable questions, all 600 original prompt IDs, and 26,512 named identities. 11,746 of those identities can answer at least one current question. Exact, normalized, alias, fuzzy and ambiguity handling go through canonical IDs before eligibility checks. Scoring uses career and game-stat prominence ranks as estimates. The release retains the Hail Mary and documents its thresholds. [Architecture](ARCHITECTURE.md) · [Data](DATA.md) · [AI architecture](AI_ARCHITECTURE.md)

## Verification

The release suite passed 54 tests, including eight Chromium browser cases. PostgreSQL ran the 46 non-browser tests. The suite covers football evidence, spellings, alias conflicts, rarity, Hail Mary, question selection, API input, cross-origin protection, rate limits, concurrent scoring, expiry, leaderboard, and persistence. Browser tests exercise winning, expiry, refresh, loss of an answer response, clipboard sharing, keyboard navigation, and five phone or tablet sizes. WebKit smoke covers keyboard, mobile submission and the native-share payload. The native share sheet itself was emulated. The Docker production configuration passed readiness, alternate port binding, Host validation, secure cookie and HSTS checks, and persistence across a restart. The Python dependency audit reported no known vulnerabilities.

Held-out name accuracy reached **88.52%** compared with **47.54%** for canonical exact matching. The resolver’s warm p95 was **8.61 µs**, and the local HTTP answer p95 was **9.26 ms**. Based on simulation, the original ten-second runoff was reduced to five seconds. Simulations modeled player behavior and cannot substitute for playtest data. [Evaluation and benchmarks](EVALUATION.md)

## Git milestones

The release branch is `production/two-minute-drill`. It is based on upstream main at a603dbc. The review commits include baseline assessment, the indexed data and resolver, authoritative gameplay, and release automation and documentation.

## Launch and owner decisions

Run the game with `make setup && make run`, or `docker compose up --build --wait` for Gunicorn and PostgreSQL. For public hosting, the deployment guide lists exact environment variables, health checks, PostgreSQL provisioning, HTTPS, backups, and rollback. Start with one web service and one database in the same region. The owner needs to select the plan and domain, review the pull request, and authorize public deployment. Confirm the feedback destination and retention policy before launch. [Deployment runbook](DEPLOYMENT.md)

## Remaining limits

Weekly player statistics can miss players without a recorded stat line. The question bank covers 1999–2025 regular seasons and has no award questions. The resolver rejects multi-edit inputs and lacks some informal nicknames. Empirical rarity has offline smoothing and awaits real traffic before use. Guest-based daily competition cannot fully prevent duplicate identities or outside research. Tests used desktop and mobile emulation. Live phones, human playtesting, and hosting traffic have not been measured. Optional accounts and future game modes are scoped in the roadmap. [Security](SECURITY.md) · [Product roadmap](PRODUCT_ROADMAP.md)
