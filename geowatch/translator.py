"""Traduction automatique des titres et résumés en français et métadonnées de langue/drapeau."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
import html as html_lib
import logging
import random
import re
import threading
import time
from typing import TYPE_CHECKING, Callable
import unicodedata

import requests

from .http_utils import create_http_session

if TYPE_CHECKING:
    from .models import Article, DigestReport
    from .storage import Storage

logger = logging.getLogger(__name__)

GOOGLE_TRANSLATE_URL = "https://translate.googleapis.com/translate_a/single"
GOOGLE_CLIENTS5_URL = "https://clients5.google.com/translate_a/t"
GOOGLE_MOBILE_URL = "https://translate.google.com/m"
MYMEMORY_TRANSLATE_URL = "https://api.mymemory.translated.net/get"

# User-Agent navigateur standard pour éviter le throttling agressif (HTTP 429)
# appliqué aux User-Agents contenant "Bot" par les services de traduction.
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
_MAX_TRANSLATE_WORKERS = 4
_BATCH_MAX_ITEMS = 12
_BATCH_MAX_CHARS = 2800
_MYMEMORY_MAX_BYTES = 450

_MYMEMORY_ERROR_MARKERS = (
    "MYMEMORY WARNING",
    "QUERY LENGTH LIMIT EXCEEDED",
    "PLEASE SELECT TWO DISTINCT LANGUAGES",
    "INVALID LANGUAGE PAIR",
    "NO QUERY SPECIFIED",
    "TOO MANY REQUESTS",
    "YOU USED ALL AVAILABLE FREE TRANSLATIONS",
)

_GOOGLE_MOBILE_RESULT_RE = re.compile(
    r'<div[^>]*class="result-container"[^>]*>(.*?)</div>',
    re.DOTALL | re.IGNORECASE,
)
_WORD_RE = re.compile(r"[a-zàâäéèêëïîôöùûüçìò']+", re.IGNORECASE)
_ALNUM_RE = re.compile(r"[a-z0-9]+")

# Marqueurs lexicaux discriminants pour détecter les échos non traduits
# et les articles mal étiquetés (ex: texte EN/IT reçu avec lang='fr').
_EN_MARKERS = frozenset(
    {
        "the",
        "and",
        "with",
        "that",
        "from",
        "have",
        "has",
        "had",
        "will",
        "would",
        "could",
        "should",
        "their",
        "they",
        "them",
        "this",
        "these",
        "those",
        "after",
        "amid",
        "says",
        "said",
        "about",
        "which",
        "been",
        "were",
        "was",
        "into",
        "over",
        "between",
        "under",
        "against",
        "during",
        "through",
        "before",
        "while",
        "where",
        "when",
        "what",
        "who",
        "how",
        "than",
        "also",
        "its",
        "his",
        "her",
        "our",
        "your",
        "out",
        "now",
        "being",
        "might",
        "must",
        "cannot",
        "does",
        "did",
        "only",
        "both",
        "each",
        "other",
        "such",
        "some",
        "any",
        "most",
        "very",
        "just",
        "still",
        "even",
        "because",
        "since",
        "until",
        "without",
        "across",
        "around",
        "behind",
        "beyond",
        "toward",
        "towards",
        "within",
        "ahead",
        "warns",
        "urges",
        "vows",
        "kills",
        "seeks",
        "threatens",
        "denies",
    }
)

_IT_MARKERS = frozenset(
    {
        "della",
        "dello",
        "degli",
        "delle",
        "nella",
        "nello",
        "negli",
        "nelle",
        "sulla",
        "sullo",
        "sugli",
        "sulle",
        "dalla",
        "dallo",
        "dagli",
        "dalle",
        "alla",
        "allo",
        "agli",
        "alle",
        "nel",
        "nei",
        "sul",
        "sui",
        "dal",
        "dai",
        "del",
        "dei",
        "gli",
        "che",
        "per",
        "tra",
        "fra",
        "sono",
        "stato",
        "stata",
        "stati",
        "state",
        "hanno",
        "essere",
        "anche",
        "dopo",
        "contro",
        "come",
        "questo",
        "questa",
        "questi",
        "queste",
        "quello",
        "quella",
        "perché",
        "perche",
        "più",
        "piu",
        "ancora",
        "verso",
        "senza",
        "mentre",
        "dove",
        "quando",
        "prima",
        "sempre",
        "tutto",
        "tutti",
        "tutte",
        "nuovo",
        "nuova",
        "nuovi",
        "nuove",
        "guerra",
        "governo",
        "paese",
        "paesi",
        "accordo",
        "attacco",
        "sanzioni",
        "elezioni",
        "ucraina",
        "mondo",
        "oggi",
        "ieri",
        "domani",
        "secondo",
        "ucciso",
        "morti",
        "feriti",
        "colpito",
        "arrestato",
        "condannato",
    }
)

_FR_MARKERS = frozenset(
    {
        "les",
        "des",
        "aux",
        "dans",
        "pour",
        "avec",
        "sur",
        "sous",
        "entre",
        "chez",
        "depuis",
        "avant",
        "après",
        "apres",
        "contre",
        "selon",
        "mais",
        "donc",
        "ainsi",
        "alors",
        "aussi",
        "très",
        "tres",
        "plus",
        "moins",
        "tout",
        "tous",
        "toute",
        "toutes",
        "cette",
        "cet",
        "ces",
        "son",
        "ses",
        "leur",
        "leurs",
        "notre",
        "votre",
        "nous",
        "vous",
        "ils",
        "elles",
        "qui",
        "que",
        "quoi",
        "dont",
        "où",
        "quand",
        "comment",
        "pourquoi",
        "sont",
        "était",
        "etait",
        "étaient",
        "etaient",
        "sera",
        "seront",
        "ont",
        "avait",
        "aura",
        "être",
        "etre",
        "avoir",
        "fait",
        "faire",
        "peut",
        "veut",
        "doit",
        "dit",
        "déclare",
        "declare",
        "annonce",
        "appelle",
        "dénonce",
        "denonce",
        "frappe",
        "frappes",
        "guerre",
        "états",
        "etats",
        "france",
        "français",
        "francais",
        "française",
        "francaise",
        "européen",
        "europeen",
        "européenne",
        "europeenne",
        "ministre",
        "président",
        "gouvernement",
        "pays",
        "monde",
        "encore",
        "déjà",
        "deja",
        "toujours",
        "jamais",
        "rien",
        "comme",
        "même",
        "meme",
        "autre",
        "autres",
        "nouveau",
        "nouvelle",
        "nouveaux",
        "nouvelles",
        "premier",
        "première",
        "premiere",
        "dernier",
        "dernière",
        "derniere",
    }
)

_IT_ELISION_RE = re.compile(r"\b(?:dell|nell|sull|all|dall|un)[’']", re.IGNORECASE)
_FR_ELISION_RE = re.compile(r"\b(?:qu|jusqu|c|n|s)[’'](?:est|un|une|il|elle|on|en|y|a)\b|\b(?:qu|jusqu)[’']", re.IGNORECASE)
_EN_CONTRACT_RE = re.compile(r"\b[a-z]+(?:n[’']t|[’']s|[’']re|[’']ve|[’']ll)\b", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class LanguageInfo:
    """Métadonnées d'affichage d'une langue d'origine."""

    code: str
    label: str
    flag: str


