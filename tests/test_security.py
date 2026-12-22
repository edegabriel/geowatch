"""Tests de sécurité défensifs : validation d'URL, en-têtes HTTP, anti-CSRF, CSP et limites de taille."""

from datetime import datetime, timezone
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from geowatch.clustering import build_digest_report
from geowatch.config import FeedConfig, GdeltQueryConfig, load_config
from geowatch.engine import GeoWatchEngine
from geowatch.models import Article, sanitize_http_url
from geowatch.renderers import digest_to_dict, render_digest_html, render_digest_markdown
from geowatch.sources.gdelt import _read_limited_json, parse_gdelt_payload
from geowatch.sources.rss import _read_limited_bytes, parse_rss_xml
from geowatch.web import _resolve_static_file, create_web_server


class _FakeStreamResponse:
    def __init__(self, chunks: list[bytes], content_length: str | None = None) -> None:
        self._chunks = chunks
        self.headers = {"Content-Length": content_length} if content_length is not None else {}

    def iter_content(self, chunk_size: int = 65536):
        yield from self._chunks


class TestSecurityHardening(unittest.TestCase):
    def test_sanitize_http_url_allows_only_http_and_https(self) -> None:
        self.assertEqual(sanitize_http_url("https://example.com/news"), "https://example.com/news")
        self.assertEqual(sanitize_http_url("http://example.com/a?b=1"), "http://example.com/a?b=1")
        self.assertEqual(sanitize_http_url("  https://example.com/path  "), "https://example.com/path")

        for unsafe in (
            "",
            "javascript:void(0)",
            "JAVASCRIPT:alert(1)",
            "data:text/html,hello",
            "vbscript:msgbox(1)",
            "file:///etc/passwd",
            "//example.com/protocol-relative",
            "https:///missing-host",
        ):
            self.assertEqual(sanitize_http_url(unsafe), "", msg=f"URL non bloquée : {unsafe!r}")

    def test_rss_and_gdelt_parsers_drop_unsafe_url_schemes(self) -> None:
        feed = FeedConfig(name="Test RSS", url="https://example.com/rss", lang="fr")
        rss_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel>
          <item>
            <title>Article valide</title>
            <link>https://example.com/ok</link>
          </item>
          <item>
            <title>Article dangereux</title>
            <link>javascript:void(0)</link>
          </item>
          <item>
            <title>Article data URI</title>
            <link>data:text/html,test</link>
          </item>
        </channel></rss>"""
        rss_articles = parse_rss_xml(rss_xml, feed)
        self.assertEqual(len(rss_articles), 1)
        self.assertEqual(rss_articles[0].url, "https://example.com/ok")

        gdelt_cfg = GdeltQueryConfig(name="Test GDELT", query="diplomacy")
        gdelt_payload = {
            "articles": [
                {"title": "Valide", "url": "https://example.com/gdelt-ok", "domain": "example.com"},
                {"title": "Invalide", "url": "javascript:void(0)", "domain": "evil.example"},
                {"title": "Fichier local", "url": "file:///etc/hosts", "domain": "local"},
            ]
        }
        gdelt_articles = parse_gdelt_payload(gdelt_payload, gdelt_cfg)
        self.assertEqual(len(gdelt_articles), 1)
        self.assertEqual(gdelt_articles[0].url, "https://example.com/gdelt-ok")

    def test_renderers_strip_unsafe_urls_and_escape_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_file = Path(tmpdir) / "config.yaml"
            cfg_file.write_text("digest:\n  min_cluster_score: 0.0\n", encoding="utf-8")
            cfg = load_config(cfg_file)
            art = Article(
                title="<b>Sommet</b> à Paris",
                url="javascript:void(0)",
                source_name="Source Test",
                published_at=datetime.now(timezone.utc),
                summary="<img src=x> Résumé",
                lang="fr",
                base_score=50.0,
            )
            report = build_digest_report([art], cfg)
            payload = digest_to_dict(report)
            self.assertEqual(payload["clusters"][0]["url"], "")  # type: ignore[index]
            self.assertEqual(payload["clusters"][0]["sources"], [])  # type: ignore[index]

            html = render_digest_html(report)
            self.assertIn("&lt;b&gt;Sommet&lt;/b&gt;", html)
            self.assertIn("&lt;img src=x&gt;", html)
            self.assertNotIn("javascript:", html.lower())

            md = render_digest_markdown(report)
            self.assertNotIn("javascript:", md.lower())

    def test_static_file_resolution_blocks_traversal_and_dotfiles(self) -> None:
        for forbidden in (
            "/../config.yaml",
            "/%2e%2e/config.yaml",
            "/js/../../config.yaml",
            "/.nojekyll",
            "/.hidden",
            "/js/.env",
        ):
            self.assertIsNone(_resolve_static_file(forbidden), msg=f"Chemin exposé : {forbidden}")

        self.assertIsNotNone(_resolve_static_file("/"))
        self.assertIsNotNone(_resolve_static_file("/index.html"))
        self.assertIsNotNone(_resolve_static_file("/js/theme-init.js"))

    def test_stream_size_limits_reject_oversized_payloads(self) -> None:
        oversized_header = _FakeStreamResponse([b"abc"], content_length="200")
        with self.assertRaises(ValueError):
            _read_limited_bytes(oversized_header, max_bytes=100)  # type: ignore[arg-type]

        oversized_stream = _FakeStreamResponse([b"a" * 60, b"b" * 60])
        with self.assertRaises(ValueError):
            _read_limited_bytes(oversized_stream, max_bytes=100)  # type: ignore[arg-type]

        oversized_json = _FakeStreamResponse([b'{"a": "', b"x" * 120, b'"}'])
        with self.assertRaises(ValueError):
            _read_limited_json(oversized_json, max_bytes=100)  # type: ignore[arg-type]

    def test_web_server_security_headers_csrf_and_concurrency_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            cfg_file = tmp / "config.yaml"
            cfg_file.write_text(
                f"""
