"""Classification thématique et calcul d'importance par règles et mots-clés (sans LLM)."""

from __future__ import annotations
from datetime import datetime, timezone
from functools import lru_cache
import math
import re

from .config import AppConfig
from .geo import detect_geo
from .models import Article

# Constantes de pondération du scoring de base (0..100 avant corroboration multi-sources)
_TITLE_KEYWORD_MULTIPLIER = 1.2
_BODY_KEYWORD_MULTIPLIER = 0.65
_MAX_PER_TOPIC_BONUS = 26.0
_MAX_TOTAL_KEYWORD_BONUS = 38.0
_SOURCE_WEIGHT_BASE = 12.0
_CRITICAL_KEYWORD_BONUS = 9.0
_MAX_CRITICAL_BONUS = 22.0
_MULTI_COUNTRY_BONUS = 8.0
_SINGLE_COUNTRY_BONUS = 4.0
_ORGANIZATION_BONUS = 5.0
_RECENCY_DECAY_HOURS = 26.0
_RECENCY_FLOOR = 0.55
_RECENCY_WEIGHT = 0.45
_MAX_MATCHED_KEYWORDS = 10

# Thématiques géopolitiques -> mots-clés FR + EN + IT avec poids
TOPIC_RULES: dict[str, dict[str, float]] = {
    "Conflits & Sécurité": {
        "guerre": 16.0,
        "war": 16.0,
        "guerra": 16.0,
        "conflit": 12.0,
        "conflict": 12.0,
        "conflitto": 12.0,
        "cessez-le-feu": 18.0,
        "ceasefire": 18.0,
        "cessate il fuoco": 18.0,
        "missile": 15.0,
        "missili": 15.0,
        "frappe": 13.0,
        "frappe aérienne": 16.0,
        "airstrike": 16.0,
        "attacco aereo": 16.0,
        "raid": 13.0,
        "attaque": 12.0,
        "attack": 12.0,
        "attacco": 12.0,
        "invasion": 18.0,
        "invasione": 18.0,
        "offensive": 13.0,
        "offensiva": 13.0,
        "armée": 9.0,
        "military": 9.0,
        "esercito": 9.0,
        "militare": 9.0,
        "troupes": 11.0,
        "troops": 11.0,
        "truppe": 11.0,
        "nucléaire": 18.0,
        "nuclear": 18.0,
        "nucleare": 18.0,
        "otages": 14.0,
        "hostages": 14.0,
        "ostaggi": 14.0,
        "attentat": 16.0,
        "attentato": 16.0,
        "terrorism": 14.0,
        "terrorisme": 14.0,
        "terrorismo": 14.0,
        "frontière": 10.0,
        "border": 10.0,
        "frontiera": 10.0,
        "confine": 10.0,
    },
    "Diplomatie & Traités": {
        "diplomatie": 12.0,
        "diplomacy": 12.0,
        "diplomazia": 12.0,
        "diplomatique": 11.0,
        "diplomatic": 11.0,
        "diplomatico": 11.0,
        "sommet": 14.0,
        "summit": 14.0,
        "vertice": 14.0,
        "traité": 15.0,
        "treaty": 15.0,
        "trattato": 15.0,
        "accord": 11.0,
        "agreement": 11.0,
        "accordo": 11.0,
        "peace deal": 17.0,
        "accord de paix": 17.0,
        "accordo di pace": 17.0,
        "négociations": 12.0,
        "negotiations": 12.0,
        "negoziati": 12.0,
        "trattative": 12.0,
        "talks": 10.0,
        "ambassadeur": 11.0,
        "ambassador": 11.0,
        "ambasciatore": 11.0,
        "visite officielle": 12.0,
        "state visit": 12.0,
        "visita ufficiale": 12.0,
        "ministre des affaires étrangères": 13.0,
        "foreign minister": 13.0,
        "ministro degli esteri": 13.0,
        "secretary of state": 13.0,
        "alliance": 11.0,
        "alleanza": 11.0,
    },
    "Politique & Élections": {
        "élection": 13.0,
        "élections": 13.0,
        "election": 13.0,
        "elections": 13.0,
        "elezione": 13.0,
        "elezioni": 13.0,
        "présidentielle": 14.0,
        "presidential": 13.0,
        "presidenziali": 14.0,
        "législatives": 12.0,
        "parlement": 10.0,
        "parliament": 10.0,
        "parlamento": 10.0,
        "gouvernement": 9.0,
        "government": 9.0,
        "governo": 9.0,
        "premier ministre": 11.0,
        "prime minister": 11.0,
        "primo ministro": 11.0,
        "président": 10.0,
        "president": 10.0,
        "presidente": 10.0,
        "coup d'état": 22.0,
        "coup d'etat": 22.0,
        "military coup": 22.0,
        "colpo di stato": 22.0,
        "état d'urgence": 18.0,
        "state of emergency": 18.0,
        "stato di emergenza": 18.0,
        "manifestation": 11.0,
        "manifestations": 11.0,
        "protest": 11.0,
        "protests": 11.0,
        "protesta": 11.0,
        "proteste": 11.0,
        "référendum": 14.0,
        "referendum": 14.0,
        "démission": 13.0,
        "resigns": 13.0,
        "dimissioni": 13.0,
        "impeachment": 15.0,
    },
    "Économie & Sanctions": {
        "sanctions": 15.0,
        "sanzioni": 15.0,
        "embargo": 16.0,
        "droits de douane": 14.0,
        "tariffs": 14.0,
        "dazi": 14.0,
        "commerce": 9.0,
        "trade": 9.0,
        "commercio": 9.0,
        "inflation": 10.0,
        "inflazione": 10.0,
        "récession": 13.0,
        "recession": 13.0,
        "recessione": 13.0,
        "banque centrale": 11.0,
        "central bank": 11.0,
        "banca centrale": 11.0,
        "dette": 10.0,
        "debt": 10.0,
        "debito": 10.0,
        "pétrole": 11.0,
        "oil": 10.0,
        "petrolio": 11.0,
        "gaz": 10.0,
        "gas": 10.0,
        "energy": 9.0,
        "énergie": 9.0,
        "energia": 9.0,
        "semi-conducteurs": 12.0,
        "semiconductors": 12.0,
        "semiconduttori": 12.0,
    },
    "Crises humanitaires & Climat": {
        "séisme": 18.0,
        "earthquake": 18.0,
        "terremoto": 18.0,
        "sisma": 18.0,
        "tsunami": 20.0,
        "ouragan": 16.0,
        "typhon": 16.0,
        "cyclone": 16.0,
        "hurricane": 16.0,
        "uragano": 16.0,
        "ciclone": 16.0,
        "inondation": 14.0,
        "inondations": 14.0,
        "floods": 14.0,
        "alluvione": 14.0,
        "alluvioni": 14.0,
        "famine": 17.0,
        "carestia": 17.0,
        "réfugiés": 13.0,
        "refugees": 13.0,
        "rifugiati": 13.0,
        "humanitaire": 12.0,
        "humanitarian": 12.0,
        "umanitario": 12.0,
        "umanitaria": 12.0,
        "épidémie": 15.0,
        "outbreak": 14.0,
        "epidemia": 15.0,
        "cop": 11.0,
        "climat": 9.0,
        "climate": 9.0,
        "clima": 9.0,
    },
}