# Source de vérité unique : (code ISO-639-1, libellé FR, drapeau, alias reconnus)
_LANGUAGE_SPECS: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    ("fr", "Français", "🇫🇷", ("french", "fra", "fre")),
    ("en", "Anglais", "🇬🇧", ("english", "eng")),
    ("es", "Espagnol", "🇪🇸", ("spanish", "spa")),
    ("de", "Allemand", "🇩🇪", ("german", "deu", "ger")),
    ("it", "Italien", "🇮🇹", ("italian", "ita")),
    ("pt", "Portugais", "🇵🇹", ("portuguese", "por")),
    ("ru", "Russe", "🇷🇺", ("russian", "rus")),
    ("ar", "Arabe", "🇸🇦", ("arabic", "ara")),
    ("zh", "Chinois", "🇨🇳", ("chinese", "zho", "chi", "mandarin")),
    ("ja", "Japonais", "🇯🇵", ("japanese", "jpn")),
    ("ko", "Coréen", "🇰🇷", ("korean", "kor")),
    ("nl", "Néerlandais", "🇳🇱", ("dutch", "nld", "dut")),
    ("pl", "Polonais", "🇵🇱", ("polish", "pol")),
    ("tr", "Turc", "🇹🇷", ("turkish", "tur")),
    ("uk", "Ukrainien", "🇺🇦", ("ukrainian", "ukr")),
    ("he", "Hébreu", "🇮🇱", ("hebrew", "heb", "iw")),
    ("hi", "Hindi", "🇮🇳", ("hindi", "hin")),
    ("fa", "Persan", "🇮🇷", ("persian", "farsi", "fas")),
    ("sv", "Suédois", "🇸🇪", ("swedish", "swe")),
    ("no", "Norvégien", "🇳🇴", ("norwegian", "nor", "nb", "nn")),
    ("da", "Danois", "🇩🇰", ("danish", "dan")),
    ("fi", "Finnois", "🇫🇮", ("finnish", "fin")),
    ("el", "Grec", "🇬🇷", ("greek", "ell", "gre")),
    ("ro", "Roumain", "🇷🇴", ("romanian", "ron", "rum")),
    ("cs", "Tchèque", "🇨🇿", ("czech", "ces", "cze")),
    ("hu", "Hongrois", "🇭🇺", ("hungarian", "hun")),
    ("id", "Indonésien", "🇮🇩", ("indonesian", "ind")),
    ("vi", "Vietnamien", "🇻🇳", ("vietnamese", "vie")),
    ("th", "Thaï", "🇹🇭", ("thai", "tha")),
)

