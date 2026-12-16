"""Tests unitaires pour la traduction en français des résumés et l'affichage des drapeaux."""

from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import tempfile
import unittest

from geowatch.config import load_config
from geowatch.engine import GeoWatchEngine
from geowatch.models import Article
from geowatch.renderers import (
    digest_to_dict,
    is_live_article,
    render_digest_html,
    render_digest_json,
    render_digest_markdown,
)
from geowatch.storage import Storage
from geowatch.translator import (
    get_language_info,
    normalize_lang_code,
    translate_articles_summaries,
)


class TestTranslatorAndCards(unittest.TestCase):
    def test_language_normalization_and_flags(self) -> None:
        self.assertEqual(normalize_lang_code("en-US"), "en")
        self.assertEqual(normalize_lang_code("English"), "en")
        self.assertEqual(normalize_lang_code("fr_FR"), "fr")
        self.assertEqual(normalize_lang_code("Spanish"), "es")
        self.assertEqual(normalize_lang_code("German"), "de")
        self.assertEqual(normalize_lang_code("Chinese"), "zh")
        self.assertEqual(normalize_lang_code(""), "unknown")

        en_info = get_language_info("en")
        self.assertEqual(en_info.code, "en")
        self.assertEqual(en_info.label, "Anglais")
        self.assertEqual(en_info.flag, "🇬🇧")

        fr_info = get_language_info("fr")
        self.assertEqual(fr_info.code, "fr")
        self.assertEqual(fr_info.label, "Français")
        self.assertEqual(fr_info.flag, "🇫🇷")

        unknown_info = get_language_info("unknown")
        self.assertEqual(unknown_info.flag, "🌐")

    def test_translate_articles_skips_french_and_deduplicates(self) -> None:
        now = datetime(2026, 12, 16, 8, 0, tzinfo=timezone.utc)
        calls: list[tuple[str, str]] = []

        def fake_translator(text: str, lang: str) -> tuple[str, str]:
            calls.append((text, lang))
            return f"[FR] {text}", "en" if lang == "unknown" else lang

        art_fr = Article(
            title="Sommet européen à Paris",
            url="https://example.com/fr",
            source_name="Le Monde",
            published_at=now,
            summary="Les dirigeants européens se réunissent à Paris.",
            lang="fr",
        )
        art_en = Article(
            title="UN summit opens in Geneva",
            url="https://example.com/en",
            source_name="BBC News",
            published_at=now,
            summary="World leaders gather for diplomacy talks.",
            lang="en",
        )
        art_unknown = Article(
            title="Summit update",
            url="https://example.com/unk",
            source_name="Wire",
            published_at=now,
            summary="Emergency session convened.",
            lang="unknown",
        )

        updated = translate_articles_summaries(
            [art_fr, art_en, art_unknown],
            translator_fn=fake_translator,
        )

        self.assertEqual(len(calls), 4)  # 2 titres + 2 résumés (en & unknown), 0 pour fr
        self.assertEqual(art_fr.title_fr, art_fr.title)
        self.assertEqual(art_fr.summary_fr, art_fr.summary)
        self.assertEqual(art_en.title_fr, "[FR] UN summit opens in Geneva")
        self.assertEqual(art_en.summary_fr, "[FR] World leaders gather for diplomacy talks.")
        self.assertEqual(art_unknown.title_fr, "[FR] Summit update")
        self.assertEqual(art_unknown.summary_fr, "[FR] Emergency session convened.")
        self.assertEqual(art_unknown.lang, "en")
        self.assertEqual(set(updated.keys()), {art_fr.id, art_en.id, art_unknown.id})

    def test_storage_migration_and_translation_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "legacy.db"
            # Crée une ancienne base sans la colonne summary_fr
            conn = sqlite3.connect(db_path)
            conn.execute(
                """
                CREATE TABLE articles (
                    id TEXT PRIMARY KEY,
                    canonical_url TEXT NOT NULL,
                    url TEXT NOT NULL,
                    title TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    source_name TEXT NOT NULL,
                    lang TEXT NOT NULL,
                    source_weight REAL NOT NULL,
                    region_hint TEXT NOT NULL,
                    countries_json TEXT NOT NULL,
                    regions_json TEXT NOT NULL,
                    organizations_json TEXT NOT NULL,
                    topics_json TEXT NOT NULL,
                    matched_keywords_json TEXT NOT NULL,
                    base_score REAL NOT NULL,
                    published_at TEXT NOT NULL,
                    fetched_at TEXT NOT NULL
                )
                """
            )
            conn.commit()
            conn.close()

            storage = Storage(db_path)
            now = datetime.now(timezone.utc)
            art = Article(
                title="Sanctions announced against Tehran",
                url="https://example.com/sanctions",
                source_name="BBC News",
                published_at=now,
                summary="New economic measures target energy exports.",
                lang="en",
            )
            self.assertEqual(storage.save_articles([art]), 1)

            storage.update_translations(
                {
                    art.id: (
                        "Sanctions annoncées contre Téhéran",
                        "De nouvelles mesures économiques ciblent les exportations d'énergie.",
                        "en",
                    )
                }
            )
            loaded = storage.get_recent_articles(hours=24)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0].title_fr, "Sanctions annoncées contre Téhéran")
            self.assertEqual(
                loaded[0].summary_fr,
                "De nouvelles mesures économiques ciblent les exportations d'énergie.",
            )

            # Une recherche en français trouve aussi le titre et le résumé traduits
            found = storage.search_articles(query="exportations")
            self.assertEqual(len(found), 1)
            found_title = storage.search_articles(query="Téhéran")
            self.assertEqual(len(found_title), 1)

    def test_digest_cards_render_french_summary_and_origin_flag(self) -> None:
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
  min_cluster_score: 5.0
