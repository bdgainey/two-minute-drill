# Security and privacy

A signed persistent guest cookie identifies a server-generated guest record. Production cookies use the `__Host-` prefix with Secure, HttpOnly and SameSite=Lax. Keep the secret stable across deployments. Rotation invalidates guest sessions. Owner checks apply to every private drive route. Public shares have separate random IDs.

Mutations require JSON and known fields. The API rejects foreign origins and cross-site browser requests and sends no cross-origin credentials. Bounds cover request size, name length, control characters, identifiers, dates, pages and revisions. Jinja escapes output, and browser text uses textContent. SQLAlchemy binds query parameters. Display names permit letters, digits and selected punctuation.

Game locks, revision checks, the deadline, a unique official attempt and nonce constraints protect scoring. Leaderboard entries derive from verified rows. Rate windows apply per guest and per IP-derived bucket. Address tokens are salted hashes scoped to a window. Players can clear cookies or change browsers for another guest identity, and a public game can be solved using outside lookup. Display-name validation handles syntax and length. A stronger competition identity and content moderation remain future work.

Headers include a self-only content security policy, MIME sniffing protection and production HSTS. Production restricts Host headers to the configured domains. Configure trusted forwarded-header hops only behind a controlled proxy. Gunicorn logs method, status and timing. It omits URLs, session tokens, display names and client IPs. Game outcomes, canonical resolved IDs and aggregate event counts are persisted. Raw answers are excluded from the database. Private API responses and unlisted public results send noindex headers.

Run `flask --app app maintenance` periodically to finalize expired drives and prune rate buckets. Keep backups private. The release checks cover ownership, score tampering, stale revisions, simultaneous writes, invalid inputs, cross-origin rejection and throttling. A full independent penetration test and real abuse monitoring remain follow-up work.