_LANGUAGE_REGISTRY: dict[str, LanguageInfo] = {
    code: LanguageInfo(code, label, flag) for code, label, flag, _ in _LANGUAGE_SPECS
}
_LANGUAGE_ALIASES: dict[str, str] = {
    alias: code for code, _, _, aliases in _LANGUAGE_SPECS for alias in aliases
}
_UNKNOWN_LANG = LanguageInfo("unknown", "Langue d'origine inconnue", "🌐")

TranslatorFn = Callable[[str, str], tuple[str, str]]
_TranslationJobKey = tuple[str, str]
_TranslationJobs = dict[_TranslationJobKey, list[tuple["Article", str]]]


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


def _is_error_text(text: str) -> bool:
    """Détecte les messages d'erreur renvoyés dans le corps d'une réponse de traduction."""
    if not text:
        return True
    upper = text.upper()
    return any(marker in upper for marker in _MYMEMORY_ERROR_MARKERS)


def _normalize_for_comparison(text: str) -> str:
    """Normalise un texte (ASCII minuscule alphanumérique) pour comparer original vs traduction."""
    nfkd = unicodedata.normalize("NFKD", (text or "").lower())
    ascii_str = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return " ".join(_ALNUM_RE.findall(ascii_str))


def detect_likely_language(text: str) -> str:
    """Heuristique légère (sans dépendance) distinguant clairement FR, EN et IT.

    Retourne `'en'`, `'it'`, `'fr'` uniquement lorsqu'un signal net est présent,
    sinon `'unknown'`.
    """
    if not text:
        return "unknown"
    normalized = text.replace("’", "'").replace("‘", "'")
    tokens = [w.strip("'") for w in _WORD_RE.findall(normalized.lower())]
    if not tokens:
        return "unknown"

    en_score = sum(1 for tok in tokens if tok in _EN_MARKERS)
    it_score = sum(1 for tok in tokens if tok in _IT_MARKERS)
    fr_score = sum(1 for tok in tokens if tok in _FR_MARKERS)

    if _EN_CONTRACT_RE.search(normalized):
        en_score += 1
    if _IT_ELISION_RE.search(normalized):
        it_score += 2
    if _FR_ELISION_RE.search(normalized):
        fr_score += 2

    if en_score >= 2 and en_score >= fr_score + 2 and en_score > it_score:
        return "en"
    if it_score >= 2 and it_score >= fr_score + 2 and it_score > en_score:
        return "it"
    if fr_score >= 2 and fr_score > en_score and fr_score > it_score:
        return "fr"
    return "unknown"


