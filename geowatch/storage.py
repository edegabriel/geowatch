"""Persistance SQLite : articles collectés, déduplication, historique des alertes et digests."""

from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
from typing import Iterator, TypedDict

from .models import Article

_SQLITE_IN_CHUNK_SIZE = 500


class StorageStats(TypedDict):
    """Statistiques synthétiques typées de la base de veille."""

    total_articles_db: int
    recent_articles: int
    total_alerts_sent: int
    total_digests: int
    top_countries: list[tuple[str, int]]
    regions: list[tuple[str, int]]
    top_sources: list[tuple[str, int]]


class Storage:
    """Gestionnaire SQLite léger pour la veille géopolitique."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS articles (
                    id TEXT PRIMARY KEY,
                    canonical_url TEXT NOT NULL,
                    url TEXT NOT NULL,
                    title TEXT NOT NULL,
                    title_fr TEXT NOT NULL DEFAULT '',
                    summary TEXT NOT NULL,
                    summary_fr TEXT NOT NULL DEFAULT '',
                    source_name TEXT NOT NULL,
                    lang TEXT NOT NULL,
                    source_weight REAL NOT NULL,
                    region_hint TEXT NOT NULL,
                    countries_json TEXT NOT NULL,
                    regions_json TEXT NOT NULL,
                    organizations_json TEXT NOT NULL,
                    topics_json TEXT NOT NULL,
                    matched_keywords_json TEXT NOT NULL,
                    base_score REAL NOT NULL,
                    published_at TEXT NOT NULL,
                    fetched_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_articles_published
                    ON articles (published_at DESC);

                CREATE TABLE IF NOT EXISTS sent_alerts (
                    alert_key TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    score REAL NOT NULL,
                    sent_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS digests (
                    digest_date TEXT PRIMARY KEY,
                    total_articles INTEGER NOT NULL,
                    total_clusters INTEGER NOT NULL,
                    generated_at TEXT NOT NULL
                );
                """
            )
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(articles)").fetchall()
            }
            if "title_fr" not in cols:
                conn.execute(
                    "ALTER TABLE articles ADD COLUMN title_fr TEXT NOT NULL DEFAULT ''"
                )
            if "summary_fr" not in cols:
                conn.execute(
                    "ALTER TABLE articles ADD COLUMN summary_fr TEXT NOT NULL DEFAULT ''"
                )

    def _fetch_existing_ids(
        self, conn: sqlite3.Connection, article_ids: list[str]
    ) -> set[str]:
        existing: set[str] = set()
        for start in range(0, len(article_ids), _SQLITE_IN_CHUNK_SIZE):
            chunk = article_ids[start : start + _SQLITE_IN_CHUNK_SIZE]
            placeholders = ",".join("?" for _ in chunk)
            rows = conn.execute(
                f"SELECT id FROM articles WHERE id IN ({placeholders})", chunk
            ).fetchall()
            existing.update(row["id"] for row in rows)
        return existing

    def save_articles(self, articles: list[Article]) -> int:
        """Insère les nouveaux articles et met à jour le score si déjà présents. Retourne le nb de nouveaux."""
        if not articles:
            return 0
        unique_ids = list(dict.fromkeys(art.id for art in articles))
        with self._connect() as conn:
            existing_ids = self._fetch_existing_ids(conn, unique_ids)
            inserted = len(unique_ids) - len(existing_ids)
            conn.executemany(
                """
                INSERT INTO articles (
                    id, canonical_url, url, title, title_fr, summary, summary_fr, source_name, lang,
                    source_weight, region_hint, countries_json, regions_json,
                    organizations_json, topics_json, matched_keywords_json,
                    base_score, published_at, fetched_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    base_score = MAX(articles.base_score, excluded.base_score),
                    title_fr = CASE
                        WHEN excluded.title_fr != '' THEN excluded.title_fr
                        ELSE articles.title_fr
                    END,
                    summary_fr = CASE
                        WHEN excluded.summary_fr != '' THEN excluded.summary_fr
                        ELSE articles.summary_fr
                    END,
                    countries_json = excluded.countries_json,
                    regions_json = excluded.regions_json,
                    organizations_json = excluded.organizations_json,
                    topics_json = excluded.topics_json,
                    matched_keywords_json = excluded.matched_keywords_json
                """,
                [
                    (
                        art.id,
                        art.canonical_url,
                        art.url,
                        art.title,
                        art.title_fr,
                        art.summary,
                        art.summary_fr,
                        art.source_name,
                        art.lang,
                        art.source_weight,
                        art.region_hint,
                        json.dumps(art.countries, ensure_ascii=False),
                        json.dumps(art.regions, ensure_ascii=False),
                        json.dumps(art.organizations, ensure_ascii=False),
                        json.dumps(art.topics, ensure_ascii=False),
                        json.dumps(art.matched_keywords, ensure_ascii=False),
                        art.base_score,
                        art.published_at.astimezone(timezone.utc).isoformat(),
                        art.fetched_at.astimezone(timezone.utc).isoformat(),
                    )
                    for art in articles
                ],
            )
        return inserted

    def update_translations(
        self, translations: dict[str, tuple[str, str, str]]
    ) -> None:
        """Persiste les titres et résumés traduits en français (et la langue d'origine détectée/corrigée)."""
        params = [
            (title_fr, title_fr, summary_fr, summary_fr, lang, lang, art_id)
            for art_id, (title_fr, summary_fr, lang) in translations.items()
            if title_fr or summary_fr or (lang and lang != "unknown")
        ]
        if not params:
            return
        with self._connect() as conn:
            conn.executemany(
                """
                UPDATE articles
                SET title_fr = CASE WHEN ? != '' THEN ? ELSE title_fr END,
                    summary_fr = CASE WHEN ? != '' THEN ? ELSE summary_fr END,
                    lang = CASE
                        WHEN ? NOT IN ('', 'unknown') THEN ?
                        ELSE lang
                    END
                WHERE id = ?
                """,
                params,
            )

    def _row_to_article(self, row: sqlite3.Row) -> Article:
        return Article(
            id=row["id"],
            canonical_url=row["canonical_url"],
            url=row["url"],
            title=row["title"],
            title_fr=row["title_fr"],
            summary=row["summary"],
            summary_fr=row["summary_fr"],
            source_name=row["source_name"],
            lang=row["lang"],
            source_weight=float(row["source_weight"]),
            region_hint=row["region_hint"],
            countries=json.loads(row["countries_json"]),
            regions=json.loads(row["regions_json"]),
            organizations=json.loads(row["organizations_json"]),
            topics=json.loads(row["topics_json"]),
            matched_keywords=json.loads(row["matched_keywords_json"]),
            base_score=float(row["base_score"]),
            published_at=datetime.fromisoformat(row["published_at"]),
            fetched_at=datetime.fromisoformat(row["fetched_at"]),
        )

    def _query_recent_articles(
        self, conn: sqlite3.Connection, hours: int, now: datetime | None = None
    ) -> list[Article]:
        ref = now or datetime.now(timezone.utc)
        cutoff = (ref - timedelta(hours=hours)).astimezone(timezone.utc).isoformat()
        rows = conn.execute(
            """
            SELECT * FROM articles
            WHERE published_at >= ?
            ORDER BY published_at DESC
            """,
            (cutoff,),
        ).fetchall()
        return [self._row_to_article(r) for r in rows]

    def get_recent_articles(
        self, hours: int = 24, now: datetime | None = None
    ) -> list[Article]:
        """Récupère les articles publiés dans les N dernières heures."""
        with self._connect() as conn:
            return self._query_recent_articles(conn, hours=hours, now=now)

    def search_articles(
        self,
        country: str | None = None,
        topic: str | None = None,
        query: str | None = None,
        hours: int = 168,
        limit: int = 30,
        now: datetime | None = None,
    ) -> list[Article]:
        """Recherche locale dans les articles stockés."""
        articles = self.get_recent_articles(hours=hours, now=now)
        results: list[Article] = []
        c_low = country.lower() if country else None
        t_low = topic.lower() if topic else None
        q_low = query.lower() if query else None

        for art in articles:
            if c_low and not any(c_low in c.lower() for c in art.countries):
                continue
            if t_low and not any(t_low in t.lower() for t in art.topics):
                continue
            if (
                q_low
                and q_low
                not in f"{art.title} {art.title_fr} {art.summary} {art.summary_fr}".lower()
            ):
                continue
            results.append(art)
            if len(results) >= limit:
                break
        return results

    def is_alert_sent(self, alert_key: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM sent_alerts WHERE alert_key = ?", (alert_key,)
            ).fetchone()
        return row is not None

    def mark_alert_sent(self, alert_key: str, title: str, score: float) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO sent_alerts (alert_key, title, score, sent_at)
                VALUES (?, ?, ?, ?)
                """,
                (alert_key, title, score, datetime.now(timezone.utc).isoformat()),
            )

    def is_digest_sent(self, digest_date: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM digests WHERE digest_date = ?", (digest_date,)
            ).fetchone()
        return row is not None

    def record_digest(
        self, digest_date: str, total_articles: int, total_clusters: int
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO digests (digest_date, total_articles, total_clusters, generated_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    digest_date,
                    total_articles,
                    total_clusters,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def prune_old_articles(
        self, retention_days: int = 30, now: datetime | None = None
    ) -> int:
        """Supprime les articles et alertes plus anciens que `retention_days` jours."""
        if retention_days <= 0:
            return 0
        ref = now or datetime.now(timezone.utc)
        cutoff = (ref - timedelta(days=retention_days)).astimezone(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM articles WHERE published_at < ?",
                (cutoff,),
            )
            deleted = cur.rowcount or 0
            conn.execute(
                "DELETE FROM sent_alerts WHERE sent_at < ?",
                (cutoff,),
            )
        return deleted

    def get_stats(self, hours: int = 24, now: datetime | None = None) -> StorageStats:
        """Statistiques synthétiques sur la base de veille."""
        with self._connect() as conn:
            recent = self._query_recent_articles(conn, hours=hours, now=now)
            total_db = int(conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0])
            total_alerts = int(conn.execute("SELECT COUNT(*) FROM sent_alerts").fetchone()[0])
            total_digests = int(conn.execute("SELECT COUNT(*) FROM digests").fetchone()[0])

        country_counts: Counter[str] = Counter()
        region_counts: Counter[str] = Counter()
        source_counts: Counter[str] = Counter()
        for art in recent:
            source_counts[art.source_name] += 1
            country_counts.update(art.countries)
            region_counts.update(art.regions)

        return {
            "total_articles_db": total_db,
            "recent_articles": len(recent),
            "total_alerts_sent": total_alerts,
            "total_digests": total_digests,
            "top_countries": country_counts.most_common(12),
            "regions": region_counts.most_common(),
            "top_sources": source_counts.most_common(10),
        }
