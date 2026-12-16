"""Traduction automatique des résumés en français et métadonnées de langue/drapeau."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
import logging
from typing import TYPE_CHECKING, Callable

import requests

if TYPE_CHECKING:
    from .models import Article, DigestReport
    from .storage import Storage

logger = logging.getLogger(__name__)

GOOGLE_TRANSLATE_URL = "https://translate.googleapis.com/translate_a/single"
MYMEMORY_TRANSLATE_URL = "https://api.mymemory.translated.net/get"
USER_AGENT = "GeoWatchBot/0.1 (+https://github.com/local/geowatch)"


@dataclass(frozen=True, slots=True)
class LanguageInfo:
    """Métadonnées d'affichage d'une langue d'origine."""

    code: str
    label: str
    flag: str


_LANGUAGE_REGISTRY: dict[str, LanguageInfo] = {
    "fr": LanguageInfo("fr", "Français", "🇫🇷"),
    "en": LanguageInfo("en", "Anglais", "🇬🇧"),
    "es": LanguageInfo("es", "Espagnol", "🇪🇸"),
    "de": LanguageInfo("de", "Allemand", "🇩🇪"),
    "it": LanguageInfo("it", "Italien", "🇮🇹"),
    "pt": LanguageInfo("pt", "Portugais", "🇵🇹"),
    "ru": LanguageInfo("ru", "Russe", "🇷🇺"),
    "ar": LanguageInfo("ar", "Arabe", "🇸🇦"),
    "zh": LanguageInfo("zh", "Chinois", "🇨🇳"),
    "ja": LanguageInfo("ja", "Japonais", "🇯🇵"),
    "ko": LanguageInfo("ko", "Coréen", "🇰🇷"),
    "nl": LanguageInfo("nl", "Néerlandais", "🇳🇱"),
    "pl": LanguageInfo("pl", "Polonais", "🇵🇱"),
    "tr": LanguageInfo("tr", "Turc", "🇹🇷"),
    "uk": LanguageInfo("uk", "Ukrainien", "🇺🇦"),
    "he": LanguageInfo("he", "Hébreu", "🇮🇱"),
    "hi": LanguageInfo("hi", "Hindi", "🇮🇳"),
    "fa": LanguageInfo("fa", "Persan", "🇮🇷"),
    "sv": LanguageInfo("sv", "Suédois", "🇸🇪"),
    "no": LanguageInfo("no", "Norvégien", "🇳🇴"),
    "da": LanguageInfo("da", "Danois", "🇩🇰"),
    "fi": LanguageInfo("fi", "Finnois", "🇫🇮"),
    "el": LanguageInfo("el", "Grec", "🇬🇷"),
    "ro": LanguageInfo("ro", "Roumain", "🇷🇴"),
    "cs": LanguageInfo("cs", "Tchèque", "🇨🇿"),
    "hu": LanguageInfo("hu", "Hongrois", "🇭🇺"),
    "id": LanguageInfo("id", "Indonésien", "🇮🇩"),
    "vi": LanguageInfo("vi", "Vietnamien", "🇻🇳"),
    "th": LanguageInfo("th", "Thaï", "🇹🇭"),
}

_LANGUAGE_ALIASES: dict[str, str] = {
    "french": "fr",
    "fra": "fr",
    "fre": "fr",
    "english": "en",
    "eng": "en",
    "spanish": "es",
    "spa": "es",
    "german": "de",
    "deu": "de",
    "ger": "de",
    "italian": "it",
    "ita": "it",
    "portuguese": "pt",
    "por": "pt",
    "russian": "ru",
    "rus": "ru",
    "arabic": "ar",
    "ara": "ar",
    "chinese": "zh",
    "zho": "zh",
    "chi": "zh",
    "mandarin": "zh",
    "japanese": "ja",
    "jpn": "ja",
    "korean": "ko",
    "kor": "ko",
    "dutch": "nl",
    "nld": "nl",
    "dut": "nl",
    "polish": "pl",
    "pol": "pl",
    "turkish": "tr",
    "tur": "tr",
    "ukrainian": "uk",
    "ukr": "uk",
    "hebrew": "he",
    "heb": "he",
    "iw": "he",
    "hindi": "hi",
    "hin": "hi",
    "persian": "fa",
    "farsi": "fa",
    "fas": "fa",
    "swedish": "sv",
    "swe": "sv",
    "norwegian": "no",
    "nor": "no",
    "nb": "no",
    "nn": "no",
    "danish": "da",
    "dan": "da",
    "finnish": "fi",
    "fin": "fi",
    "greek": "el",
    "ell": "el",
    "gre": "el",
    "romanian": "ro",
    "ron": "ro",
    "rum": "ro",
    "czech": "cs",
    "ces": "cs",
    "cze": "cs",
    "hungarian": "hu",
    "hun": "hu",
    "indonesian": "id",
    "ind": "id",
    "vietnamese": "vi",
    "vie": "vi",
    "thai": "th",
    "tha": "th",
}