def _is_valid_translation(source_text: str, translated_text: str, source_lang: str) -> bool:
    """Vérifie qu'une traduction n'est ni un message d'erreur ni un écho non traduit."""
    if _is_error_text(translated_text):
        return False

    norm_lang = normalize_lang_code(source_lang)
    if norm_lang == "fr":
        return True

    norm_src = _normalize_for_comparison(source_text)
    norm_tr = _normalize_for_comparison(translated_text)
    if not norm_tr:
        return False

    if norm_src == norm_tr:
        detected = detect_likely_language(source_text)
        if detected in ("en", "it"):
            return False
        # Une phrase complète non francophone renvoyée à l'identique est un échec de traduction,
        # alors qu'un nom propre ou domaine court ("Source: gbc.gi (Gibraltar)") peut être identique.
        alpha_words = [w for w in norm_src.split() if len(w) >= 2 and w.isalpha()]
        if len(alpha_words) >= 5 and detected != "fr" and not source_text.startswith("Source:"):
            return False

    return True


def _needs_translation(original: str, cached_fr: str, lang: str) -> bool:
    """Indique si un champ d'article doit être (re)traduit en français."""
    if not original:
        return False
    if not cached_fr:
        return True
    if _is_error_text(cached_fr):
        return True
    norm_lang = normalize_lang_code(lang)
    if norm_lang != "fr":
        if not _is_valid_translation(original, cached_fr, norm_lang):
            return True
        if len(cached_fr.split()) >= 5 and detect_likely_language(cached_fr) in ("en", "it"):
            return True
    return False


def _request_with_retry(
    session: requests.Session,
    method: str,
    url: str,
    *,
    params: dict[str, str] | list[tuple[str, str]] | None = None,
    data: dict[str, str] | list[tuple[str, str]] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 8,
    retries: int = 2,
) -> requests.Response:
    """Exécute une requête HTTP avec backoff exponentiel sur 429/5xx/timeouts."""
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            resp = session.request(
                method,
                url,
                params=params,
                data=data,
                headers=headers,
                timeout=timeout,
            )
            if resp.status_code in _RETRYABLE_STATUS_CODES and attempt < retries:
                retry_after_raw = resp.headers.get("Retry-After", "")
                try:
                    delay = min(3.0, max(0.3, float(retry_after_raw)))
                except (TypeError, ValueError):
                    delay = 0.4 * (2**attempt) + random.uniform(0.05, 0.25)
                logger.debug(
                    "HTTP %d sur %s (tentative %d/%d), nouvelle tentative dans %.2fs",
                    resp.status_code,
                    url,
                    attempt + 1,
                    retries + 1,
                    delay,
                )
                time.sleep(delay)
                continue
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < retries:
                delay = 0.35 * (2**attempt) + random.uniform(0.05, 0.2)
                time.sleep(delay)
                continue
            raise
    if last_exc is not None:  # pragma: no cover - défensif
        raise last_exc
    raise requests.RequestException(f"Échec de requête vers {url}")  # pragma: no cover


def _translate_via_google(
    text: str,
    source_lang: str,
    timeout: int,
    session: requests.Session | None = None,
    retries: int = 2,
) -> tuple[str, str] | None:
    sl = source_lang if source_lang and source_lang != "unknown" else "auto"
    own_session = session is None
    client = session or create_http_session(user_agent=USER_AGENT)
    try:
        resp = _request_with_retry(
            client,
            "POST",
            GOOGLE_TRANSLATE_URL,
            params={
                "client": "gtx",
                "sl": sl,
                "tl": "fr",
                "dt": "t",
            },
            data={"q": text},
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            retries=retries,
        )
        payload = resp.json()
    finally:
        if own_session:
            client.close()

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


def _parse_clients5_item(item: object, fallback_lang: str) -> tuple[str, str] | None:
    """Parse une entrée retournée par `clients5.google.com/translate_a/t`."""
    if isinstance(item, str):
        cleaned = " ".join(item.split())
        return (cleaned, normalize_lang_code(fallback_lang)) if cleaned else None
    if isinstance(item, list) and item and isinstance(item[0], str):
        cleaned = " ".join(item[0].split())
        if not cleaned:
            return None
        detected_raw = item[1] if len(item) > 1 and isinstance(item[1], str) else fallback_lang
        detected = normalize_lang_code(detected_raw)
        if detected == "unknown":
            detected = normalize_lang_code(fallback_lang)
        return cleaned, detected
    if isinstance(item, dict):
        sentences = item.get("sentences")
        if isinstance(sentences, list):
            parts = [
                s.get("trans", "")
                for s in sentences
                if isinstance(s, dict) and isinstance(s.get("trans"), str)
            ]
            cleaned = " ".join("".join(parts).split())
            if cleaned:
                detected = normalize_lang_code(
                    item.get("src") if isinstance(item.get("src"), str) else fallback_lang
                )
                if detected == "unknown":
                    detected = normalize_lang_code(fallback_lang)
                return cleaned, detected
    return None


