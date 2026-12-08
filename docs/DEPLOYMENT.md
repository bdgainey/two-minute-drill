# Deploy Two Minute Drill

Start with one Docker web service and one PostgreSQL database in the same region. A single Gunicorn worker with four threads warms one football catalog. Use a small instance sized from the local smoke results and monitor memory and request latency after launch. The repository includes the data archive, static assets and production image. There is no separate frontend build or live football-data dependency.

**Recommended host** is a Render Docker web service with a paid Render Postgres database and recovery enabled. Railway also provides Docker deployments and a PostgreSQL service template. Fly.io works with a Fly Machine and managed Postgres. A VPS gives control over costs and configuration and requires the owner to maintain TLS, patches and backups. Compare live plan terms before buying infrastructure. [Render Docker](https://render.com/docs/docker) · [Render Postgres](https://render.com/docs/postgresql) · [Railway PostgreSQL](https://docs.railway.com/databases/postgresql) · [Fly Managed Postgres](https://docs.fly.io/postgres)

## Production configuration

| Variable | Setting |
|---|---|
| APP_ENV | Required in production. Set to production. |
| SECRET_KEY | Required. Generate at least 32 random characters and store them in the platform secret manager. Retain the value across deploys. |
| PUBLIC_URL | Required. Canonical HTTPS origin, with no path. |
| DATABASE_URL | Required. Private PostgreSQL connection URL for the web service. |
| PROXY_HOPS | Number of trusted forwarded-header hops. Use 1 for a single managed proxy directly in front of Gunicorn and 0 for direct requests. |
| ADDITIONAL_HOSTS | Optional space-separated additional trusted hostnames for platform probes and redirects. |
| PORT | HTTP listen port. Respect the platform-provided value. Default is 8080. |
| WEB_CONCURRENCY | Gunicorn processes. Default is 1. |
| WEB_THREADS | Gunicorn threads per worker. Default is 4. |
| FEEDBACK_URL | Optional HTTPS feedback destination. The repository issue page is the default. |
| GAME_RULES | Optional JSON object with scoring or clock overrides. Existing games and daily challenges keep their rules. |

Generate the signing key locally, then copy it to the host secret manager.

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
```

## Render setup

1. Create a PostgreSQL database. Choose the region for both database and web service. Copy the **internal** database URL to the platform’s service environment.
2. Connect the GitHub repository to a new **Web Service**. Select **Docker**, the reviewed release branch or commit, the repository root, and the repository Dockerfile. Disable automatic deployments until the owner enables them.
3. Configure the required environment variables. For the first release use the assigned HTTPS Render hostname as PUBLIC_URL. Use one trusted proxy hop for the ordinary Render path. Render assigns the listening port.
4. Set **Health Check Path** to `/api/ready`. The image by default runs `flask --app app migrate` and then Gunicorn. Migrations are serialized on PostgreSQL. The package already includes the verified SQLite catalog.
5. Deploy the reviewed commit and check runtime logs for successful migration and Gunicorn startup. From a local shell, replace the example origin and run the commands below.
6. For a custom domain, add the domain in the service settings and create the DNS records Render provides. Add the assigned Render hostname to ADDITIONAL_HOSTS if it still needs to serve health checks or redirects. After domain verification update PUBLIC_URL to the custom HTTPS origin. Render provisions and renews the TLS certificate.
7. Check homepage, health, readiness, cookie policy, all game modes and share image previews. Configure a private scheduled job for `flask --app app maintenance`, or invoke maintenance periodically from a shell attached to the web service.

```bash
TMD_SITE=https://your-domain.example
curl -fsS "$TMD_SITE/api/health"
curl -fsS "$TMD_SITE/api/ready"
curl -fsSI "$TMD_SITE/"
```

[Render Web Services](https://render.com/docs/web-services) · [Render health checks](https://render.com/docs/health-checks) · [Custom domains](https://render.com/docs/custom-domains) · [Render TLS](https://render.com/docs/tls)

## Local production smoke test

```bash
docker compose up --build --detach --wait
curl -fsS http://127.0.0.1:8080/api/ready
docker compose exec app flask --app app check-data
docker compose logs app
docker compose restart app
curl -fsS http://127.0.0.1:8080/api/ready
```

Compose uses disposable local credentials and a durable PostgreSQL volume. For a remotely accessible deployment, use production environment variables, put Gunicorn behind HTTPS, and restrict direct access to Gunicorn and PostgreSQL. Import upgraded football data offline, bundle the new catalog with existing referenced archives, and validate it before cutting traffic.

## Backup and rollback

Enable managed recovery and make a logical export before migrations. Store exports outside the application container with access controls. Set TMD_SOURCE_POSTGRES to the source libpq connection URL in a secure shell session. The restore target must be a separate empty database.

```bash
pg_dump --format=custom --no-owner --no-privileges --dbname="$TMD_SOURCE_POSTGRES" --file=tmd-backup.dump
pg_restore --exit-on-error --no-owner --no-privileges --dbname="$TMD_RESTORE_POSTGRES" tmd-backup.dump
```

Verify a restore by running the schema migration and readiness check against the isolated database. Check drive totals and an existing challenge. To roll back an application deploy, redeploy the previous image with the same full catalog coverage and compatible schema. Restore the database only when necessary, into an independent database first. Confirm it before changing DATABASE_URL. A point-in-time restore can discard drives created after the recovery point. [Render recovery and backups](https://render.com/docs/postgresql-backups)
