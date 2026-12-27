"""Tests d'intégration du clustering multi-sources et du moteur GeoWatchEngine."""

from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
from pathlib import Path
import unittest

from geowatch.classifier import enrich_article
from geowatch.cli import main as cli_main
from geowatch.clustering import cluster_articles
from geowatch.config import load_config
from geowatch.engine import GeoWatchEngine
from geowatch.models import Article

from tests.helpers import temp_config


class TestEngineAndClustering(unittest.TestCase):
    def setUp(self) -> None:
        self.base_cfg = load_config(Path(__file__).resolve().parent.parent / "config.yaml")

    def test_multisource_clustering_boosts_score_and_flags_critical(self) -> None:
        now = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)

        a1 = enrich_article(
            Article(
                title="Ukraine and Russia agree on temporary ceasefire after Geneva summit",
                url="https://bbc.co.uk/news/ukraine-ceasefire",
                source_name="BBC News - World",
                published_at=now,
                summary="Diplomatic negotiators reached a ceasefire deal in Geneva.",
                source_weight=1.35,
            ),
            self.base_cfg,
            now=now,
        )
        a2 = enrich_article(
            Article(
                title="Geneva summit: Ukraine and Russia agree to temporary ceasefire",
                url="https://aljazeera.com/news/ukraine-ceasefire",
                source_name="Al Jazeera - All News",
                published_at=now,
                summary="International mediators confirmed the ceasefire agreement.",
                source_weight=1.25,
            ),
            self.base_cfg,
            now=now,
        )
        a3 = enrich_article(
            Article(
                title="Brazil opens new cultural museum in Sao Paulo",
                url="https://example.com/brazil-museum",
                source_name="MercoPress",
                published_at=now,
                source_weight=1.0,
            ),
            self.base_cfg,
            now=now,
        )

        clusters = cluster_articles([a1, a2, a3], self.base_cfg)
        self.assertEqual(len(clusters), 2)
        top = clusters[0]
        self.assertEqual(top.source_count, 2)
        self.assertTrue(top.is_critical)
        self.assertGreaterEqual(top.score, 70.0)
        self.assertIn("Ukraine", top.countries)
        self.assertIn("Russie", top.countries)

    def test_multilingual_clustering_merges_fr_and_en_articles(self) -> None:
        now = datetime(2026, 12, 16, 8, 0, tzinfo=timezone.utc)

        art_fr = enrich_article(
            Article(
                title="Ukraine-Russie : un échange massif de prisonniers débute à la frontière",
                title_fr="Ukraine-Russie : un échange massif de prisonniers débute à la frontière",
                url="https://lemonde.fr/ukraine-prisonniers",
                source_name="Le Monde - International",
                published_at=now,
                summary="Kiev et Moscou échangent plusieurs centaines de prisonniers.",
                lang="fr",
                source_weight=1.30,
            ),
            self.base_cfg,
            now=now,
        )
        art_en = enrich_article(
            Article(
                title="Russia and Ukraine begin major prisoner exchange at border",
                title_fr="La Russie et l'Ukraine entament un échange majeur de prisonniers à la frontière",
                url="https://bbc.co.uk/news/ukraine-prisoner-swap",
                source_name="BBC News - World",
                published_at=now,
                summary="Hundreds of captives are being exchanged along the border.",
                lang="en",
                source_weight=1.35,
            ),
            self.base_cfg,
            now=now,
        )
        unrelated_en = enrich_article(
            Article(
                title="Ukraine unveils new digital tax portal for tech startups",
                title_fr="L'Ukraine dévoile un nouveau portail fiscal numérique pour les startups",
                url="https://bbc.co.uk/news/ukraine-tax-portal",
                source_name="BBC News - World",
                published_at=now,
                summary="The ministry launched an online portal for small businesses.",
                lang="en",
                source_weight=1.10,
            ),
            self.base_cfg,
            now=now,
        )

        clusters = cluster_articles([art_fr, art_en, unrelated_en], self.base_cfg)
        self.assertEqual(len(clusters), 2)
        merged = clusters[0]
        self.assertEqual(merged.source_count, 2)
        self.assertEqual(
            set(merged.sources),
            {"Le Monde - International", "BBC News - World"},
        )
        self.assertIn("Ukraine", merged.countries)
        self.assertIn("Russie", merged.countries)

    def test_engine_check_and_digest_end_to_end(self) -> None:
        extra_yaml = """
alerts:
  enabled: true
  min_cluster_score: 70.0
  min_sources_for_alert: 2
  single_source_override_score: 85.0
  critical_keywords: ["ceasefire", "cessez-le-feu", "sanctions", "coup d'état", "missile"]
digest:
  top_stories_count: 5
  max_per_region: 4
  min_cluster_score: 10.0
  save_markdown: true
  save_html: true
"""
        with temp_config(extra_yaml) as (tmp, cfg_file, cfg):
            now = datetime.now(timezone.utc)
            sample_rss = [
                Article(
                    title="Ceasefire deal signed between Israel and Lebanon after UN talks",
                    url="https://bbc.co.uk/mideast-ceasefire",
                    source_name="BBC News - World",
                    published_at=now,
                    summary="UN Security Council welcomed the ceasefire agreement.",
                    source_weight=1.35,
                ),
                Article(
                    title="Israel and Lebanon sign ceasefire deal after UN negotiations",
                    url="https://france24.com/en/mideast-ceasefire",
                    source_name="France 24 - World",
                    published_at=now,
                    summary="Diplomats praised the ceasefire agreement in Beirut.",
                    source_weight=1.25,
                ),
                Article(
                    title="Nouvelles sanctions économiques annoncées par l'Union européenne contre Téhéran",
                    url="https://lemonde.fr/iran-sanctions",
                    source_name="Le Monde - International",
                    published_at=now,
                    summary="Les ministres européens ciblent le secteur énergétique iranien.",
                    source_weight=1.30,
                ),
            ]

            engine = GeoWatchEngine(
                cfg,
                rss_fetcher=lambda _c: list(sample_rss),
                gdelt_fetcher=lambda _c: [],
                translator=lambda text, lang: (text, lang),
            )

            # 1er check -> envoie 1 alerte critique et écrit le log d'alerte
            check1 = engine.run_check(send_alerts=True, now=now)
            self.assertEqual(check1.fetched_count, 3)
            self.assertEqual(check1.new_count, 3)
            self.assertEqual(check1.alerts_sent, 1)

            # 2e check identique -> pas de doublon d'alerte
            check2 = engine.run_check(send_alerts=True, now=now)
            self.assertEqual(check2.new_count, 0)
            self.assertEqual(check2.alerts_sent, 0)

            # Digest -> génère Markdown + HTML
            dres = engine.run_digest(collect=False, now=now)
            self.assertEqual(dres.report.total_articles, 3)
            self.assertGreaterEqual(dres.report.total_clusters, 2)
            md_file = tmp / "output" / "latest.md"
            html_file = tmp / "output" / "latest.html"
            self.assertTrue(md_file.exists())
            self.assertTrue(html_file.exists())
            md_text = md_file.read_text(encoding="utf-8")
            self.assertIn("À la Une mondiale", md_text)
            self.assertIn("Moyen-Orient & Afrique du Nord", md_text)

            # Vérification des commandes CLI search & stats avec capture stdout
            stats_buf = io.StringIO()
            with redirect_stdout(stats_buf):
                rc_stats = cli_main(["--config", str(cfg_file), "stats"])
            self.assertEqual(rc_stats, 0)
            self.assertIn("3 articles totaux", stats_buf.getvalue())
            self.assertIn("Iran", stats_buf.getvalue())

            search_buf = io.StringIO()
            with redirect_stdout(search_buf):
                rc_search = cli_main(["--config", str(cfg_file), "search", "--country", "Iran"])
            self.assertEqual(rc_search, 0)
            self.assertIn("Téhéran", search_buf.getvalue())


if __name__ == "__main__":
    unittest.main()