_UNKNOWN_LANG = LanguageInfo("unknown", "Langue d'origine inconnue", "🌐")

TranslatorFn = Callable[[str, str], tuple[str, str]]


def normalize_lang_code(raw: str | None) -> str:
    """Normalise un code ou nom de langue en code ISO-639-1 (ex: 'en-US' -> 'en')."""
    if not raw:
        return "unknown"
    cleaned = raw.strip().lower().replace("_", "-")
    if not cleaned or cleaned in ("unknown", "auto", "und"):
        return "unknown"
    if cleaned in _LANGUAGE_REGISTRY:
        return cleaned
    if cleaned in _LANGUAGE_ALIASES:
        return _LANGUAGE_ALIASES[cleaned]
    primary = cleaned.split("-", 1)[0]
    if primary in _LANGUAGE_REGISTRY:
        return primary
    if primary in _LANGUAGE_ALIASES:
        return _LANGUAGE_ALIASES[primary]
    for alias, code in _LANGUAGE_ALIASES.items():
        if len(alias) >= 4 and alias in cleaned:
            return code
    return primary if len(primary) == 2 and primary.isalpha() else "unknown"


def get_language_info(lang: str | None) -> LanguageInfo:
    """Retourne les métadonnées (code, libellé français, drapeau) d'une langue."""
    code = normalize_lang_code(lang)
    if code in _LANGUAGE_REGISTRY:
        return _LANGUAGE_REGISTRY[code]
    if code != "unknown":
        return LanguageInfo(code, code.upper(), "🌐")
    return _UNKNOWN_LANG


def _translate_via_google(text: str, source_lang: str, timeout: int) -> tuple[str, str] | None:
    sl = source_lang if source_lang and source_lang != "unknown" else "auto"
    resp = requests.get(
        GOOGLE_TRANSLATE_URL,
        params={
            "client": "gtx",
            "sl": sl,
            "tl": "fr",
            "dt": "t",
            "q": text,
        },
        headers={"User-Agent": USER_AGENT},
        timeout=timeout,
    )
    resp.raise_for_status()
    payload = resp.json()
    if not isinstance(payload, list) or not payload or not isinstance(payload[0], list):
        return None
    segments = [seg[0] for seg in payload[0] if isinstance(seg, list) and seg and seg[0]]
    translated = " ".join("".join(segments).split())
    if not translated:
        return None
    detected_raw = payload[2] if len(payload) > 2 and isinstance(payload[2], str) else source_lang
    detected = normalize_lang_code(detected_raw)
    if detected == "unknown":
        detected = normalize_lang_code(source_lang)
    return translated, detected


def _translate_via_mymemory(text: str, source_lang: str, timeout: int) -> tuple[str, str] | None:
    src = normalize_lang_code(source_lang)
    if src == "unknown":
        src = "en"
    if src == "fr":
        return text, "fr"
    resp = requests.get(
        MYMEMORY_TRANSLATE_URL,
        params={"q": text, "langpair": f"{src}|fr"},
        headers={"User-Agent": USER_AGENT},
        timeout=timeout,
    )
    resp.raise_for_status()
    payload = resp.json()
    if not isinstance(payload, dict):
        return None
    translated = " ".join(((payload.get("responseData") or {}).get("translatedText") or "").split())
    if not translated or "MYMEMORY WARNING" in translated.upper():
        return None
    return translated, src


def translate_to_french(
    text: str,
    source_lang: str = "auto",
    timeout: int = 8,
) -> tuple[str, str]:
    """Traduit un texte en français et retourne `(texte_fr, code_langue_origine)`.

    Retourne `("", lang)` si la traduction a échoué (pour ne pas mettre en cache un échec).
    """
    cleaned = " ".join((text or "").split())
    norm_lang = normalize_lang_code(source_lang)
    if not cleaned:
        return "", norm_lang
    if norm_lang == "fr":
        return cleaned, "fr"

    try:
        res = _translate_via_google(cleaned, norm_lang, timeout=timeout)
        if res is not None:
            return res
    except Exception as exc:
        logger.debug("Échec Google Translate (%s): %s", norm_lang, exc)

    try:
        res = _translate_via_mymemory(cleaned, norm_lang, timeout=timeout)
        if res is not None:
            return res
    except Exception as exc:
        logger.debug("Échec MyMemory Translate (%s): %s", norm_lang, exc)

    logger.warning("Impossible de traduire un résumé (%s), conservation de l'original.", norm_lang)
    return "", norm_lang


