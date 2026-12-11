"""Notifieur Email SMTP (HTML + texte brut)."""

from __future__ import annotations

from email.message import EmailMessage
import logging
import smtplib

from ..config import NotificationConfig
from ..models import DigestReport, NewsCluster
from ..renderers import render_alert_text, render_digest_html, render_digest_markdown

logger = logging.getLogger(__name__)


class EmailNotifier:
    """Envoie des alertes et digests quotidiens par SMTP."""

    def __init__(self, cfg: NotificationConfig, tz_name: str = "Europe/Paris") -> None:
        self.cfg = cfg
        self.tz_name = tz_name

    def _send_email(self, subject: str, text_body: str, html_body: str | None = None) -> bool:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.cfg.smtp_from
        msg["To"] = self.cfg.smtp_to
        msg.set_content(text_body)
        if html_body:
            msg.add_alternative(html_body, subtype="html")

        try:
            with smtplib.SMTP(self.cfg.smtp_host, self.cfg.smtp_port, timeout=20) as server:
                if self.cfg.smtp_use_tls:
                    server.starttls()
                if self.cfg.smtp_user and self.cfg.smtp_password:
                    server.login(self.cfg.smtp_user, self.cfg.smtp_password)
                server.send_message(msg)
            return True
        except Exception as exc:
            logger.error("Erreur envoi Email SMTP: %s", exc)
            return False

    def send_alert(self, cluster: NewsCluster) -> bool:
        subject = f"[ALERTE GEOWATCH] {cluster.lead_article.title[:90]}"
        body = render_alert_text(cluster, tz_name=self.tz_name)
        return self._send_email(subject, body)

    def send_digest(self, report: DigestReport) -> bool:
        date_str = report.generated_at.strftime("%d/%m/%Y")
        subject = f"[GeoWatch] Digest International du {date_str}"
        text_body = render_digest_markdown(report, tz_name=self.tz_name)
        html_body = render_digest_html(report, tz_name=self.tz_name)
        return self._send_email(subject, text_body, html_body)