def _translate_via_google_clients5(
    text: str,
    source_lang: str,
    timeout: int,
    session: requests.Session | None = None,
    retries: int = 1,
) -> tuple[str, str] | None:
    sl = source_lang if source_lang and source_lang != "unknown" else "auto"
    own_session = session is None
    client = session or create_http_session(user_agent=USER_AGENT)
    try:
        resp = _request_with_retry(
            client,
            "POST",
            GOOGLE_CLIENTS5_URL,
            params={
                "client": "dict-chrome-ex",
                "sl": sl,
                "tl": "fr",
            },
            data={"q": text},
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            retries=retries,
        )
        payload = resp.json()
    finally:
        if own_session:
            client.close()

    if isinstance(payload, dict):
        return _parse_clients5_item(payload, source_lang)
    if isinstance(payload, list) and payload:
        return _parse_clients5_item(payload[0], source_lang)
    return None


def _translate_batch_via_google_clients5(
    texts: list[str],
    source_lang: str,
    timeout: int,
    session: requests.Session,
) -> list[tuple[str, str] | None] | None:
    """Traduit un lot de textes en une seule requête POST via `clients5.google.com/translate_a/t`."""
    if not texts:
        return []
    sl = source_lang if source_lang and source_lang != "unknown" else "auto"
    resp = _request_with_retry(
        session,
        "POST",
        GOOGLE_CLIENTS5_URL,
        params={
            "client": "dict-chrome-ex",
            "sl": sl,
            "tl": "fr",
        },
        data=[("q", t) for t in texts],
        headers={"User-Agent": USER_AGENT},
        timeout=max(timeout, 12),
        retries=1,
    )
    payload = resp.json()
    if not isinstance(payload, list) or len(payload) != len(texts):
        return None
    return [_parse_clients5_item(item, source_lang) for item in payload]


def _translate_batch_via_google_gtx(
    texts: list[str],
    source_lang: str,
    timeout: int,
    session: requests.Session,
) -> list[tuple[str, str] | None] | None:
    """Traduit un lot de textes via `translate.googleapis.com/translate_a/single` avec marqueurs stricts."""
    if not texts:
        return []
    if len(texts) == 1:
        res = _translate_via_google(texts[0], source_lang, timeout=timeout, session=session)
        return [res]

    # Délimiteurs purement numériques et symétriques, validés strictement au retour.
    marker_fmt = "[[[900{idx:03d}]]]"
    joined_parts: list[str] = []
    for idx, txt in enumerate(texts):
        joined_parts.append(f"{marker_fmt.format(idx=idx)}\n{txt}")
    joined_parts.append(marker_fmt.format(idx=len(texts)))
    joined = "\n".join(joined_parts)

    res = _translate_via_google(
        joined,
        source_lang,
        timeout=max(timeout, 12),
        session=session,
        retries=1,
    )
    if res is None:
        return None
    translated_blob, detected = res

    # Reconstruit chaque segment entre marqueurs consécutifs (tolère les espaces ajoutés autour des crochets).
    extracted: list[tuple[str, str] | None] = []
    cursor = 0
    for idx in range(len(texts)):
        start_pat = re.compile(rf"\[\s*\[\s*\[\s*900{idx:03d}\s*\]\s*\]\s*\]")
        end_pat = re.compile(rf"\[\s*\[\s*\[\s*900{idx + 1:03d}\s*\]\s*\]\s*\]")
        m_start = start_pat.search(translated_blob, cursor)
        if m_start is None:
            return None
        m_end = end_pat.search(translated_blob, m_start.end())
        if m_end is None:
            return None
        seg = " ".join(translated_blob[m_start.end() : m_end.start()].split())
        extracted.append((seg, detected) if seg else None)
        cursor = m_end.start()
    return extracted