def translate_articles_summaries(
    articles: list[Article],
    *,
    enabled: bool = True,
    timeout: int = 8,
    max_workers: int = 6,
    translator_fn: TranslatorFn | None = None,
    include_summary: bool = True,
) -> dict[str, tuple[str, str, str]]:
    """Traduit en français les titres (et optionnellement résumés) des articles non francophones.

    Met à jour `art.title_fr`, `art.summary_fr` (et `art.lang` si inconnu) en place et
    retourne `{article_id: (title_fr, summary_fr, lang)}` pour les articles mis à jour.
    """
    if not articles:
        return {}

    updated: dict[str, tuple[str, str, str]] = {}
    unique_by_id: dict[str, Article] = {}
    for art in articles:
        if art.id not in unique_by_id:
            unique_by_id[art.id] = art

    # Liste des champs (article, champ_cible, texte_source) à traduire
    jobs: dict[tuple[str, str], list[tuple[Article, str]]] = {}
    for art in unique_by_id.values():
        art.lang = normalize_lang_code(art.lang)
        if art.lang == "fr":
            changed = False
            if art.title and not art.title_fr:
                art.title_fr = art.title
                changed = True
            if include_summary and art.summary and not art.summary_fr:
                art.summary_fr = art.summary
                changed = True
            if changed:
                updated[art.id] = (art.title_fr, art.summary_fr, art.lang)
            continue

        if not enabled:
            continue

        if art.title and not art.title_fr:
            jobs.setdefault((art.title, art.lang), []).append((art, "title_fr"))
        if include_summary and art.summary and not art.summary_fr:
            jobs.setdefault((art.summary, art.lang), []).append((art, "summary_fr"))

    if not jobs:
        return updated

    fn: TranslatorFn = translator_fn or (
        lambda text, lang: translate_to_french(text, source_lang=lang, timeout=timeout)
    )

    def _run_one(key: tuple[str, str]) -> tuple[tuple[str, str], str, str]:
        text, lang = key
        try:
            translated, detected = fn(text, lang)
            return key, " ".join((translated or "").split()), normalize_lang_code(detected or lang)
        except Exception as exc:
            logger.warning("Erreur de traduction (%s): %s", lang, exc)
            return key, "", lang

    workers = max(1, min(max_workers, len(jobs)))
    if workers == 1:
        results = [_run_one(k) for k in jobs]
    else:
        results = []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(_run_one, k) for k in jobs]
            for fut in as_completed(futures):
                results.append(fut.result())

    for key, translated, detected in results:
        for art, field_name in jobs[key]:
            if art.lang == "unknown" and detected != "unknown":
                art.lang = detected
            if translated:
                setattr(art, field_name, translated)
                updated[art.id] = (art.title_fr, art.summary_fr, art.lang)

    return updated


def translate_articles_titles(
    articles: list[Article],
    storage: Storage | None = None,
    *,
    enabled: bool = True,
    timeout: int = 8,
    max_workers: int = 6,
    translator_fn: TranslatorFn | None = None,
) -> int:
    """Traduit en français les titres des articles avant clustering multilingue et les met en cache."""
    updated = translate_articles_summaries(
        articles,
        enabled=enabled,
        timeout=timeout,
        max_workers=max_workers,
        translator_fn=translator_fn,
        include_summary=False,
    )
    if storage is not None and updated:
        storage.update_translations(updated)
    return len(updated)


def translate_report_summaries(
    report: DigestReport,
    storage: Storage | None = None,
    *,
    enabled: bool = True,
    timeout: int = 8,
    max_workers: int = 6,
    translator_fn: TranslatorFn | None = None,
) -> int:
    """Garantit que les titres et résumés des cartes d'un DigestReport sont traduits en français."""
    leads: list[Article] = []
    seen_ids: set[str] = set()

    for cluster in report.all_clusters:
        lead = cluster.lead_article
        if lead.id not in seen_ids:
            seen_ids.add(lead.id)
            leads.append(lead)

    for cluster in report.top_stories:
        lead = cluster.lead_article
        if lead.id not in seen_ids:
            seen_ids.add(lead.id)
            leads.append(lead)

    for clusters in report.by_region.values():
        for cluster in clusters:
            lead = cluster.lead_article
            if lead.id not in seen_ids:
                seen_ids.add(lead.id)
                leads.append(lead)

    updated = translate_articles_summaries(
        leads,
        enabled=enabled,
        timeout=timeout,
        max_workers=max_workers,
        translator_fn=translator_fn,
    )
    if storage is not None and updated:
        storage.update_translations(updated)
    return len(updated)
