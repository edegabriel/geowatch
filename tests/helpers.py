"""Fixtures et context managers partagés pour la suite de tests GeoWatch."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
import tempfile
import threading
from typing import Iterator

from geowatch.config import AppConfig, load_config
from geowatch.engine import GeoWatchEngine
from geowatch.web import create_web_server


@contextmanager
def temp_config(extra_yaml: str = "") -> Iterator[tuple[Path, Path, AppConfig]]:
    """Crée un dossier temporaire avec un `config.yaml` isolé (DB + output locaux)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        cfg_file = tmp / "config.yaml"
        base_yaml = (
            "general:\n"
            '  timezone: "Europe/Paris"\n'
            f'  database_path: "{tmp / "data" / "watch.db"}"\n'
            f'  output_dir: "{tmp / "output"}"\n'
            "gdelt:\n"
            "  enabled: false\n"
            "rss_feeds: []\n"
        )
        cfg_file.write_text(base_yaml + extra_yaml.lstrip("\n"), encoding="utf-8")
        yield tmp, cfg_file, load_config(cfg_file)


@contextmanager
def running_web_server(engine: GeoWatchEngine) -> Iterator[int]:
    """Démarre un serveur GeoWatch local sur un port éphémère et le ferme proprement."""
    server = create_web_server(engine, host="127.0.0.1", port=0)
    port = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield port
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
