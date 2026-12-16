"""Serveur Web local pour consulter et rafraîchir la veille en direct dans un navigateur."""

from __future__ import annotations

from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
from pathlib import Path
import threading
from typing import Any
from urllib.parse import unquote

from .clustering import build_digest_report
from .config import AppConfig
from .engine import GeoWatchEngine
from .renderers import digest_to_dict

logger = logging.getLogger(__name__)
STATIC_DIR = (Path(__file__).resolve().parent.parent / "docs").resolve()

_MIME_TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


class _GeoWatchHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


def _resolve_static_file(url_path: str) -> Path | None:
    """Résout un chemin HTTP vers un fichier sûr dans docs/ (sans traversée de répertoire)."""
    rel = unquote(url_path).lstrip("/")
    if not rel:
        rel = "index.html"
    candidate = (STATIC_DIR / rel).resolve()
    if not candidate.is_relative_to(STATIC_DIR) or not candidate.is_file():
        return None
    return candidate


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
        engine.translate_titles(recent)
        report = build_digest_report(recent, cfg, now=now)
        engine.translate_report(report)
        return report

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

            if path in ("/data.json", "/api/digest.json"):
                report = _current_report()
                payload = digest_to_dict(report, tz_name=cfg.timezone, live_mode=True)
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self._send_bytes(body, "application/json; charset=utf-8")
                return

            if path == "/health":
                body = json.dumps({"status": "ok"}).encode("utf-8")
                self._send_bytes(body, "application/json; charset=utf-8")
                return

            static_file = _resolve_static_file(path)
            if static_file is not None:
                content_type = _MIME_TYPES.get(
                    static_file.suffix.lower(), "application/octet-stream"
                )
                self._send_bytes(static_file.read_bytes(), content_type)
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
        f"GeoWatch Web lancé : http://{host}:{server.server_address[1]} (Ctrl+C pour quitter)"
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt du serveur Web.")
    finally:
        server.server_close()