@lru_cache(maxsize=512)
def _compile_word_pattern(keyword: str) -> re.Pattern[str]:
    return re.compile(r"(?<!\w)" + re.escape(keyword) + r"(?!\w)", re.IGNORECASE)


# Précompilation regex pour éviter des faux positifs sur des sous-chaînes
_COMPILED_TOPICS: dict[str, list[tuple[str, float, re.Pattern[str]]]] = {
    topic: [(kw, weight, _compile_word_pattern(kw)) for kw, weight in kw_map.items()]
    for topic, kw_map in TOPIC_RULES.items()
}


def is_excluded(article: Article, exclude_keywords: list[str]) -> bool:
    """Retourne True si l'article correspond à un mot-clé explicitement exclu."""
    if not exclude_keywords:
        return False
    haystack = f"{article.title} {article.summary}"
    return any(
        bool(_compile_word_pattern(kw).search(haystack))
        for kw in exclude_keywords
        if kw
    )


def _score_topics(title: str, full_text: str) -> tuple[list[str], list[str], float]:
    topic_scores: list[tuple[float, str]] = []
    matched_keywords: list[str] = []
    keyword_bonus = 0.0

    for topic, patterns in _COMPILED_TOPICS.items():
        t_score = 0.0
        for kw, weight, pat in patterns:
            in_title = bool(pat.search(title))
            in_body = in_title or bool(pat.search(full_text))
            if in_body:
                t_score += weight * (
                    _TITLE_KEYWORD_MULTIPLIER if in_title else _BODY_KEYWORD_MULTIPLIER
                )
                if kw not in matched_keywords:
                    matched_keywords.append(kw)
        if t_score > 0:
            topic_scores.append((t_score, topic))
            keyword_bonus += min(t_score, _MAX_PER_TOPIC_BONUS)

    topic_scores.sort(key=lambda item: -item[0])
    topics = [topic for _, topic in topic_scores]
    return topics, matched_keywords, keyword_bonus


