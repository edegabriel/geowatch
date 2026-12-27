"""Utilitaires HTTP partagés : User-Agent, sessions et lecture streamée plafonnée."""

from __future__ import annotations

from typing import Mapping

import requests

DEFAULT_USER_AGENT = "GeoWatchBot/0.1 (+https://github.com/local/geowatch)"
MAX_RESPONSE_BYTES = 5 * 1024 * 1024  # 5 MiB max par réponse externe


def create_http_session(
    user_agent: str = DEFAULT_USER_AGENT,
    extra_headers: Mapping[str, str] | None = None,
) -> requests.Session:
    """Construit une session HTTP configurée avec un User-Agent homogène."""
    session = requests.Session()
    session.headers.update({"User-Agent": user_agent})
    if extra_headers:
        session.headers.update(extra_headers)
    return session


def read_limited_bytes(
    resp: requests.Response,
    max_bytes: int = MAX_RESPONSE_BYTES,
    *,
    label: str = "Réponse",
) -> bytes:
    """Lit une réponse HTTP en streaming en refusant tout corps dépassant `max_bytes`."""
    content_length = resp.headers.get("Content-Length")
    if content_length is not None:
        declared_size: int | None
        try:
            declared_size = int(content_length)
        except (TypeError, ValueError):
            declared_size = None
        if declared_size is not None and declared_size > max_bytes:
            raise ValueError(
                f"{label} trop volumineuse ({declared_size} octets > {max_bytes})"
            )

    chunks: list[bytes] = []
    total = 0
    for chunk in resp.iter_content(chunk_size=65536):
        if not chunk:
            continue
        total += len(chunk)
        if total > max_bytes:
            raise ValueError(
                f"{label} dépassant la taille maximale autorisée ({max_bytes} octets)"
            )
        chunks.append(chunk)
    return b"".join(chunks)
