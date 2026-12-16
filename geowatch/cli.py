"""Interface en ligne de commande (CLI) pour geowatch."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
import sys

from .config import load_config
from .engine import GeoWatchEngine
from .renderers import render_alert_text, render_digest_html, render_digest_json
from .storage import Storage
from .web import serve_web


def _configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="geowatch",
        description="Bot de veille sur les relations internationales et actualités mondiales.",
    )
    parser.add_argument(
        "-c",
        "--config",
        default="config.yaml",
        help="Chemin vers config.yaml (défaut: config.yaml)",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Logs détaillés")

    sub = parser.add_subparsers(dest="command", required=True)

    p_digest = sub.add_parser("digest", help="Collecte les actualités et génère le digest quotidien")
    p_digest.add_argument("--no-collect", action="store_true", help="Utilise uniquement la base locale existante")
    p_digest.add_argument("--local-only", action="store_true", help="Ne pas envoyer sur Telegram/Discord/Email")
    p_digest.add_argument("--json-out", help="Chemin JSON à écrire pour le site Web statique (ex: docs/data.json)")
    p_digest.add_argument("--html-out", help="Chemin HTML autonome supplémentaire à écrire")

    p_web = sub.add_parser("web", help="Lance l'interface Web interactive locale")
    p_web.add_argument("--host", default=None, help="Adresse d'écoute (défaut: config.yaml / 127.0.0.1)")
    p_web.add_argument("--port", type=int, default=None, help="Port HTTP (défaut: config.yaml / 8088)")
    p_web.add_argument("--no-collect", action="store_true", help="Ne pas collecter au démarrage")

    p_check = sub.add_parser("check", help="Vérifie maintenant les alertes critiques mondiales")
    p_check.add_argument("--dry-run", action="store_true", help="Affiche les alertes détectées sans notifier")

    sub.add_parser("watch", help="Lance le bot en continu (alertes périodiques + digest quotidien)")

    p_search = sub.add_parser("search", help="Recherche dans les actualités déjà collectées")
    p_search.add_argument("--country", help="Filtrer par pays (ex: France, Ukraine, Chine)")
    p_search.add_argument("--topic", help="Filtrer par thématique (ex: Diplomatie, Conflits)")
    p_search.add_argument("--query", help="Mot-clé libre dans le titre ou résumé")
    p_search.add_argument("--hours", type=int, default=168, help="Fenêtre en heures (défaut: 168h / 7j)")
    p_search.add_argument("--limit", type=int, default=20, help="Nombre max de résultats")

    p_stats = sub.add_parser("stats", help="Affiche les statistiques de veille")
    p_stats.add_argument("--hours", type=int, default=24, help="Fenêtre en heures (défaut: 24h)")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _configure_logging(args.verbose)

    config_path = Path(args.config)
    config = load_config(config_path)

    if args.command == "digest":
        engine = GeoWatchEngine(config)
        res = engine.run_digest(
            collect=not args.no_collect,
            send_external=not args.local_only,
        )
        print(f"Digest généré : {res.report.total_articles} articles -> {res.report.total_clusters} événements.")
        for path in res.written_files:
            print(f"  - Fichier écrit : {path}")
        if args.json_out:
            out_json = Path(args.json_out)
            out_json.parent.mkdir(parents=True, exist_ok=True)
            out_json.write_text(
                render_digest_json(res.report, tz_name=config.timezone, live_mode=False),
                encoding="utf-8",
            )
            print(f"  - Données JSON du site écrites : {out_json}")
        if args.html_out:
            out_html = Path(args.html_out)
            if (out_html.parent / "js" / "app.js").is_file():
                out_json = out_html.parent / "data.json"
                out_json.write_text(
                    render_digest_json(res.report, tz_name=config.timezone, live_mode=False),
                    encoding="utf-8",
                )
                print(
                    f"  - Site découplé détecté : données écrites dans {out_json} (index.html préservé)"
                )
            else:
                out_html.parent.mkdir(parents=True, exist_ok=True)
                out_html.write_text(
                    render_digest_html(res.report, tz_name=config.timezone, live_mode=False),
                    encoding="utf-8",
                )
                print(f"  - Page Web autonome écrite : {out_html}")
        if res.external_sent:
            print(f"  - Envoyé vers : {', '.join(res.external_sent)}")
        return 0

    if args.command == "web":
        engine = GeoWatchEngine(config)
        serve_web(
            engine,
            host=args.host if args.host is not None else config.web.host,
            port=args.port if args.port is not None else config.web.port,
            collect_on_start=not args.no_collect,
        )
        return 0

    if args.command == "check":
        engine = GeoWatchEngine(config)
        res = engine.run_check(send_alerts=not args.dry_run)
        print(
            f"Check terminé : {res.fetched_count} articles collectés "
            f"({res.new_count} nouveaux), {len(res.critical_clusters)} critique(s), "
            f"{res.alerts_sent} alerte(s) envoyée(s)."
        )
        for cluster in res.critical_clusters:
            print("\n" + render_alert_text(cluster, tz_name=config.timezone))
        return 0

    if args.command == "watch":
        engine = GeoWatchEngine(config)
        engine.run_daemon()
        return 0

    if args.command == "search":
        storage = Storage(config.database_path)
        matches = storage.search_articles(
            country=args.country,
            topic=args.topic,
            query=args.query,
            hours=args.hours,
            limit=args.limit,
        )
        if not matches:
            print("Aucun article trouvé pour ces critères.")
            return 0
        for art in matches:
            countries = ", ".join(art.countries[:3]) if art.countries else "Monde"
            print(f"[{art.base_score:.0f}] [{countries}] {art.title}")
            print(f"    {art.source_name} | {art.published_at.strftime('%Y-%m-%d %H:%M UTC')} | {art.url}")
        return 0

    if args.command == "stats":
        storage = Storage(config.database_path)
        stats = storage.get_stats(hours=args.hours)
        print(f"Base SQLite : {stats['total_articles_db']} articles totaux")
        print(f"Dernières {args.hours}h : {stats['recent_articles']} articles")
        print(f"Alertes envoyées : {stats['total_alerts_sent']} | Digests générés : {stats['total_digests']}")
        print("\nTop pays :")
        for country, count in stats["top_countries"]:  # type: ignore[attr-defined]
            print(f"  - {country}: {count}")
        print("\nRégions :")
        for region, count in stats["regions"]:  # type: ignore[attr-defined]
            print(f"  - {region}: {count}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
