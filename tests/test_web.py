"""Tests unitaires et d'intégration pour le serveur Web local et le rendu HTML interactif."""

from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen

from geowatch.config import load_config
from geowatch.engine import GeoWatchEngine
from geowatch.models import Article
from geowatch.web import create_web_server


class TestWebServer(unittest.TestCase):
    def test_web_endpoints_and_refresh(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            cfg_file = tmp / "config.yaml"
            cfg_file.write_text(
                f"""
general:
  timezone: "Europe/Paris"
  database_path: "{tmp / 'data' / 'watch.db'}"
  output_dir: "{tmp / 'output'}"
digest:
  min_cluster_score: 10.0
gdelt:
  enabled: false
rss_feeds: []
""",
                encoding="utf-8",
            )
            cfg = load_config(cfg_file)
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

            server = create_web_server(engine, host="127.0.0.1", port=0)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            try:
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

                with urlopen(f"http://127.0.0.1:{port}/js/app.js", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertIn("javascript", resp.headers.get("Content-Type", ""))
                    self.assertIn("data.json", resp.read().decode("utf-8"))

                with urlopen(f"http://127.0.0.1:{port}/js/theme.js", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertIn("javascript", resp.headers.get("Content-Type", ""))
                    self.assertIn("geowatch-theme", resp.read().decode("utf-8"))

                with urlopen(f"http://127.0.0.1:{port}/js/share.js", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertIn("javascript", resp.headers.get("Content-Type", ""))
                    self.assertIn("mailto:", resp.read().decode("utf-8"))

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
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