def _translate_via_google_mobile(
    text: str,
    source_lang: str,
    timeout: int,
    session: requests.Session | None = None,
    retries: int = 1,
) -> tuple[str, str] | None:
    """Fallback léger via l'endpoint mobile HTML `translate.google.com/m`."""
    sl = source_lang if source_lang and source_lang != "unknown" else "auto"
    own_session = session is None
    client = session or create_http_session(user_agent=USER_AGENT)
    try:
        resp = _request_with_retry(
            client,
            "GET",
            GOOGLE_MOBILE_URL,
            params={"sl": sl, "tl": "fr", "hl": "fr", "q": text},
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            retries=retries,
        )
        body = resp.text
    finally:
        if own_session:
            client.close()

    match = _GOOGLE_MOBILE_RESULT_RE.search(body)
    if not match:
        return None
    translated = " ".join(html_lib.unescape(match.group(1)).split())
    if not translated:
        return None
    return translated, normalize_lang_code(source_lang)


def _split_text_for_mymemory(text: str, max_bytes: int = _MYMEMORY_MAX_BYTES) -> list[str]:
    """Découpe un texte en segments <= `max_bytes` UTF-8 pour respecter la limite MyMemory (500 o)."""
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return []
    if len(cleaned.encode("utf-8")) <= max_bytes:
        return [cleaned]

    sentences = re.split(r"(?<=[.!?;:])\s+", cleaned)
    chunks: list[str] = []
    current = ""

    def _flush() -> None:
        nonlocal current
        if current:
            chunks.append(current)
            current = ""

    for sentence in sentences:
        if len(sentence.encode("utf-8")) <= max_bytes:
            candidate = f"{current} {sentence}".strip() if current else sentence
            if len(candidate.encode("utf-8")) <= max_bytes:
                current = candidate
            else:
                _flush()
                current = sentence
            continue

        # Phrase trop longue : découpage par mots
        _flush()
        for word in sentence.split():
            candidate = f"{current} {word}".strip() if current else word
            if len(candidate.encode("utf-8")) <= max_bytes:
                current = candidate
            else:
                _flush()
                if len(word.encode("utf-8")) <= max_bytes:
                    current = word
                else:
                    # Mot extrême (ex: URL très longue) : découpage UTF-8 sûr
                    current = word.encode("utf-8")[:max_bytes].decode("utf-8", errors="ignore")
                    _flush()
    _flush()
    return chunks


def _translate_chunk_via_mymemory(
    chunk: str,
    src: str,
    timeout: int,
    client: requests.Session,
) -> str | None:
    resp = _request_with_retry(
        client,
        "GET",
        MYMEMORY_TRANSLATE_URL,
        params={"q": chunk, "langpair": f"{src}|fr"},
        headers={"User-Agent": USER_AGENT},
        timeout=timeout,
        retries=1,
    )
    payload = resp.json()
    if not isinstance(payload, dict):
        return None
    raw_status = payload.get("responseStatus", 200)
    try:
        status_code = int(raw_status)
    except (TypeError, ValueError):
        status_code = 0
    if status_code != 200:
        return None
    translated = " ".join(((payload.get("responseData") or {}).get("translatedText") or "").split())
    if not translated or _is_error_text(translated):
        return None
    return html_lib.unescape(translated)


def _translate_via_mymemory(
    text: str,
    source_lang: str,
    timeout: int,
    session: requests.Session | None = None,
) -> tuple[str, str] | None:
    src = normalize_lang_code(source_lang)
    if src == "unknown":
        detected = detect_likely_language(text)
        src = detected if detected in ("en", "it") else "en"
    if src == "fr":
        return text, "fr"

    chunks = _split_text_for_mymemory(text)
    if not chunks:
        return None

    own_session = session is None
    client = session or create_http_session(user_agent=USER_AGENT)
    try:
        translated_parts: list[str] = []
        for chunk in chunks:
            part = _translate_chunk_via_mymemory(chunk, src, timeout=timeout, client=client)
            if part is None:
                return None
            translated_parts.append(part)
        translated = " ".join(" ".join(translated_parts).split())
        if not translated or _is_error_text(translated):
            return None
        return translated, src
    finally:
        if own_session:
            client.close()


