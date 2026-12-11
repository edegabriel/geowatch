"""Notifieur Discord via Webhook."""

from __future__ import annotations

import logging
import requests

from ..models import DigestReport, NewsCluster
from ..renderers import render_alert_text, render_digest_chat_summary, split_message

logger = logging.getLogger(__name__)


class DiscordNotifier:
    """Envoie les alertes et digests sur un salon Discord via Webhook."""

    def __init__(self, webhook_url: str, tz_name: str = "Europe/Paris", timeout: int = 15) -> None:
        self.webhook_url = webhook_url
        self.tz_name = tz_name
        self.timeout = timeout

    def send_text(self, text: str) -> bool:
        ok = True
        for chunk in split_message(text, max_len=1900):
            try:
                resp = requests.post(
                    self.webhook_url,
                    json={"content": chunk},
                    timeout=self.timeout,
                )
                resp.raise_for_status()
            except Exception as exc:
                logger.error("Erreur envoi Discord: %s", exc)
                ok = False
        return ok

    def send_alert(self, cluster: NewsCluster) -> bool:
        return self.send_text(render_alert_text(cluster, tz_name=self.tz_name))

    def send_digest(self, report: DigestReport) -> bool:
        ok = True
        for msg in render_digest_chat_summary(report, tz_name=self.tz_name):
            if not self.send_text(msg):
                ok = False
        return ok
