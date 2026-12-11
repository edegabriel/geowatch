"""Collecteurs de sources d'actualités (RSS/Atom/RDF et GDELT)."""

from .gdelt import fetch_all_gdelt
from .rss import fetch_all_rss

__all__ = ["fetch_all_rss", "fetch_all_gdelt"]
