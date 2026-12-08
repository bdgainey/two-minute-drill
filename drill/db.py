"""Relational persistence shared by SQLite and PostgreSQL."""

from contextlib import contextmanager

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Column,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    create_engine,
    event,
    select,
    text,
)

metadata = MetaData()
versions = Table("schema_versions", metadata, Column("version", Integer, primary_key=True))
guests = Table(
    "guests",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("display_name", String(48)),
    Column("created_at", Float, nullable=False),
)
daily = Table(
    "daily_challenges",
    metadata,
    Column("day", String(10), primary_key=True),
    Column("data_version", String(20), nullable=False),
    Column("sequence", JSON, nullable=False),
    Column("rules", JSON, nullable=False),
)
games = Table(
    "games",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("guest_id", ForeignKey(guests.c.id), nullable=False),
    Column("mode", String(16), nullable=False),
    Column("official_day", ForeignKey(daily.c.day)),
    Column("challenge_day", ForeignKey(daily.c.day)),
    Column("data_version", String(20), nullable=False),
    Column("sequence", JSON, nullable=False),
    Column("rules", JSON, nullable=False),
    Column("created_at", Float, nullable=False),
    Column("deadline", Float),
    Column("finished_at", Float),
    Column("status", String(16), nullable=False),
    Column("cursor", Integer, nullable=False),
    Column("revision", Integer, nullable=False),
    Column("ball", Integer, nullable=False),
    Column("correct", Integer, nullable=False),
    Column("wrong", Integer, nullable=False),
    Column("accuracy", Float, nullable=False),
    Column("longest", Integer, nullable=False),
    Column("best", JSON),
    Column("hail", Integer, nullable=False),
    Column("remaining", Float, nullable=False),
    Column("last", JSON),
    Column("pending", JSON),
    Column("share_id", String(36), unique=True),
    UniqueConstraint("guest_id", "official_day"),
    CheckConstraint("ball BETWEEN 25 AND 100"),
    CheckConstraint("status IN ('active', 'touchdown', 'time_expired', 'plays_used')"),
    Index("game_guest_history", "guest_id", "created_at"),
    Index("game_daily_ranking", "official_day", "ball", "remaining", "accuracy", "finished_at"),
    Index("game_expiration", "status", "deadline"),
)
start_requests = Table(
    "start_requests",
    metadata,
    Column("guest_id", ForeignKey(guests.c.id), primary_key=True),
    Column("nonce", String(36), primary_key=True),
    Column("game_id", ForeignKey(games.c.id), nullable=False),
    Column("created_at", Float, nullable=False),
    Index("start_requests_cleanup", "created_at"),
)
submissions = Table(
    "submissions",
    metadata,
    Column("game_id", ForeignKey(games.c.id), primary_key=True),
    Column("nonce", String(36), primary_key=True),
    Column("revision", Integer, nullable=False),
    Column("question_id", String(120), nullable=False),
    Column("player_id", String(36)),
    Column("result", String(16), nullable=False),
    Column("yards", Integer, nullable=False),
    Column("rarity", Float),
    Column("recorded_at", Float, nullable=False),
    Column("feedback", JSON, nullable=False),
    Index("submission_accepted_players", "game_id", "player_id", "result"),
)
limits = Table(
    "rate_limits",
    metadata,
    Column("bucket", String(100), primary_key=True),
    Column("window", Integer, primary_key=True),
    Column("hits", Integer, nullable=False),
    Index("rate_limit_cleanup", "window"),
)
events = Table(
    "analytics",
    metadata,
    Column("day", String(10), primary_key=True),
    Column("event", String(32), primary_key=True),
    Column("count", Integer, nullable=False),
)


class Database:
    def __init__(self, url):
        if url.startswith(("postgres://", "postgresql://")):
            url = "postgresql+psycopg://" + url.split("://", 1)[1]
        self.engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
        self.sqlite = self.engine.dialect.name == "sqlite"
        if self.sqlite:
            event.listen(self.engine, "connect", self.sqlite_settings)

    @staticmethod
    def sqlite_settings(connection, _record):
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")

    @contextmanager
    def write(self):
        with self.engine.begin() as conn:
            if self.sqlite:
                conn.exec_driver_sql("BEGIN IMMEDIATE")
            yield conn

    def upsert(self, table):
        if self.sqlite:
            from sqlalchemy.dialects.sqlite import insert
        else:
            from sqlalchemy.dialects.postgresql import insert
        return insert(table)

    def migrate(self):
        if self.sqlite:
            with self.engine.connect() as conn:
                conn.exec_driver_sql("PRAGMA journal_mode = WAL")
        with self.write() as conn:
            if not self.sqlite:
                conn.execute(text("SELECT pg_advisory_xact_lock(87260613)"))
            versions.create(conn, checkfirst=True)
            old = conn.scalar(select(versions.c.version).order_by(versions.c.version.desc()).limit(1))
            if old is None:
                metadata.create_all(conn)
                conn.execute(versions.insert().values(version=1))
            elif old != 1:
                raise RuntimeError("This application revision requires database schema 1.")
