"""Chargement de la configuration YAML et des variables d'environnement (.env)."""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Any
import yaml


@dataclass(slots=True)
class FeedConfig:
    name: str
    url: str
    lang: str = "en"
    region_hint: str = "Monde"
    weight: float = 1.0


@dataclass(slots=True)
class GdeltQueryConfig:
    name: str
    query: str
    weight: float = 1.1


@dataclass(slots=True)
class GdeltConfig:
    enabled: bool = True
    max_records_per_query: int = 35
    timespan: str = "24h"
    queries: list[GdeltQueryConfig] = field(default_factory=list)


@dataclass(slots=True)
class AlertsConfig:
  enabled: bool = True
  min_cluster_score: float = 70.0
  min_sources_for_alert: int = 2
  single_source_override_score: float = 85.0
  max_alerts_per_check: int = 5
  critical_keywords: list[str] = field(default_factory=list)


@dataclass(slots=True)
class DigestConfig:
    top_stories_count: int = 10
    max_per_region: int = 6
    min_cluster_score: float = 20.0
    save_markdown: bool = True
    save_html: bool = True


@dataclass(slots=True)
class ClusteringConfig:
    similarity_threshold: int = 62
    time_window_hours: int = 36


@dataclass(slots=True)
class WebConfig:
    host: str = "127.0.0.1"
    port: int = 8088


@dataclass(slots=True)
class TranslationConfig:
    enabled: bool = True
    timeout_seconds: int = 8


@dataclass(slots=True)
class NotificationConfig:
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    discord_webhook_url: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_to: str = ""
    smtp_use_tls: bool = True

    @property
    def telegram_enabled(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)

    @property
    def discord_enabled(self) -> bool:
        return bool(self.discord_webhook_url)

    @property
    def email_enabled(self) -> bool:
        return bool(self.smtp_host and self.smtp_from and self.smtp_to)


@dataclass(slots=True)
class AppConfig:
    base_dir: Path
    timezone: str = "Europe/Paris"
    digest_time: str = "08:00"
    check_interval_minutes: int = 30
    digest_lookback_hours: int = 24
    request_timeout_seconds: int = 15
    max_workers: int = 8
    database_path: Path = Path("data/geowatch.db")
    output_dir: Path = Path("output")
    alerts: AlertsConfig = field(default_factory=AlertsConfig)
    digest: DigestConfig = field(default_factory=DigestConfig)
    clustering: ClusteringConfig = field(default_factory=ClusteringConfig)
    gdelt: GdeltConfig = field(default_factory=GdeltConfig)
    web: WebConfig = field(default_factory=WebConfig)
    translation: TranslationConfig = field(default_factory=TranslationConfig)
    rss_feeds: list[FeedConfig] = field(default_factory=list)
    include_topics: list[str] = field(default_factory=list)
    exclude_keywords: list[str] = field(default_factory=list)
    notifications: NotificationConfig = field(default_factory=NotificationConfig)


def load_dotenv_file(dotenv_path: Path) -> None:
    """Charge un fichier .env simple dans os.environ sans écraser les variables déjà définies."""
    if not dotenv_path.exists():
        return
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _resolve_path(base_dir: Path, raw: str) -> Path:
    path = Path(raw)
    return path if path.is_absolute() else (base_dir / path)


