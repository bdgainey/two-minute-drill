# Application API

Game requests use same-origin JSON and a server-generated guest cookie. Identifiers use canonical UUIDv4 strings. POST bodies allow specified fields and a maximum body size of 4 KB.

| Method and path | Input and response |
|---|---|
| POST /api/game/start | Mode and requestId. Modes are daily, unlimited, practice, and daily_practice. Starts or resumes a drive and returns private game state. |
| GET /api/game/state?id=UUID | Current question when active, scores, spot, timing, revision and feedback. |
| POST /api/game/answer | gameId, nonce, revision, and answer. May return a neutral candidate list. |
| POST /api/game/clarify | gameId, nonce, revision, and a playerId from the pending choices. |
| POST /api/game/skip | gameId, nonce and revision. Advances the question and applies runoff when timed. |
| GET /api/game/results?id=UUID | Completed drive detail. Unlimited results can show missed-question examples. |
| POST /api/game/share | gameId for a completed owned drive. Returns a public share ID and non-spoiler summary. |
| GET /api/daily | UTC date, challenge number, next reset time, and guest status. |
| GET /api/leaderboard/daily | Optional day in YYYY-MM-DD and page number. Twenty rows per page. |
| GET /api/player/stats | Private lifetime totals, current streak and personal best results. |
| POST /api/player/profile | displayName of 2–24 supported characters. Null or empty hides leaderboard entries. |
| GET /api/health and GET /api/ready | Process liveness and database and catalog readiness. |

The clock fields serverTime and deadline are Unix seconds. Remaining time is null while untimed practice is active. Revision changes on each recorded mutation. Retry with the same nonce after a lost response. A stale competing mutation receives HTTP 409. An expired or completed game returns final state without scoring further submissions. Practice examples appear after resolving a play.

Errors use `{"error":{"code":"invalid_request","message":"…"}}`. Invalid input yields 400, cross-origin writes 403, unavailable private drives 404, conflicts 409, oversized bodies 413, wrong content type 415, throttling 429, and readiness failure 503. Public shares use separate random IDs and expose outcome and totals.
