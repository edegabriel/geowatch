"""Tests unitaires pour la détection géographique et la classification par règles."""

from datetime import datetime, timezone
from pathlib import Path
import unittest

from geowatch.classifier import enrich_article, is_excluded
from geowatch.config import load_config
from geowatch.geo import detect_geo
from geowatch.models import Article


class TestGeoAndClassifier(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = load_config(Path(__file__).resolve().parent.parent / "config.yaml")

    def test_detect_geo_countries_and_orgs(self) -> None:
        res = detect_geo(
            "Sommet OTAN à Washington : la France et l'Ukraine discutent d'un cessez-le-feu avec Moscou",
            "Les dirigeants européens et américains ont évoqué de nouvelles sanctions.",
        )
        self.assertIn("États-Unis", res.countries)
        self.assertIn("France", res.countries)
        self.assertIn("Ukraine", res.countries)
        self.assertIn("Russie", res.countries)
        self.assertIn("OTAN", res.organizations)

    def test_detect_geo_avoids_substring_false_positives(self) -> None:
        res = detect_geo(
            "Minimaliste status report on local cultural festival",
            "Focus on US domestic policy without mentioning African states.",
        )
        self.assertNotIn("Mali", res.countries)
        self.assertIn("États-Unis", res.countries)  # "US" majuscule explicite présent

        res2 = detect_geo("Minimaliste status report", "Local technology update without countries.")
        self.assertEqual(res2.countries, [])

    def test_classifier_scores_critical_geopolitics_higher(self) -> None:
        now = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)
        crit = Article(
            title="Coup d'État militaire au Niger : la CEDEAO et l'ONU réagissent",
            url="https://example.com/niger-coup",
            source_name="BBC News - World",
            published_at=now,
            summary="L'état d'urgence et la fermeture des frontières ont été décrétés à Niamey.",
            source_weight=1.3,
        )
        routine = Article(
            title="Tourism rises slightly in Portugal",
            url="https://example.com/portugal-tourism",
            source_name="Local Blog",
            published_at=now,
            summary="Visitors enjoyed sunny weather in Lisbon.",
            source_weight=1.0,
        )
        enrich_article(crit, self.cfg, now=now)
        enrich_article(routine, self.cfg, now=now)

        self.assertGreater(crit.base_score, routine.base_score + 30.0)
        self.assertIn("Niger", crit.countries)
        self.assertIn("ONU", crit.organizations)
        self.assertIn("Politique & Élections", crit.topics)

    def test_exclude_keywords(self) -> None:
        art = Article(
            title="Ligue 1 : le PSG s'impose face à Marseille",
            url="https://example.com/foot",
            source_name="Sport",
            published_at=datetime.now(timezone.utc),
        )
        self.assertTrue(is_excluded(art, self.cfg.exclude_keywords))


if __name__ == "__main__":
    unittest.main()