def load_config(config_path: str | Path = "config.yaml") -> AppConfig:
    """Charge config.yaml + .env associé et retourne une configuration typée."""
    cfg_path = Path(config_path).resolve()
    base_dir = cfg_path.parent
    load_dotenv_file(base_dir / ".env")

    data: dict[str, Any] = {}
    if cfg_path.exists():
        loaded = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            data = loaded

    general = data.get("general", {})
    alerts_raw = data.get("alerts", {})
    digest_raw = data.get("digest", {})
    clustering_raw = data.get("clustering", {})
    gdelt_raw = data.get("gdelt", {})
    web_raw = data.get("web", {})
    translation_raw = data.get("translation", {})
    filters_raw = data.get("filters", {})

    tz = os.environ.get("GEOWATCH_TIMEZONE") or str(general.get("timezone", "Europe/Paris"))

    feeds = [
        FeedConfig(
            name=f["name"],
            url=f["url"],
            lang=f.get("lang", "en"),
            region_hint=f.get("region_hint", "Monde"),
            weight=float(f.get("weight", 1.0)),
        )
        for f in data.get("rss_feeds", [])
        if f.get("name") and f.get("url")
    ]

    gdelt_queries = [
        GdeltQueryConfig(
            name=q["name"],
            query=q["query"],
            weight=float(q.get("weight", 1.1)),
        )
        for q in gdelt_raw.get("queries", [])
        if q.get("name") and q.get("query")
    ]

    notifications = NotificationConfig(
        telegram_bot_token=os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=os.environ.get("TELEGRAM_CHAT_ID", "").strip(),
        discord_webhook_url=os.environ.get("DISCORD_WEBHOOK_URL", "").strip(),
        smtp_host=os.environ.get("SMTP_HOST", "").strip(),
        smtp_port=int(os.environ.get("SMTP_PORT", "587") or 587),
        smtp_user=os.environ.get("SMTP_USER", "").strip(),
        smtp_password=os.environ.get("SMTP_PASSWORD", "").strip(),
        smtp_from=os.environ.get("SMTP_FROM", "").strip(),
        smtp_to=os.environ.get("SMTP_TO", "").strip(),
        smtp_use_tls=os.environ.get("SMTP_USE_TLS", "true").lower() in ("1", "true", "yes", "oui"),
    )

    return AppConfig(
        base_dir=base_dir,
        timezone=tz,
        digest_time=str(general.get("digest_time", "08:00")),
        check_interval_minutes=int(general.get("check_interval_minutes", 30)),
        digest_lookback_hours=int(general.get("digest_lookback_hours", 24)),
        request_timeout_seconds=int(general.get("request_timeout_seconds", 15)),
        max_workers=int(general.get("max_workers", 8)),
        database_path=_resolve_path(base_dir, str(general.get("database_path", "data/geowatch.db"))),
        output_dir=_resolve_path(base_dir, str(general.get("output_dir", "output"))),
        alerts=AlertsConfig(
            enabled=bool(alerts_raw.get("enabled", True)),
            min_cluster_score=float(alerts_raw.get("min_cluster_score", 70.0)),
            min_sources_for_alert=int(alerts_raw.get("min_sources_for_alert", 2)),
            single_source_override_score=float(alerts_raw.get("single_source_override_score", 85.0)),
            max_alerts_per_check=int(alerts_raw.get("max_alerts_per_check", 5)),
            critical_keywords=[str(k).lower() for k in alerts_raw.get("critical_keywords", [])],
        ),
        digest=DigestConfig(
            top_stories_count=int(digest_raw.get("top_stories_count", 10)),
            max_per_region=int(digest_raw.get("max_per_region", 6)),
            min_cluster_score=float(digest_raw.get("min_cluster_score", 20.0)),
            save_markdown=bool(digest_raw.get("save_markdown", True)),
            save_html=bool(digest_raw.get("save_html", True)),
        ),
        clustering=ClusteringConfig(
            similarity_threshold=int(clustering_raw.get("similarity_threshold", 62)),
            time_window_hours=int(clustering_raw.get("time_window_hours", 36)),
        ),
        gdelt=GdeltConfig(
            enabled=bool(gdelt_raw.get("enabled", True)),
            max_records_per_query=int(gdelt_raw.get("max_records_per_query", 35)),
            timespan=str(gdelt_raw.get("timespan", "24h")),
            queries=gdelt_queries,
        ),
        web=WebConfig(
            host=str(web_raw.get("host", "127.0.0.1")),
            port=int(web_raw.get("port", 8088)),
        ),
        translation=TranslationConfig(
            enabled=bool(translation_raw.get("enabled", True)),
            timeout_seconds=int(translation_raw.get("timeout_seconds", 8)),
        ),
        rss_feeds=feeds,
        include_topics=[str(t) for t in filters_raw.get("include_topics", [])],
        exclude_keywords=[str(k).lower() for k in filters_raw.get("exclude_keywords", [])],
        notifications=notifications,
    )
