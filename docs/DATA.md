# Football data

The release snapshot uses football facts from nflverse contributors. nflverse lists these three release datasets under CC BY 4.0, which permits sharing, adaptation and commercial use with attribution, a license link, and an indication of changes. The player catalog credits Pro Football Reference for draft facts, and Two Minute Drill credits PFR via nflverse. The snapshot omits logos, headshots, profile URLs, birth dates, play descriptions, and third-party charting data. [nflverse licensing](https://github.com/nflverse) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · [Player data sources](https://nflreadr.nflverse.com/reference/load_players.html)

| Input | Coverage and use | Asset updates in this snapshot |
|---|---|---|
| [Players release](https://github.com/nflverse/nflverse-data/releases/tag/players) | GSIS IDs, names, aliases, listed position, college and draft facts. Includes historical identities outside the playable period. | 2026-12-07 21:50:20 UTC |
| [Player summary statistics](https://github.com/nflverse/nflverse-data/releases/tag/stats_player) | 1999–2025 weekly player stats, regular-season rows. Used for team evidence, 100-yard games and season and career aggregates. | Assets updated between 2026-08-13 and 2026-12-01 UTC |
| [Play by play](https://github.com/nflverse/nflverse-data/releases/tag/pbp) | 1999–2025 regular-season TD passes with both player IDs present and the receiver credited as the scorer. | Assets updated between 2025-04-30 and 2026-12-04 UTC |

The manifest pins 55 exact URLs and SHA-256 digests. GitHub’s asset metadata independently matched 54 digests. The 1999 play-by-play asset has no published checksum, so the manifest records its locally computed digest. Its size matches the Release API.

## Normalization and checks

GSIS identifiers are player keys. Draft year, round and pick, declared position group, and listed college come from the player release. Team appearances require a regular-season weekly statistics row. Teams are indexed by franchise. The weekly and play-by-play tables map STL and LAR to LA, OAK to LV, and SD to LAC. Earlier cities count for the same franchise. Washington prompts use “Washington franchise.”

The import rejects duplicate player-game rows, verifies foreign keys, and requires at least eight distinct eligible players per question. The initial bank contains **2,161 questions** in nine families, retaining all **600 original prompt IDs**. It has **26,512 named player identities**, **11,746** of whom qualify for a question. The catalog contains **51,249 player-team-season associations**, **49,481 player-season statistic rows**, and **83,263 question-answer associations**. Answer sets range from **8 to 274** identities.

Weekly inputs support passing yards, passing touchdowns, interceptions thrown, rushing and receiving yards and touchdowns, receptions, sacks and defensive interceptions. The game aggregates regular-season totals and counts games with recorded stats. An identity can be recognized outside the covered gameplay evidence.

## Coverage limits

A player with no weekly stat line can lack a team association, particularly at offensive line and special teams positions. Career totals are partial when a career began before 1999. Prompts display the covered dates. Position and college metadata use upstream listed values. Draft metadata can be absent. Postseason, the 2026 season, awards, and rare lateral scoring constructions are out of scope for the initial snapshot.

## Regenerate and inspect

```bash
.venv/bin/python -m pip install -r requirements-data.txt
.venv/bin/python -m scripts.ingest --cache instance/nflverse --expected data/manifest.json
.venv/bin/flask --app app check-data
.venv/bin/python -m pytest -q tests/test_football.py
```

The pinned input cache is needed if upstream files have changed. To produce a new version, use a fresh cache directory and omit the expected-manifest argument. Compare family counts and spot-check franchise changes, traded players, milestone boundaries and TD pairs. The archive filename starts with the first 20 hexadecimal characters of the uncompressed database digest. Preserve previous catalog archives in deployed releases while games or daily rows reference them. Keep them available for rollback as well.