gdelt:
  enabled: false
rss_feeds: []
""",
                encoding="utf-8",
            )
            cfg = load_config(cfg_file)
            now = datetime(2026, 12, 16, 8, 0, tzinfo=timezone.utc)
            translate_calls = 0

            def fake_translator(text: str, lang: str) -> tuple[str, str]:
                nonlocal translate_calls
                translate_calls += 1
                mapping = {
                    "European leaders discuss peace deal in Geneva": "Les dirigeants européens discutent d'un accord de paix à Genève",
                    "European leaders discuss a peace deal in Geneva.": "Les dirigeants européens discutent d'un accord de paix à Genève.",
                    "Cumbre latinoamericana en Madrid": "Sommet latino-américain à Madrid",
                    "La cumbre latinoamericana comienza en Madrid.": "Le sommet latino-américain s'ouvre à Madrid.",
                }
                return mapping.get(text, text), lang

            sample = [
                Article(
                    title="European leaders discuss peace deal in Geneva",
                    url="https://bbc.co.uk/geneva-peace",
                    source_name="BBC News - World",
                    published_at=now,
                    summary="European leaders discuss a peace deal in Geneva.",
                    lang="en",
                    source_weight=1.35,
                ),
                Article(
                    title="Cumbre latinoamericana en Madrid",
                    url="https://elpais.com/madrid-cumbre",
                    source_name="El País",
                    published_at=now,
                    summary="La cumbre latinoamericana comienza en Madrid.",
                    lang="es",
                    source_weight=1.2,
                ),
                Article(
                    title="Sommet diplomatique entre la France et l'Allemagne",
                    url="https://lemonde.fr/paris-berlin",
                    source_name="Le Monde - International",
                    published_at=now,
                    summary="Paris et Berlin renforcent leur coopération stratégique.",
                    lang="fr",
                    source_weight=1.3,
                ),
            ]

            engine = GeoWatchEngine(
                cfg,
                rss_fetcher=lambda _c: list(sample),
                gdelt_fetcher=lambda _c: [],
                translator=fake_translator,
            )

            dres = engine.run_digest(collect=True, send_external=False, now=now)
            self.assertEqual(translate_calls, 4)  # 2 titres + 2 résumés (en + es), pas fr

            # Second digest -> utilise le cache SQLite, 0 nouvel appel de traduction
            dres2 = engine.run_digest(collect=False, send_external=False, now=now)
            self.assertEqual(translate_calls, 4)

            payload = digest_to_dict(dres2.report, tz_name=cfg.timezone)
            stories_by_lang = {s["lang"]: s for s in payload["clusters"]}  # type: ignore[index]

            self.assertEqual(
                stories_by_lang["en"]["title"],
                "Les dirigeants européens discutent d'un accord de paix à Genève",
            )
            self.assertEqual(
                stories_by_lang["en"]["original_title"],
                "European leaders discuss peace deal in Geneva",
            )
            self.assertEqual(
                stories_by_lang["en"]["summary"],
                "Les dirigeants européens discutent d'un accord de paix à Genève.",
            )
            self.assertEqual(stories_by_lang["en"]["lang_flag"], "🇬🇧")
            self.assertEqual(stories_by_lang["en"]["lang_label"], "Anglais")

            self.assertEqual(
                stories_by_lang["es"]["title"],
                "Sommet latino-américain à Madrid",
            )
            self.assertEqual(
                stories_by_lang["es"]["summary"],
                "Le sommet latino-américain s'ouvre à Madrid.",
            )
            self.assertEqual(stories_by_lang["es"]["lang_flag"], "🇪🇸")
            self.assertEqual(stories_by_lang["es"]["lang_label"], "Espagnol")

            self.assertEqual(
                stories_by_lang["fr"]["summary"],
                "Paris et Berlin renforcent leur coopération stratégique.",
            )
            self.assertEqual(stories_by_lang["fr"]["lang_flag"], "🇫🇷")
            self.assertEqual(stories_by_lang["fr"]["lang_label"], "Français")

            html = render_digest_html(dres2.report, tz_name=cfg.timezone)
            self.assertIn("Les dirigeants européens discutent d&#39;un accord de paix à Genève.", html)
            self.assertIn("Le sommet latino-américain s&#39;ouvre à Madrid.", html)
            self.assertIn("🇬🇧", html)
            self.assertIn("🇪🇸", html)

            raw_json = render_digest_json(dres2.report, tz_name=cfg.timezone, live_mode=False)
            self.assertIn('"live_mode":false', raw_json)
            self.assertIn("Les dirigeants européens discutent d'un accord de paix à Genève.", raw_json)

            md = render_digest_markdown(dres2.report, tz_name=cfg.timezone)
            self.assertIn("🇬🇧 Anglais", md)
            self.assertIn("🇪🇸 Espagnol", md)
            self.assertIn("🇫🇷 Français", md)

    def test_all_clusters_matches_country_and_topic_counts(self) -> None:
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
  top_stories_count: 1
  max_per_region: 1
  min_cluster_score: 5.0
gdelt:
  enabled: false
rss_feeds: []
""",
                encoding="utf-8",
            )
            cfg = load_config(cfg_file)
            now = datetime(2026, 12, 16, 8, 0, tzinfo=timezone.utc)
            sample = [
                Article(
                    title="France announces defense treaty with Japan at Tokyo summit",
                    url="https://example.com/fr-1",
                    source_name="BBC News",
                    published_at=now,
                    summary="Defense officials met in Tokyo.",
                    lang="en",
                    source_weight=1.3,
                ),
                Article(
                    title="Parliamentary budget vote sparks strikes across France",
                    url="https://example.com/fr-2",
                    source_name="France 24",
                    published_at=now,
                    summary="Lawmakers voted on the national budget.",
                    lang="en",
                    source_weight=1.2,
                ),
                Article(
                    title="Severe drought hits southern France agricultural exports",
                    url="https://example.com/fr-3",
                    source_name="RFI",
                    published_at=now,
                    summary="Farmers warned of lower harvests this season.",
                    lang="en",
                    source_weight=1.1,
                ),
            ]
            engine = GeoWatchEngine(
                cfg,
                rss_fetcher=lambda _c: list(sample),
                gdelt_fetcher=lambda _c: [],
                translator=lambda text, lang: (f"[FR] {text}", lang),
            )
            dres = engine.run_digest(collect=True, send_external=False, now=now)
            payload = digest_to_dict(dres.report, tz_name=cfg.timezone)

            # Vue par défaut limitée à 1 à la Une et 1 par région, mais clusters contient bien les 3 (dédupliqués)
            self.assertEqual(len(payload["top_story_ids"]), 1)  # type: ignore[arg-type]
            self.assertEqual(len(payload["clusters"]), 3)  # type: ignore[arg-type]
            self.assertEqual(payload["country_counts"]["France"], 3)  # type: ignore[index]
            # Vérifie que chaque compteur pays/thème correspond exactement à clusters
            all_clusters = payload["clusters"]  # type: ignore[assignment]
            for country, count in payload["country_counts"].items():  # type: ignore[union-attr]
                actual = sum(1 for c in all_clusters if country in c["countries"])
                self.assertEqual(actual, count)
            for topic, count in payload["topic_counts"].items():  # type: ignore[union-attr]
                actual = sum(1 for c in all_clusters if topic in c["topics"])
                self.assertEqual(actual, count)
            # Tous les clusters dans all_clusters (même hors top_stories) ont titre + résumé traduits en français
            for c in all_clusters:
                self.assertTrue(str(c["title"]).startswith("[FR] "))
                self.assertTrue(str(c["summary"]).startswith("[FR] "))

    def test_is_live_article_detection(self) -> None:
        now = datetime(2026, 12, 16, 8, 0, tzinfo=timezone.utc)
        live_fr = Article(
            title="EN DIRECT, guerre en Ukraine : frappes sur Kiev",
            url="https://www.lemonde.fr/international/live/2026/12/16/ukraine.html",
            source_name="Le Monde",
            published_at=now,
            lang="fr",
        )
        live_en = Article(
            title="Live: G20 summit enters final day",
            url="https://www.france24.com/en/20261216-live-g20",
            source_name="France 24",
            published_at=now,
            lang="en",
        )
        normal = Article(
            title="How citizens live under economic sanctions",
            url="https://example.com/news/sanctions-impact",
            source_name="BBC News",
            published_at=now,
            summary="Families describe daily life in the capital.",
            lang="en",
        )
        self.assertTrue(is_live_article(live_fr))
        self.assertTrue(is_live_article(live_en))
        self.assertFalse(is_live_article(normal))


if __name__ == "__main__":
    unittest.main()