def _try_provider_cascade(
    cleaned: str,
    source_lang: str,
    *,
    timeout: int,
    client: requests.Session,
) -> tuple[str, str] | None:
    """Tente successivement plusieurs fournisseurs de traduction gratuits."""
    providers: tuple[
        tuple[str, Callable[[str, str, int, requests.Session], tuple[str, str] | None]],
        ...,
    ] = (
        ("Google Translate (gtx)", _translate_via_google),
        ("Google Translate (clients5)", _translate_via_google_clients5),
        ("Google Translate (mobile)", _translate_via_google_mobile),
        ("MyMemory", _translate_via_mymemory),
    )

    for provider_name, provider_fn in providers:
        try:
            res = provider_fn(cleaned, source_lang, timeout, client)
            if res is None:
                continue
            translated, detected = res
            if _is_valid_translation(cleaned, translated, source_lang):
                return translated, detected
            logger.debug(
                "Traduction invalide ou identique à l'original via %s (%s)",
                provider_name,
                source_lang,
            )
        except (requests.RequestException, ValueError) as exc:
            logger.debug("Échec %s (%s): %s", provider_name, source_lang, exc)
    return None


def translate_to_french(
    text: str,
    source_lang: str = "auto",
    timeout: int = 8,
    session: requests.Session | None = None,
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

    own_session = session is None
    client = session or create_http_session(user_agent=USER_AGENT)
    try:
        res = _try_provider_cascade(cleaned, norm_lang, timeout=timeout, client=client)
        if res is not None:
            return res

        # Si la langue déclarée ne correspond pas au texte réel (ex: titre anglais
        # dans un flux italien), retente en détection automatique.
        if norm_lang != "unknown":
            res_auto = _try_provider_cascade(cleaned, "unknown", timeout=timeout, client=client)
            if res_auto is not None:
                translated, detected = res_auto
                return translated, detected if detected != "unknown" else norm_lang
    finally:
        if own_session:
            client.close()

    logger.warning("Impossible de traduire un texte (%s), conservation de l'original.", norm_lang)
    return "", norm_lang


def _collect_translation_jobs(
    articles: list[Article],
    *,
    enabled: bool,
    include_summary: bool,
) -> tuple[_TranslationJobs, dict[str, tuple[str, str, str]]]:
    updated: dict[str, tuple[str, str, str]] = {}
    unique_by_id: dict[str, Article] = {}
    for art in articles:
        unique_by_id.setdefault(art.id, art)

    jobs: _TranslationJobs = {}
    for art in unique_by_id.values():
        art.lang = normalize_lang_code(art.lang)

        # Garde-fou : si un flux marqué 'fr' (ex: GDELT) contient un texte clairement EN ou IT,
        # corrige sa langue d'origine afin qu'il soit traduit et affiche le bon drapeau.
        if art.lang == "fr":
            sample = f"{art.title} {art.summary}".strip()
            inferred = detect_likely_language(sample)
            if inferred in ("en", "it"):
                art.lang = inferred
                if _normalize_for_comparison(art.title_fr) == _normalize_for_comparison(art.title):
                    art.title_fr = ""
                if _normalize_for_comparison(art.summary_fr) == _normalize_for_comparison(art.summary):
                    art.summary_fr = ""
            else:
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

        if art.title and _needs_translation(art.title, art.title_fr, art.lang):
            jobs.setdefault((art.title, art.lang), []).append((art, "title_fr"))
        if include_summary and art.summary and _needs_translation(art.summary, art.summary_fr, art.lang):
            jobs.setdefault((art.summary, art.lang), []).append((art, "summary_fr"))

    return jobs, updated


def _partition_batches(
    keys: list[_TranslationJobKey],
    *,
    max_items: int = _BATCH_MAX_ITEMS,
    max_chars: int = _BATCH_MAX_CHARS,
) -> list[tuple[str, list[_TranslationJobKey]]]:
    """Regroupe les clés de traduction par langue en lots de taille bornée."""
    by_lang: dict[str, list[_TranslationJobKey]] = {}
    for key in keys:
        by_lang.setdefault(key[1], []).append(key)

    batches: list[tuple[str, list[_TranslationJobKey]]] = []
    for lang, lang_keys in by_lang.items():
        current: list[_TranslationJobKey] = []
        current_chars = 0
        for key in lang_keys:
            text_len = len(key[0])
            if current and (len(current) >= max_items or current_chars + text_len > max_chars):
                batches.append((lang, current))
                current = []
                current_chars = 0
            current.append(key)
            current_chars += text_len
        if current:
            batches.append((lang, current))
    return batches


def _execute_batched_default_jobs(
    keys: list[_TranslationJobKey],
    *,
    timeout: int,
    max_workers: int,
) -> list[tuple[_TranslationJobKey, str, str]]:
    """Traduit les clés par lots avec sessions HTTP réutilisées et fallback individuel."""
    batches = _partition_batches(keys)
    thread_local = threading.local()
    sessions: list[requests.Session] = []
    sessions_lock = threading.Lock()

    def _get_session() -> requests.Session:
        sess = getattr(thread_local, "session", None)
        if sess is None:
            sess = create_http_session(user_agent=USER_AGENT)
            thread_local.session = sess
            with sessions_lock:
                sessions.append(sess)
        return sess

    def _run_batch(lang: str, batch_keys: list[_TranslationJobKey]) -> list[tuple[_TranslationJobKey, str, str]]:
        session = _get_session()
        texts = [k[0] for k in batch_keys]
        batch_results: list[tuple[str, str] | None] | None = None

        if len(batch_keys) > 1:
            for batch_fn in (
                _translate_batch_via_google_clients5,
                _translate_batch_via_google_gtx,
            ):
                try:
                    candidate = batch_fn(texts, lang, timeout, session)
                    if candidate is not None and len(candidate) == len(batch_keys):
                        batch_results = candidate
                        break
                except (requests.RequestException, ValueError) as exc:
                    logger.debug("Échec traduction par lot (%s): %s", lang, exc)

        resolved: list[tuple[_TranslationJobKey, str, str]] = []
        for idx, key in enumerate(batch_keys):
            text, key_lang = key
            item_res = batch_results[idx] if batch_results is not None else None
            if item_res is not None:
                translated, detected = item_res
                cleaned_tr = " ".join((translated or "").split())
                if _is_valid_translation(text, cleaned_tr, key_lang):
                    resolved.append((key, cleaned_tr, normalize_lang_code(detected or key_lang)))
                    continue

            # Fallback individuel (cascade multi-fournisseurs + auto-detect)
            translated, detected = translate_to_french(
                text,
                source_lang=key_lang,
                timeout=timeout,
                session=session,
            )
            resolved.append(
                (key, " ".join((translated or "").split()), normalize_lang_code(detected or key_lang))
            )
        return resolved

    workers = max(1, min(max_workers, _MAX_TRANSLATE_WORKERS, len(batches)))
    try:
        if workers == 1:
            out: list[tuple[_TranslationJobKey, str, str]] = []
            for lang, batch_keys in batches:
                out.extend(_run_batch(lang, batch_keys))
            return out

        out = []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(_run_batch, lang, bkeys) for lang, bkeys in batches]
            for fut in as_completed(futures):
                out.extend(fut.result())
        return out
    finally:
        for sess in sessions:
            sess.close()


