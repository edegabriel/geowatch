"""Tests unitaires et d'intégration pour le serveur Web local et le rendu HTML interactif."""

from datetime import datetime, timezone
import json
import unittest
from urllib.request import Request, urlopen

from geowatch.engine import GeoWatchEngine
from geowatch.models import Article

from tests.helpers import running_web_server, temp_config


class TestWebServer(unittest.TestCase):
    def test_web_endpoints_and_refresh(self) -> None:
        with temp_config("digest:\n  min_cluster_score: 10.0\n") as (_tmp, _cfg_file, cfg):
            now = datetime.now(timezone.utc)
            sample = [
                Article(
                    title="Sommet diplomatique entre la France et l'Allemagne à Berlin",
                    url="https://example.com/fr-de",
                    source_name="Le Monde",
                    published_at=now,
                    summary="Les dirigeants évoquent la défense européenne.",
                    lang="fr",
                    source_weight=1.3,
                )
            ]
            engine = GeoWatchEngine(
                cfg,
                rss_fetcher=lambda _c: list(sample),
                gdelt_fetcher=lambda _c: [],
                translator=lambda text, lang: (text, lang),
            )

            with running_web_server(engine) as port:
                # 1. Health check
                with urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertEqual(json.loads(resp.read().decode("utf-8"))["status"], "ok")

                # 2. Refresh via POST /api/refresh (avec en-tête anti-CSRF)
                req = Request(
                    f"http://127.0.0.1:{port}/api/refresh",
                    method="POST",
                    data=b"",
                    headers={"X-GeoWatch-Request": "1"},
                )
                with urlopen(req, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    refresh_data = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(refresh_data["new_count"], 1)
                    self.assertGreaterEqual(refresh_data["total_clusters"], 1)

                # 3. HTML dashboard GET / (shell statique découplé)
                with urlopen(f"http://127.0.0.1:{port}/", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    html = resp.read().decode("utf-8")
                    self.assertIn("GeoWatch — Veille Internationale", html)
                    self.assertIn("Actualiser la veille", html)
                    self.assertIn('id="themeToggle"', html)
                    self.assertIn('id="themeMenu"', html)
                    self.assertIn('data-theme-value="system"', html)
                    self.assertIn('src="js/app.js"', html)

                # 4. Assets statiques CSS et JS servis depuis docs/
                with urlopen(f"http://127.0.0.1:{port}/style.css", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertIn("text/css", resp.headers.get("Content-Type", ""))
                    css = resp.read().decode("utf-8")
                    self.assertIn(".lang-flag", css)
                    self.assertIn('[data-theme="light"]', css)

                for js_path, marker in (
                    ("/js/app.js", "data.json"),
                    ("/js/sanitize.js", "sanitizeUrl"),
                    ("/js/theme.js", "geowatch-theme"),
                    ("/js/share.js", "mailto:"),
                ):
                    with urlopen(f"http://127.0.0.1:{port}{js_path}", timeout=5) as resp:
                        self.assertEqual(resp.status, 200)
                        self.assertIn("javascript", resp.headers.get("Content-Type", ""))
                        self.assertIn(marker, resp.read().decode("utf-8"))

                # 5. Live JSON GET /data.json et /api/digest.json (format dédupliqué)
                for endpoint in ("/data.json", "/api/digest.json"):
                    with urlopen(f"http://127.0.0.1:{port}{endpoint}", timeout=5) as resp:
                        self.assertEqual(resp.status, 200)
                        digest_json = json.loads(resp.read().decode("utf-8"))
                        self.assertTrue(digest_json["live_mode"])
                        self.assertEqual(digest_json["total_articles"], 1)
                        self.assertEqual(len(digest_json["clusters"]), 1)
                        self.assertEqual(
                            digest_json["top_story_ids"],
                            [digest_json["clusters"][0]["cluster_id"]],
                        )
                        self.assertEqual(digest_json["clusters"][0]["countries"][0], "Allemagne")
                        self.assertIn("Sommet diplomatique", digest_json["clusters"][0]["title"])


if __name__ == "__main__":
    unittest.main()
