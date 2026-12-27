"""Orchestrateur principal : collecte, enrichissement, alertes critiques, digest et daemon."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
from pathlib import Path
import signal
import time
from typing import Callable

from .classifier import enrich_article, is_excluded
from .clustering import build_digest_report, cluster_articles
from .config import AppConfig, parse_digest_time
from .models import Article, DigestReport, NewsCluster
from .notifiers import LocalFileNotifier
from .sources import fetch_all_gdelt, fetch_all_rss
from .storage import Storage
from .timeutils import format_date_slug, resolve_timezone
from .translator import (
    TranslatorFn,
    translate_articles,
    translate_articles_titles,
    translate_report_summaries,
)

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class CheckResult:
    fetched_count: int
    new_count: int
    critical_clusters: list[NewsCluster]
    alerts_sent: int


@dataclass(slots=True)
class DigestResult:
    report: DigestReport
    written_files: list[Path]


class GeoWatchEngine:
    """Moteur principal du bot de veille géopolitique."""

    def __init__(
        self,
        config: AppConfig,
        storage: Storage | None = None,
        rss_fetcher: Callable[[AppConfig], list[Article]] | None = None,
        gdelt_fetcher: Callable[[AppConfig], list[Article]] | None = None,
        translator: TranslatorFn | None = None,
    ) -> None:
        self.config = config
        self.storage = storage or Storage(config.database_path)
        self._rss_fetcher = rss_fetcher or (
            lambda cfg: fetch_all_rss(
                cfg.rss_feeds,
                timeout=cfg.request_timeout_seconds,
                max_workers=cfg.max_workers,
            )
        )
        self._gdelt_fetcher = gdelt_fetcher or (
            lambda cfg: fetch_all_gdelt(
                cfg.gdelt,
                timeout=cfg.request_timeout_seconds,
                max_workers=min(4, cfg.max_workers),
            )
        )
        self._translator = translator
        self.local_notifier = LocalFileNotifier(config.output_dir, tz_name=config.timezone)

    def translate_titles(self, articles: list[Article]) -> int:
        """Traduit en français les titres avant clustering multilingue et les met en cache."""
        return translate_articles_titles(
            articles,
            storage=self.storage,
            enabled=self.config.translation.enabled,
            timeout=self.config.translation.timeout_seconds,
            max_workers=self.config.max_workers,
            translator_fn=self._translator,
        )

    def translate_and_cache(self, articles: list[Article]) -> int:
        """Traduit en français titres et résumés d'une liste d'articles et les met en cache."""
        updated = translate_articles(
            articles,
            enabled=self.config.translation.enabled,
            timeout=self.config.translation.timeout_seconds,
            max_workers=self.config.max_workers,
            translator_fn=self._translator,
        )
        if updated:
            self.storage.update_translations(updated)
        return len(updated)

    def translate_report(self, report: DigestReport) -> int:
        """Traduit en français les résumés des cartes d'un rapport et les met en cache."""
        return translate_report_summaries(
            report,
            storage=self.storage,
            enabled=self.config.translation.enabled,
            timeout=self.config.translation.timeout_seconds,
            max_workers=self.config.max_workers,
            translator_fn=self._translator,
        )

    def build_current_report(self, now: datetime | None = None) -> DigestReport:
        """Construit et traduit le DigestReport courant depuis la base locale."""
        ref = now or datetime.now(timezone.utc)
        recent = self.storage.get_recent_articles(
            hours=self.config.digest_lookback_hours,
            now=ref,
        )
        self.translate_titles(recent)
        report = build_digest_report(recent, self.config, now=ref)
        self.translate_report(report)
        return report

    def collect_and_store(self, now: datetime | None = None) -> tuple[int, int]:
        """Collecte RSS + GDELT, filtre, enrichit et sauvegarde en SQLite."""
        now = now or datetime.now(timezone.utc)
        raw_articles: list[Article] = []
        raw_articles.extend(self._rss_fetcher(self.config))
        raw_articles.extend(self._gdelt_fetcher(self.config))

        enriched: list[Article] = []
        for art in raw_articles:
            if is_excluded(art, self.config.exclude_keywords):
                continue
            enrich_article(art, self.config, now=now)
            enriched.append(art)

        new_count = self.storage.save_articles(enriched)
        if self.config.retention_days > 0:
            pruned = self.storage.prune_old_articles(
                retention_days=self.config.retention_days, now=now
            )
            if pruned:
                logger.info(
                    "Purge SQLite : %d article(s) de plus de %d jours supprimé(s).",
                    pruned,
                    self.config.retention_days,
                )
        logger.info(
            "Collecte terminée : %d articles traités (%d nouveaux).",
            len(enriched),
            new_count,
        )
        return len(enriched), new_count

    def run_check(self, send_alerts: bool = True, now: datetime | None = None) -> CheckResult:
        """Exécute un cycle de collecte et déclenche les alertes critiques inédites."""
        now = now or datetime.now(timezone.utc)
        fetched_count, new_count = self.collect_and_store(now=now)
        recent = self.storage.get_recent_articles(hours=24, now=now)
        self.translate_titles(recent)
        clusters = cluster_articles(recent, self.config)

        critical = [c for c in clusters if c.is_critical]
        if critical:
            self.translate_and_cache([c.lead_article for c in critical])

        alerts_sent = 0
        if send_alerts and self.config.alerts.enabled:
            for cluster in critical:
                if alerts_sent >= self.config.alerts.max_alerts_per_check:
                    break
                if self.storage.is_alert_sent(cluster.cluster_id):
                    continue
                self.local_notifier.save_alert(cluster)
                self.storage.mark_alert_sent(
                    cluster.cluster_id,
                    cluster.lead_article.title,
                    cluster.score,
                )
                alerts_sent += 1

        return CheckResult(
            fetched_count=fetched_count,
            new_count=new_count,
            critical_clusters=critical,
            alerts_sent=alerts_sent,
        )

    def run_digest(
        self,
        collect: bool = True,
        now: datetime | None = None,
    ) -> DigestResult:
        """Génère le digest quotidien et sauvegarde les fichiers locaux."""
        now = now or datetime.now(timezone.utc)
        if collect:
            self.collect_and_store(now=now)

        report = self.build_current_report(now=now)
        written = self.local_notifier.save_digest(
            report,
            save_markdown=self.config.digest.save_markdown,
            save_html=self.config.digest.save_html,
        )

        digest_date = format_date_slug(now, self.config.timezone)
        self.storage.record_digest(digest_date, report.total_articles, report.total_clusters)
        return DigestResult(report=report, written_files=written)

    def _should_send_daily_digest(self, now_utc: datetime) -> bool:
        local_now = now_utc.astimezone(resolve_timezone(self.config.timezone))
        digest_date = local_now.strftime("%Y-%m-%d")
        if self.storage.is_digest_sent(digest_date):
            return False

        target_hour, target_min = parse_digest_time(self.config.digest_time)
        target_dt = local_now.replace(hour=target_hour, minute=target_min, second=0, microsecond=0)
        return local_now >= target_dt

    def run_daemon(self) -> None:
        """Boucle continue : vérifie les alertes critiques et génère le digest quotidien."""
        running = True

        def _stop_handler(signum: int, _frame: object) -> None:
            nonlocal running
            logger.info("Signal %s reçu, arrêt propre du bot...", signum)
            running = False

        signal.signal(signal.SIGINT, _stop_handler)
        signal.signal(signal.SIGTERM, _stop_handler)

        interval_sec = max(60, self.config.check_interval_minutes * 60)
        logger.info(
            "Démarrage daemon GeoWatch (check toutes les %d min, digest quotidien à %s %s).",
            self.config.check_interval_minutes,
            self.config.digest_time,
            self.config.timezone,
        )

        next_check_at = datetime.now(timezone.utc)
        while running:
            now = datetime.now(timezone.utc)
            if now >= next_check_at:
                try:
                    res = self.run_check(send_alerts=True, now=now)
                    logger.info(
                        "Check: %d articles (%d nouveaux), %d critique(s), %d alerte(s) envoyée(s).",
                        res.fetched_count,
                        res.new_count,
                        len(res.critical_clusters),
                        res.alerts_sent,
                    )
                    if self._should_send_daily_digest(now):
                        d_res = self.run_digest(collect=False, now=now)
                        logger.info(
                            "Digest quotidien généré (%d événements) -> %s",
                            d_res.report.total_clusters,
                            [str(p) for p in d_res.written_files],
                        )
                except Exception as exc:
                    logger.exception("Erreur dans le cycle daemon: %s", exc)
                next_check_at = datetime.now(timezone.utc) + timedelta(seconds=interval_sec)

            time.sleep(min(15, interval_sec))
