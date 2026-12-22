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
from urllib.parse import unquote, urlparse

from .clustering import build_digest_report
from .config import AppConfig
from .engine import GeoWatchEngine
from .renderers import digest_to_dict

logger = logging.getLogger(__name__)
STATIC_DIR = (Path(__file__).resolve().parent.parent / "docs").resolve()

_SECURITY_HEADERS: tuple[tuple[str, str], ...] = (
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
    (
        "Permissions-Policy",
        "geolocation=(), microphone=(), camera=(), payment=(), usb=()",
    ),
    (
        "Content-Security-Policy",
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; "
        "connect-src 'self'; object-src 'none'; base-uri 'self'; "
        "form-action 'self'; frame-ancestors 'none'",
    ),
)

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
    """Résout un chemin HTTP vers un fichier sûr dans docs/ (sans traversée ni fichiers cachés)."""
    rel = unquote(url_path).lstrip("/")
    if not rel:
        rel = "index.html"
    rel_path = Path(rel)
    if any(part.startswith(".") for part in rel_path.parts):
        return None
    candidate = (STATIC_DIR / rel_path).resolve()
    if not candidate.is_relative_to(STATIC_DIR) or not candidate.is_file():
        return None
    if any(part.startswith(".") for part in candidate.relative_to(STATIC_DIR).parts):
        return None
    return candidate


def _extract_origin_host(url_value: str) -> str | None:
    """Retourne le netloc (host[:port]) en minuscules si l'URL est http(s), sinon None."""
    parsed = urlparse(url_value.strip())
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return None
    return parsed.netloc.lower()


def _is_valid_same_origin_post(headers: Any) -> bool:
    """Vérifie les protections anti-CSRF sur une requête POST locale."""
    if (headers.get("X-GeoWatch-Request") or "").strip() != "1":
        return False

    sec_fetch_site = (headers.get("Sec-Fetch-Site") or "").strip().lower()
    if sec_fetch_site and sec_fetch_site not in ("same-origin", "none"):
        return False

    host = (headers.get("Host") or "").strip().lower()
    origin = (headers.get("Origin") or "").strip()
    if origin:
        origin_host = _extract_origin_host(origin)
        return bool(host and origin_host and origin_host == host)

    referer = (headers.get("Referer") or "").strip()
    if referer:
        referer_host = _extract_origin_host(referer)
        return bool(host and referer_host and referer_host == host)

    return True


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
        def version_string(self) -> str:
            return "GeoWatch"

        def _send_bytes(
            self, body: bytes, content_type: str, status: int = HTTPStatus.OK
        ) -> None:
            try:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                for header_name, header_val in _SECURITY_HEADERS:
                    self.send_header(header_name, header_val)
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                logger.debug("Connexion fermée par le client avant fin d'envoi (%s)", self.path)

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
                if not _is_valid_same_origin_post(self.headers):
                    body = json.dumps(
                        {"error": "Requête cross-origin ou non autorisée."},
                        ensure_ascii=False,
                    ).encode("utf-8")
                    self._send_bytes(
                        body,
                        "application/json; charset=utf-8",
                        status=HTTPStatus.FORBIDDEN,
                    )
                    return

                if not refresh_lock.acquire(blocking=False):
                    body = json.dumps(
                        {"error": "Une actualisation est déjà en cours."},
                        ensure_ascii=False,
                    ).encode("utf-8")
                    self._send_bytes(
                        body,
                        "application/json; charset=utf-8",
                        status=HTTPStatus.TOO_MANY_REQUESTS,
                    )
                    return

                try:
                    res = engine.run_check(send_alerts=False)
                    report = _current_report()
                    engine.local_notifier.save_digest(
                        report,
                        save_markdown=cfg.digest.save_markdown,
                        save_html=cfg.digest.save_html,
                    )
                finally:
                    refresh_lock.release()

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
