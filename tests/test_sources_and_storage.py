"""Tests unitaires pour les collecteurs RSS/Atom/RDF, GDELT et le stockage SQLite."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from geowatch.config import FeedConfig, GdeltQueryConfig, load_config, parse_digest_time
from geowatch.models import Article
from geowatch.sources.gdelt import parse_gdelt_payload
from geowatch.sources.rss import parse_rss_xml
from geowatch.storage import Storage
from geowatch.timeutils import format_date_slug, resolve_timezone


class TestSourcesAndStorage(unittest.TestCase):
    def test_parse_rss2_and_atom(self) -> None:
        rss_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0">
          <channel>
            <title>Test World</title>
            <item>
              <title>Ukraine and Russia hold talks in Geneva</title>
              <link>https://example.com/news/1?utm_source=rss</link>
              <description>&lt;p&gt;Diplomats met for ceasefire discussions.&lt;/p&gt;</description>
              <pubDate>Fri, 11 Dec 2026 06:30:00 GMT</pubDate>
            </item>
          </channel>
        </rss>"""
        feed = FeedConfig(name="Test RSS", url="https://example.com/rss", lang="en", weight=1.2)
        articles = parse_rss_xml(rss_xml, feed)
        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0].title, "Ukraine and Russia hold talks in Geneva")
        self.assertEqual(articles[0].canonical_url, "https://example.com/news/1")
        self.assertEqual(articles[0].summary, "Diplomats met for ceasefire discussions.")

        atom_xml = """<?xml version="1.0" encoding="UTF-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <title>Atom Feed</title>
          <entry>
            <title>Sommet de l'Union africaine à Addis-Abeba</title>
            <link rel="alternate" href="https://example.com/atom/1" />
            <summary>Les chefs d'État discutent de sécurité au Sahel.</summary>
            <updated>2026-12-11T07:00:00Z</updated>
          </entry>
        </feed>""".encode("utf-8")
        atom_articles = parse_rss_xml(atom_xml, feed)
        self.assertEqual(len(atom_articles), 1)
        self.assertIn("Union africaine", atom_articles[0].title)

    def test_parse_gdelt_payload(self) -> None:
        payload = {
            "articles": [
                {
                    "title": "China and Brazil sign trade agreement",
                    "url": "https://news.example.org/china-brazil",
                    "domain": "news.example.org",
                    "language": "English",
                    "sourcecountry": "Brazil",
                    "seendate": "20261211T051500Z",
                },
                {
                    "title": "Vertice europeo a Roma sulla sicurezza",
                    "url": "https://news.example.it/roma-vertice",
                    "domain": "news.example.it",
                    "language": "",
                    "sourcecountry": "Italy",
                    "seendate": "20261211T060000Z",
                },
            ]
        }
        qcfg = GdeltQueryConfig(name="Diplomacy", query="trade", weight=1.2)
        articles = parse_gdelt_payload(payload, qcfg)
        self.assertEqual(len(articles), 2)
        self.assertEqual(articles[0].source_name, "news.example.org (GDELT)")
        self.assertEqual(articles[0].lang, "en")
        self.assertEqual(articles[0].published_at, datetime(2026, 12, 11, 5, 15, tzinfo=timezone.utc))
        self.assertEqual(articles[1].lang, "unknown")

    def test_storage_deduplication_and_search(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.db"
            storage = Storage(db_path)
            now = datetime.now(timezone.utc)
            art1 = Article(
                title="Accord commercial entre le Japon et l'Inde",
                url="https://example.com/jp-in?utm_source=x",
                source_name="France 24",
                published_at=now,
                countries=["Japon", "Inde"],
                regions=["Asie-Pacifique"],
                topics=["Diplomatie & Traités"],
                base_score=52.0,
            )
            art2 = Article(
                title="Accord commercial entre le Japon et l'Inde",
                url="https://example.com/jp-in",
                source_name="France 24",
                published_at=now,
                countries=["Japon", "Inde"],
                regions=["Asie-Pacifique"],
                topics=["Diplomatie & Traités"],
                base_score=55.0,
            )
            self.assertEqual(storage.save_articles([art1]), 1)
            self.assertEqual(storage.save_articles([art2]), 0)

            found = storage.search_articles(country="Japon")
            self.assertEqual(len(found), 1)
            self.assertEqual(found[0].base_score, 55.0)

            self.assertFalse(storage.is_alert_sent("cluster-1"))
            storage.mark_alert_sent("cluster-1", art1.title, 78.0)
            self.assertTrue(storage.is_alert_sent("cluster-1"))

            # Vérification de la purge automatique des anciens articles
            old_art = Article(
                title="Ancien événement archivé",
                url="https://example.com/old-article",
                source_name="France 24",
                published_at=now - timedelta(days=45),
                base_score=40.0,
            )
            self.assertEqual(storage.save_articles([old_art]), 1)
            deleted = storage.prune_old_articles(retention_days=30, now=now)
            self.assertEqual(deleted, 1)
            remaining = storage.get_recent_articles(hours=24 * 60, now=now)
            self.assertEqual(len(remaining), 1)
            self.assertEqual(remaining[0].id, art1.id)

    def test_config_handles_empty_yaml_sections_and_validates_digest_time(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_file = Path(tmpdir) / "config.yaml"
            cfg_file.write_text(
                "general:\nalerts:\ndigest:\nclustering:\ngdelt:\nweb:\ntranslation:\nfilters:\nrss_feeds:\n",
                encoding="utf-8",
            )
            cfg = load_config(cfg_file)
            self.assertEqual(cfg.digest_time, "08:00")
            self.assertEqual(cfg.rss_feeds, [])
            self.assertEqual(cfg.alerts.critical_keywords, [])

        self.assertEqual(parse_digest_time("9:5"), (9, 5))
        with self.assertRaises(ValueError):
            parse_digest_time("25:00")
        with self.assertRaises(ValueError):
            parse_digest_time("invalid")

    def test_timeutils_fallback_to_utc(self) -> None:
        self.assertEqual(str(resolve_timezone("Invalid/Zone")), "UTC")
        dt = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
        self.assertEqual(format_date_slug(dt, "Invalid/Zone"), "2026-12-23")


if __name__ == "__main__":
    unittest.main()
