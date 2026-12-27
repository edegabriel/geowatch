"""Tests unitaires pour la traduction en français des textes et l'affichage des drapeaux."""

from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import requests

from geowatch.engine import GeoWatchEngine
from geowatch.models import Article
from geowatch.renderers import (
    digest_to_dict,
    render_digest_html,
    render_digest_json,
    render_digest_markdown,
)
from geowatch.storage import Storage
from geowatch.translator import (
    _split_text_for_mymemory,
    detect_likely_language,
    get_language_info,
    normalize_lang_code,
    translate_articles,
    translate_to_french,
)

from tests.helpers import temp_config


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

        updated = translate_articles(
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
        with temp_config("digest:\n  min_cluster_score: 5.0\n") as (_tmp, _cfg_file, cfg):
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

            engine.run_digest(collect=True, now=now)
            self.assertEqual(translate_calls, 4)  # 2 titres + 2 résumés (en + es), pas fr

            # Second digest -> utilise le cache SQLite, 0 nouvel appel de traduction
            dres2 = engine.run_digest(collect=False, now=now)
            self.assertEqual(translate_calls, 4)

            payload = digest_to_dict(dres2.report, tz_name=cfg.timezone)
            stories_by_lang = {s["lang"]: s for s in payload["clusters"]}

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
        extra_yaml = """
digest:
  top_stories_count: 1
  max_per_region: 1
  min_cluster_score: 5.0
"""
        with temp_config(extra_yaml) as (_tmp, _cfg_file, cfg):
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
            dres = engine.run_digest(collect=True, now=now)
            payload = digest_to_dict(dres.report, tz_name=cfg.timezone)

            self.assertEqual(len(payload["top_story_ids"]), 1)
            self.assertEqual(len(payload["clusters"]), 3)
            self.assertEqual(payload["country_counts"]["France"], 3)

            all_clusters = payload["clusters"]
            for country, count in payload["country_counts"].items():
                actual = sum(1 for c in all_clusters if country in c["countries"])
                self.assertEqual(actual, count)
            for topic, count in payload["topic_counts"].items():
                actual = sum(1 for c in all_clusters if topic in c["topics"])
                self.assertEqual(actual, count)
            for c in all_clusters:
                self.assertTrue(c["title"].startswith("[FR] "))
                self.assertTrue(c["summary"].startswith("[FR] "))

    def test_detect_likely_language_and_mislabeled_fr_article(self) -> None:
        self.assertEqual(
            detect_likely_language(
                "Russian strikes kill civilians in Ukraine ahead of the Christmas truce"
            ),
            "en",
        )
        self.assertEqual(
            detect_likely_language(
                "Gli studenti serbi scelgono l’ex governatore della Banca Nazionale dopo le elezioni"
            ),
            "it",
        )
        self.assertEqual(
            detect_likely_language(
                "Les dirigeants européens se réunissent à Paris pour évoquer la sécurité en Ukraine"
            ),
            "fr",
        )

        now = datetime(2026, 12, 23, 8, 0, tzinfo=timezone.utc)
        art_it_as_fr = Article(
            title="Il governo italiano annuncia nuove sanzioni contro la Russia dopo l'attacco",
            url="https://example.com/it-as-fr",
            source_name="GDELT Francophone",
            published_at=now,
            summary="Secondo i media italiani, l'accordo della coalizione è stato approvato oggi.",
            lang="fr",
        )
        art_en_as_fr = Article(
            title="World leaders warn that sanctions will remain after the summit talks",
            url="https://example.com/en-as-fr",
            source_name="GDELT Francophone",
            published_at=now,
            summary="Officials said they would continue talks with their allies during the crisis.",
            lang="fr",
        )
        updated = translate_articles(
            [art_it_as_fr, art_en_as_fr],
            translator_fn=lambda text, lang: (f"[FR:{lang}] {text}", lang),
        )
        self.assertEqual(art_it_as_fr.lang, "it")
        self.assertTrue(art_it_as_fr.title_fr.startswith("[FR:it] "))
        self.assertTrue(art_it_as_fr.summary_fr.startswith("[FR:it] "))
        self.assertEqual(art_en_as_fr.lang, "en")
        self.assertTrue(art_en_as_fr.title_fr.startswith("[FR:en] "))
        self.assertEqual(get_language_info(art_it_as_fr.lang).flag, "🇮🇹")
        self.assertEqual(get_language_info(art_en_as_fr.lang).flag, "🇬🇧")
        self.assertEqual(set(updated.keys()), {art_it_as_fr.id, art_en_as_fr.id})

    def test_untranslated_echo_and_error_cache_self_heal(self) -> None:
        now = datetime(2026, 12, 23, 8, 0, tzinfo=timezone.utc)
        en_title = "Russian strikes kill civilians in Ukraine ahead of the Christmas truce"
        it_summary = "Secondo i media americani il raid potrebbe partire dopo l'insediamento del Congresso."

        art_en = Article(
            title=en_title,
            title_fr=en_title,  # Écho non traduit précédemment mis en cache
            url="https://example.com/echo-en",
            source_name="BBC News",
            published_at=now,
            summary="Officials said the ceasefire talks would continue this week.",
            summary_fr="QUERY LENGTH LIMIT EXCEEDED. MAX ALLOWED QUERY : 500 CHARS",
            lang="en",
        )
        art_it = Article(
            title="Voli spia e truppe a Guantanamo: gli Usa accelerano i preparativi",
            title_fr="Vols d'espionnage et troupes à Guantanamo : les États-Unis accélèrent les préparatifs",
            url="https://example.com/echo-it",
            source_name="La Repubblica - Esteri",
            published_at=now,
            summary=it_summary,
            summary_fr=it_summary,  # Résumé italien resté non traduit en cache
            lang="it",
        )

        def fake_translator(text: str, lang: str) -> tuple[str, str]:
            if text == en_title:
                return "Des frappes russes tuent des civils en Ukraine avant la trêve de Noël", "en"
            if text == it_summary:
                return "Selon les médias américains, le raid pourrait commencer après l'investiture du Congrès.", "it"
            return "Les responsables ont déclaré que les pourparlers de cessez-le-feu se poursuivraient.", lang

        updated = translate_articles([art_en, art_it], translator_fn=fake_translator)
        self.assertIn(art_en.id, updated)
        self.assertIn(art_it.id, updated)
        self.assertIn("trêve de Noël", art_en.title_fr)
        self.assertIn("pourparlers de cessez-le-feu", art_en.summary_fr)
        self.assertIn("Selon les médias américains", art_it.summary_fr)

    def test_provider_cascade_retries_and_mymemory_chunking(self) -> None:
        long_italian = (
            "Secondo i media americani il raid potrebbe partire il 3 gennaio per oscurare "
            "l’insediamento del nuovo Congresso a guida democratica. "
            "Il presidente americano incontra il nuovo premier israeliano e gela Netanyahu su Teheran. "
            "In un’intervista con i media americani il leader ha ribadito che la diplomazia resta aperta, "
            "mentre le truppe nella regione restano in stato di massima allerta dopo le ultime sanzioni "
            "approvate dal Consiglio di sicurezza delle Nazioni Unite a New York."
        )
        self.assertGreater(len(long_italian.encode("utf-8")), 450)
        chunks = _split_text_for_mymemory(long_italian, max_bytes=450)
        self.assertGreaterEqual(len(chunks), 2)
        for chunk in chunks:
            self.assertLessEqual(len(chunk.encode("utf-8")), 450)

        # Simule : Google gtx -> 429, clients5 -> erreur réseau, mobile -> HTML valide
        def fake_request(method: str, url: str, **_kwargs: object) -> MagicMock:
            resp = MagicMock()
            if "translate.googleapis.com" in url:
                resp.status_code = 429
                resp.headers = {}
                resp.raise_for_status.side_effect = requests.HTTPError("429 Too Many Requests")
                return resp
            if "clients5.google.com" in url:
                raise requests.ConnectionError("Connection reset")
            if "translate.google.com/m" in url:
                resp.status_code = 200
                resp.headers = {}
                resp.raise_for_status.return_value = None
                resp.text = (
                    '<html><body><div class="result-container">'
                    "Selon les médias américains, l&#39;accord est confirmé."
                    "</div></body></html>"
                )
                return resp
            raise AssertionError(f"URL inattendue: {url}")

        fake_session = MagicMock(spec=requests.Session)
        fake_session.request.side_effect = fake_request

        with patch("geowatch.translator.time.sleep", return_value=None):
            translated, detected = translate_to_french(
                "Secondo i media americani l'accordo è stato confermato oggi.",
                source_lang="it",
                timeout=5,
                session=fake_session,
            )
        self.assertEqual(translated, "Selon les médias américains, l'accord est confirmé.")
        self.assertEqual(detected, "it")

    def test_mymemory_rejects_error_status_and_echo(self) -> None:
        def fake_request(method: str, url: str, **_kwargs: object) -> MagicMock:
            resp = MagicMock()
            resp.headers = {}
            if "mymemory" not in url:
                raise requests.ConnectionError("Google indisponible")
            resp.status_code = 200
            resp.raise_for_status.return_value = None
            resp.json.return_value = {
                "responseStatus": 403,
                "responseData": {
                    "translatedText": "QUERY LENGTH LIMIT EXCEEDED. MAX ALLOWED QUERY : 500 CHARS"
                },
            }
            return resp

        fake_session = MagicMock(spec=requests.Session)
        fake_session.request.side_effect = fake_request

        with patch("geowatch.translator.time.sleep", return_value=None):
            translated, detected = translate_to_french(
                "World leaders gather in Geneva for emergency diplomacy talks after the strikes.",
                source_lang="en",
                timeout=5,
                session=fake_session,
            )
        self.assertEqual(translated, "")
        self.assertEqual(detected, "en")

    def test_batch_translation_and_origin_flag_in_regions_and_summaryless_cards(self) -> None:
        now = datetime(2026, 12, 23, 8, 0, tzinfo=timezone.utc)
        art_it = Article(
            title="Il governo italiano approva nuove sanzioni contro Mosca",
            url="https://example.com/it-batch",
            source_name="Il Sole 24 Ore - Mondo",
            published_at=now,
            summary="",
            lang="it",
            source_weight=1.2,
        )
        art_it2 = Article(
            title="Vertice europeo a Roma sulla sicurezza nel Mediterraneo",
            url="https://example.com/it-batch-2",
            source_name="La Repubblica - Esteri",
            published_at=now,
            summary="",
            lang="it",
            source_weight=1.2,
        )

        # Vérifie que clients5 batch traduit les 2 titres italiens en une seule requête POST
        call_count = 0

        def fake_batch_request(method: str, url: str, **kwargs: object) -> MagicMock:
            nonlocal call_count
            call_count += 1
            resp = MagicMock()
            resp.status_code = 200
            resp.headers = {}
            resp.raise_for_status.return_value = None
            if "clients5.google.com" in url:
                resp.json.return_value = [
                    "Le gouvernement italien approuve de nouvelles sanctions contre Moscou",
                    "Sommet européen à Rome sur la sécurité en Méditerranée",
                ]
                return resp
            raise AssertionError(f"Requête inattendue: {url}")

        fake_session = MagicMock(spec=requests.Session)
        fake_session.request.side_effect = fake_batch_request

        with patch("geowatch.translator.create_http_session", return_value=fake_session):
            updated = translate_articles([art_it, art_it2], include_summary=False)

        self.assertEqual(call_count, 1)
        self.assertEqual(len(updated), 2)
        self.assertIn("sanctions contre Moscou", art_it.title_fr)
        self.assertIn("sécurité en Méditerranée", art_it2.title_fr)

        # Vérifie aussi que le drapeau 🇮🇹 apparaît en HTML/Markdown même sans résumé
        with temp_config("digest:\n  min_cluster_score: 5.0\n") as (_tmp, _cfg_file, cfg):
            engine = GeoWatchEngine(
                cfg,
                rss_fetcher=lambda _c: [art_it],
                gdelt_fetcher=lambda _c: [],
                translator=lambda text, lang: (
                    "Le gouvernement italien approuve de nouvelles sanctions contre Moscou",
                    lang,
                ),
            )
            dres = engine.run_digest(collect=True, now=now)
            html = render_digest_html(dres.report, tz_name=cfg.timezone)
            md = render_digest_markdown(dres.report, tz_name=cfg.timezone)
            self.assertIn("🇮🇹", html)
            self.assertIn("🇮🇹", md)
            self.assertIn("**Langue d'origine :** 🇮🇹 Italien", md)


if __name__ == "__main__":
    unittest.main()
