"""Notifieur Telegram via Bot API."""

from __future__ import annotations

import logging
import requests

from ..models import DigestReport, NewsCluster
from ..renderers import render_alert_text, render_digest_chat_summary, split_message

logger = logging.getLogger(__name__)


class TelegramNotifier:
    """Envoie les alertes critiques et résumés de digest sur Telegram."""

    def __init__(self, bot_token: str, chat_id: str, tz_name: str = "Europe/Paris", timeout: int = 15) -> None:
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.tz_name = tz_name
        self.timeout = timeout
        self.endpoint = f"https://api.telegram.org/bot{bot_token}/sendMessage"

    def send_text(self, text: str) -> bool:
        ok = True
        for chunk in split_message(text, max_len=4000):
            try:
                resp = requests.post(
                    self.endpoint,
                    json={
                        "chat_id": self.chat_id,
                        "text": chunk,
                        "disable_web_page_preview": True,
                    },
                    timeout=self.timeout,
                )
                resp.raise_for_status()
            except Exception as exc:
                logger.error("Erreur envoi Telegram: %s", exc)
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