general:
  database_path: "{tmp / 'watch.db'}"
  output_dir: "{tmp / 'output'}"
gdelt:
  enabled: false
rss_feeds: []
""",
                encoding="utf-8",
            )
            cfg = load_config(cfg_file)
            entered = threading.Event()
            release = threading.Event()

            def slow_rss(_cfg):
                entered.set()
                release.wait(timeout=5)
                return []

            engine = GeoWatchEngine(
                cfg,
                rss_fetcher=slow_rss,
                gdelt_fetcher=lambda _c: [],
                translator=lambda text, lang: (text, lang),
            )
            server = create_web_server(engine, host="127.0.0.1", port=0)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            try:
                # 1. En-têtes de sécurité et absence de version Python dans Server
                with urlopen(f"http://127.0.0.1:{port}/", timeout=5) as resp:
                    self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
                    self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
                    self.assertEqual(resp.headers.get("Referrer-Policy"), "no-referrer")
                    csp = resp.headers.get("Content-Security-Policy") or ""
                    self.assertIn("default-src 'self'", csp)
                    self.assertIn("script-src 'self'", csp)
                    self.assertIn("frame-ancestors 'none'", csp)
                    self.assertNotIn("Python", resp.headers.get("Server") or "")
                    html = resp.read().decode("utf-8")
                    self.assertIn('http-equiv="Content-Security-Policy"', html)
                    self.assertIn('src="js/theme-init.js"', html)
                    self.assertNotIn("<script>", html)

                # 2. Fichier caché /.nojekyll refusé en HTTP (404)
                with self.assertRaises(HTTPError) as ctx:
                    urlopen(f"http://127.0.0.1:{port}/.nojekyll", timeout=5)
                self.assertEqual(ctx.exception.code, 404)
                ctx.exception.close()

                # 3. Anti-CSRF sur POST /api/refresh
                csrf_cases = [
                    {},  # en-tête X-GeoWatch-Request manquant
                    {"X-GeoWatch-Request": "1", "Origin": "https://untrusted.example"},
                    {"X-GeoWatch-Request": "1", "Sec-Fetch-Site": "cross-site"},
                    {"X-GeoWatch-Request": "1", "Referer": "https://untrusted.example/page"},
                ]
                for hdrs in csrf_cases:
                    req = Request(
                        f"http://127.0.0.1:{port}/api/refresh",
                        method="POST",
                        data=b"",
                        headers=hdrs,
                    )
                    with self.assertRaises(HTTPError, msg=f"Devrait être 403 pour {hdrs}") as ctx:
                        urlopen(req, timeout=5)
                    self.assertEqual(ctx.exception.code, 403)
                    ctx.exception.close()

                # 4. Limitation de concurrence : un 2e POST simultané reçoit 429
                valid_headers = {
                    "X-GeoWatch-Request": "1",
                    "Origin": f"http://127.0.0.1:{port}",
                    "Sec-Fetch-Site": "same-origin",
                }
                first_status: list[int] = []

                def do_first_refresh() -> None:
                    req1 = Request(
                        f"http://127.0.0.1:{port}/api/refresh",
                        method="POST",
                        data=b"",
                        headers=valid_headers,
                    )
                    with urlopen(req1, timeout=5) as r1:
                        first_status.append(r1.status)

                t1 = threading.Thread(target=do_first_refresh)
                t1.start()
                self.assertTrue(entered.wait(timeout=3))

                req2 = Request(
                    f"http://127.0.0.1:{port}/api/refresh",
                    method="POST",
                    data=b"",
                    headers=valid_headers,
                )
                with self.assertRaises(HTTPError) as ctx2:
                    urlopen(req2, timeout=5)
                self.assertEqual(ctx2.exception.code, 429)
                ctx2.exception.close()

                release.set()
                t1.join(timeout=5)
                self.assertEqual(first_status, [200])
            finally:
                release.set()
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