def _execute_translation_jobs(
    keys: list[_TranslationJobKey],
    fn: TranslatorFn,
    max_workers: int,
) -> list[tuple[_TranslationJobKey, str, str]]:
    def _run_one(key: _TranslationJobKey) -> tuple[_TranslationJobKey, str, str]:
        text, lang = key
        try:
            translated, detected = fn(text, lang)
            cleaned_tr = " ".join((translated or "").split())
            if not _is_valid_translation(text, cleaned_tr, lang):
                return key, "", normalize_lang_code(detected or lang)
            return key, cleaned_tr, normalize_lang_code(detected or lang)
        except Exception as exc:
            logger.warning("Erreur de traduction (%s): %s", lang, exc)
            return key, "", lang

    workers = max(1, min(max_workers, len(keys)))
    if workers == 1:
        return [_run_one(k) for k in keys]

    results: list[tuple[_TranslationJobKey, str, str]] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_run_one, k) for k in keys]
        for fut in as_completed(futures):
            results.append(fut.result())
    return results


def translate_articles(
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

    jobs, updated = _collect_translation_jobs(
        articles, enabled=enabled, include_summary=include_summary
    )
    if not jobs:
        return updated

    keys = list(jobs.keys())
    if translator_fn is None:
        results = _execute_batched_default_jobs(keys, timeout=timeout, max_workers=max_workers)
    else:
        results = _execute_translation_jobs(keys, translator_fn, max_workers=max_workers)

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
    updated = translate_articles(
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
    leads = [cluster.lead_article for cluster in report.iter_unique_clusters()]
    updated = translate_articles(
        leads,
        enabled=enabled,
        timeout=timeout,
        max_workers=max_workers,
        translator_fn=translator_fn,
    )
    if storage is not None and updated:
        storage.update_translations(updated)
    return len(updated)
