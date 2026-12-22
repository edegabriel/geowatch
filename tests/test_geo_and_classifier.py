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

    def test_italian_sources_configured_and_enriched(self) -> None:
        feeds_by_name = {f.name: f for f in self.cfg.rss_feeds}
        self.assertIn("Il Sole 24 Ore - Mondo", feeds_by_name)
        self.assertIn("La Repubblica - Esteri", feeds_by_name)
        self.assertEqual(feeds_by_name["Il Sole 24 Ore - Mondo"].lang, "it")
        self.assertEqual(feeds_by_name["La Repubblica - Esteri"].lang, "it")

        now = datetime(2026, 12, 22, 8, 0, tzinfo=timezone.utc)
        art = Article(
            title="Vertice Ue a Bruxelles : nuove sanzioni contro Mosca per la guerra in Ucraina",
            url="https://www.ilsole24ore.com/art/esempio",
            source_name="Il Sole 24 Ore - Mondo",
            published_at=now,
            summary="I leader europei discutono nuovi dazi e aiuti con gli Usa.",
            lang="it",
            source_weight=1.20,
        )
        enrich_article(art, self.cfg, now=now)
        self.assertIn("Russie", art.countries)
        self.assertIn("Ukraine", art.countries)
        self.assertIn("États-Unis", art.countries)
        self.assertIn("Union européenne", art.organizations)
        self.assertIn("Conflits & Sécurité", art.topics)
        self.assertIn("Économie & Sanctions", art.topics)
        self.assertGreaterEqual(art.base_score, 40.0)

        # Vérifie l'absence de faux positif OTAN sur le mot italien "nato" (= né)
        res_born = detect_geo("Lo scrittore è nato a Roma", "Biografia culturale.")
        self.assertNotIn("OTAN", res_born.organizations)
        self.assertIn("Italie", res_born.countries)


if __name__ == "__main__":
    unittest.main()
