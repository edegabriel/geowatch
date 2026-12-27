"""Utilitaires de gestion des fuseaux horaires et formatage des dates."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def resolve_timezone(tz_name: str) -> ZoneInfo:
    """Résout un nom de fuseau IANA avec repli sécurisé sur UTC."""
    try:
        return ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        return ZoneInfo("UTC")


def format_local_time(dt: datetime, tz_name: str) -> str:
    """Formate une date en heure locale lisible (`DD/MM/YYYY HH:MM TZ`)."""
    return dt.astimezone(resolve_timezone(tz_name)).strftime("%d/%m/%Y %H:%M %Z")


def format_date_slug(dt: datetime, tz_name: str) -> str:
    """Formate une date en slug ISO local (`YYYY-MM-DD`)."""
    return dt.astimezone(resolve_timezone(tz_name)).strftime("%Y-%m-%d")
