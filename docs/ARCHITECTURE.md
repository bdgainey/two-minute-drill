# Architecture

```mermaid
flowchart LR
  B[Browser forms and canvas] -->|Same-origin JSON| F[Flask API]
  F --> G[Transactional game service]
  F --> P[Player records and leaderboard]
  G --> R[Name resolver and scoring]
  G --> D[(SQLite locally or PostgreSQL)]
  P --> D
  N[nflverse files] --> I[Offline import and question validation]
  I --> S[(Versioned SQLite football catalog)]
  S --> R
```

Flask renders the home page and unlisted public result pages. The browser projects the countdown using server timestamps. It stores a drive ID locally for refresh recovery and the current mutation nonce in tab storage for retries. The canvas draws formations and animates the server-selected play. Text describes the scoreboard, position and gains. Reduced-motion mode advances without playing the animation.

## Application database

The Flask API validates JSON fields, identifiers and ownership. SQLAlchemy uses a row lock on games in PostgreSQL and an immediate write transaction in SQLite. Starts lock the guest row. A unique constraint allows one official drive per guest and date. A play updates the game and records its submission together. A repeated nonce returns authoritative state, with its original feedback if the revision is still current.

| Table | Purpose |
|---|---|
| schema_versions | Migration revision. PostgreSQL migrations take an advisory lock. |
| guests | Server-generated credential subject and optional display name. |
| daily_challenges | UTC date, pinned question order, catalog and rules. |
| games | Ownership, status, clock, position, totals, current feedback and question index. |
| start_requests and submissions | Idempotency, revisions, accepted identity and play history. |
| analytics and rate_limits | Anonymous daily event counts and request budgets. |

Foreign keys cover guest, challenge and game relationships. Indexes support history, daily ranking, expiration, accepted-player lookup and rate-limit cleanup. Public results have separate UUIDs. The football database uses separate player, alias, team, team history, appearance, season, career stats, template, question and answer tables. The application opens the content-addressed artifact once per version and warms in-memory indexes for the hot path.

## State and timing

```mermaid
stateDiagram-v2
  [*] --> Active: Start drive
  Active --> Active: Correct, miss, skip or duplicate
  Active --> Clarification: Multiple plausible identities
  Clarification --> Active: Choose, edit or skip
  Clarification --> TimeExpired: Deadline
  Active --> Touchdown: Ball reaches 100
  Active --> TimeExpired: Deadline or runoff
  Active --> PlaysUsed: Practice question limit
```

The ball starts at 25 with scores 17–21. A play can score if the server clock read immediately after acquiring the game lock precedes the deadline. A touchdown takes precedence over runoff. Other resolved plays advance the question and apply runoff. A clarification or duplicate leaves the question and deadline unchanged, and wall time keeps moving. Practice has no deadline and up to 36 prompts. Expired drives finalize on relevant reads or maintenance.

## Daily competition

UTC date seeds the sequence. The first start persists that day’s sequence, scoring rules and catalog. Further ranked starts return the same drive. Unranked daily replay has a separate row and begins after the official drive finishes. Unlimited mode excludes prompts from recent drives when the family pool allows. The selection pattern alternates difficulty and prefers a different family on consecutive plays.

The leaderboard orders by field position, time remaining, accuracy, completion timestamp and stable ID. A touchdown always ranks ahead of a loss. Entries require an opted-in display name and at least one resolved play. Daily streaks use completed ranked drives on consecutive UTC dates.

See [AI_ARCHITECTURE.md](AI_ARCHITECTURE.md) for the resolver and scoring, [DATA.md](DATA.md) for the import, and [DEPLOYMENT.md](DEPLOYMENT.md) for the production topology.