def _count_critical_hits(
    full_text: str, critical_keywords: list[str], matched_keywords: list[str]
) -> int:
    crit_hits = 0
    for ckw in critical_keywords:
        if ckw and _compile_word_pattern(ckw).search(full_text):
            crit_hits += 1
            if ckw not in matched_keywords:
                matched_keywords.append(ckw)
    return crit_hits


def _compute_base_score(
    article: Article,
    keyword_bonus: float,
    crit_hits: int,
    now: datetime,
) -> float:
    base = _SOURCE_WEIGHT_BASE * article.source_weight
    base += min(keyword_bonus, _MAX_TOTAL_KEYWORD_BONUS)
    base += min(crit_hits * _CRITICAL_KEYWORD_BONUS, _MAX_CRITICAL_BONUS)

    if len(article.countries) >= 2:
        base += _MULTI_COUNTRY_BONUS
    elif len(article.countries) == 1:
        base += _SINGLE_COUNTRY_BONUS
    if article.organizations:
        base += _ORGANIZATION_BONUS

    # Décroissance douce avec l'âge (demi-vie ~18h)
    age_hours = max(0.0, (now - article.published_at).total_seconds() / 3600.0)
    recency_factor = math.exp(-age_hours / _RECENCY_DECAY_HOURS)
    return round(min(100.0, base * (_RECENCY_FLOOR + _RECENCY_WEIGHT * recency_factor)), 2)


def enrich_article(
    article: Article, config: AppConfig, now: datetime | None = None
) -> Article:
    """Enrichit un article avec pays, régions, organisations, thématiques et score initial."""
    now = now or datetime.now(timezone.utc)
    geo = detect_geo(article.title, article.summary, region_hint=article.region_hint)
    article.countries = geo.countries
    article.regions = geo.regions
    article.organizations = geo.organizations

    full_text = f"{article.title} {article.summary}"
    topics, matched_keywords, keyword_bonus = _score_topics(article.title, full_text)
    crit_hits = _count_critical_hits(
        full_text, config.alerts.critical_keywords, matched_keywords
    )

    article.topics = topics
    article.matched_keywords = matched_keywords[:_MAX_MATCHED_KEYWORDS]
    article.base_score = _compute_base_score(article, keyword_bonus, crit_hits, now)
    return article
