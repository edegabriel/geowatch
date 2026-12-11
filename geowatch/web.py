"""Serveur Web local pour consulter et rafraîchir la veille en direct dans un navigateur."""

from __future__ import annotations

from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import threading
from typing import Any

from .clustering import build_digest_report
from .config import AppConfig
from .engine import GeoWatchEngine
from .renderers import digest_to_dict, render_digest_html

logger = logging.getLogger(__name__)


class _GeoWatchHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


def create_web_server(
    engine: GeoWatchEngine,
    host: str = "127.0.0.1",
    port: int = 8088,
) -> ThreadingHTTPServer:
    """Construit un serveur HTTP multi-threadé exposant le dashboard GeoWatch."""
    cfg: AppConfig = engine.config
    refresh_lock = threading.Lock()

    def _current_report():
        now = datetime.now(timezone.utc)
        recent = engine.storage.get_recent_articles(
            hours=cfg.digest_lookback_hours, now=now
        )
        return build_digest_report(recent, cfg, now=now)

    class GeoWatchHandler(BaseHTTPRequestHandler):
        def _send_bytes(
            self, body: bytes, content_type: str, status: int = HTTPStatus.OK
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                report = _current_report()
                html_str = render_digest_html(
                    report, tz_name=cfg.timezone, live_mode=True
                )
                self._send_bytes(html_str.encode("utf-8"), "text/html; charset=utf-8")
                return

            if path == "/api/digest.json":
                report = _current_report()
                payload = digest_to_dict(report, tz_name=cfg.timezone)
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self._send_bytes(body, "application/json; charset=utf-8")
                return

            if path == "/health":
                body = json.dumps({"status": "ok"}).encode("utf-8")
                self._send_bytes(body, "application/json; charset=utf-8")
                return

            self._send_bytes(
                b"Not Found", "text/plain; charset=utf-8", status=HTTPStatus.NOT_FOUND
            )

        def do_POST(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path == "/api/refresh":
                with refresh_lock:
                    res = engine.run_check(send_alerts=False)
                    report = _current_report()
                    engine.local_notifier.save_digest(
                        report,
                        save_markdown=cfg.digest.save_markdown,
                        save_html=cfg.digest.save_html,
                    )
                body = json.dumps(
                    {
                        "fetched_count": res.fetched_count,
                        "new_count": res.new_count,
                        "total_clusters": report.total_clusters,
                    },
                    ensure_ascii=False,
                ).encode("utf-8")
                self._send_bytes(body, "application/json; charset=utf-8")
                return

            self._send_bytes(
                b"Not Found", "text/plain; charset=utf-8", status=HTTPStatus.NOT_FOUND
            )

        def log_message(self, format: str, *args: Any) -> None:
            logger.debug("HTTP %s - " + format, self.address_string(), *args)

    return _GeoWatchHTTPServer((host, port), GeoWatchHandler)


def serve_web(
    engine: GeoWatchEngine,
    host: str = "127.0.0.1",
    port: int = 8088,
    collect_on_start: bool = True,
) -> None:
    """Démarre le serveur Web local (Ctrl+C pour arrêter)."""
    if collect_on_start:
        logger.info(
            "Collecte initiale des actualités avant ouverture du serveur web..."
        )
        engine.collect_and_store()

    try:
        server = create_web_server(engine, host=host, port=port)
    except OSError as exc:
        logger.error(
            "Impossible d'ouvrir le port %d sur %s (%s). Essayez `--port <autre_port>` ou modifiez `web.port` dans config.yaml.",
            port,
            host,
            exc,
        )
        raise SystemExit(1) from exc
    logger.info(
        "Serveur GeoWatch disponible sur http://%s:%d", host, server.server_address[1]
    )
    print(
        f"🌍 GeoWatch Web lancé : http://{host}:{server.server_address[1]} (Ctrl+C pour quitter)"
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt du serveur Web.")
    finally:
        server.server_close()
