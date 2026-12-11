"""Sauvegarde locale des digests (Markdown & HTML) et alertes."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from ..models import DigestReport, NewsCluster
from ..renderers import (
    render_alert_text,
    render_digest_html,
    render_digest_markdown,
)


class LocalFileNotifier:
    """Écrit les rapports quotidiens et le journal d'alertes dans output/."""

    def __init__(self, output_dir: Path, tz_name: str = "Europe/Paris") -> None:
        self.output_dir = Path(output_dir)
        self.tz_name = tz_name
        self.digests_dir = self.output_dir / "digests"
        self.alerts_dir = self.output_dir / "alerts"
        self.digests_dir.mkdir(parents=True, exist_ok=True)
        self.alerts_dir.mkdir(parents=True, exist_ok=True)

    def _date_slug(self, dt: datetime) -> str:
        try:
            tz = ZoneInfo(self.tz_name)
        except Exception:
            tz = ZoneInfo("UTC")
        return dt.astimezone(tz).strftime("%Y-%m-%d")

    def save_digest(
        self,
        report: DigestReport,
        save_markdown: bool = True,
        save_html: bool = True,
    ) -> list[Path]:
        slug = self._date_slug(report.generated_at)
        written: list[Path] = []
        if save_markdown:
            md_path = self.digests_dir / f"{slug}.md"
            md_path.write_text(
                render_digest_markdown(report, tz_name=self.tz_name),
                encoding="utf-8",
            )
            written.append(md_path)
            (self.output_dir / "latest.md").write_text(
                md_path.read_text(encoding="utf-8"),
                encoding="utf-8",
            )
        if save_html:
            html_path = self.digests_dir / f"{slug}.html"
            html_path.write_text(
                render_digest_html(report, tz_name=self.tz_name),
                encoding="utf-8",
            )
            written.append(html_path)
            (self.output_dir / "latest.html").write_text(
                html_path.read_text(encoding="utf-8"),
                encoding="utf-8",
            )
        return written

    def save_alert(self, cluster: NewsCluster) -> Path:
        slug = self._date_slug(cluster.lead_article.published_at)
        alert_file = self.alerts_dir / f"{slug}.log"
        entry = render_alert_text(cluster, tz_name=self.tz_name) + "\n" + ("-" * 60) + "\n"
        with alert_file.open("a", encoding="utf-8") as f:
            f.write(entry)
        return alert_file
