"""Sauvegarde locale des digests (Markdown & HTML) et alertes."""

from __future__ import annotations

from pathlib import Path

from ..models import DigestReport, NewsCluster
from ..renderers import (
    render_alert_text,
    render_digest_html,
    render_digest_markdown,
)
from ..timeutils import format_date_slug


class LocalFileNotifier:
    """Écrit les rapports quotidiens et le journal d'alertes dans output/."""

    def __init__(self, output_dir: Path, tz_name: str = "Europe/Paris") -> None:
        self.output_dir = Path(output_dir)
        self.tz_name = tz_name
        self.digests_dir = self.output_dir / "digests"
        self.alerts_dir = self.output_dir / "alerts"
        self.digests_dir.mkdir(parents=True, exist_ok=True)
        self.alerts_dir.mkdir(parents=True, exist_ok=True)

    def _write_digest_pair(self, archive_path: Path, latest_name: str, content: str) -> Path:
        archive_path.write_text(content, encoding="utf-8")
        (self.output_dir / latest_name).write_text(content, encoding="utf-8")
        return archive_path

    def save_digest(
        self,
        report: DigestReport,
        save_markdown: bool = True,
        save_html: bool = True,
    ) -> list[Path]:
        slug = format_date_slug(report.generated_at, self.tz_name)
        written: list[Path] = []
        if save_markdown:
            md_content = render_digest_markdown(report, tz_name=self.tz_name)
            written.append(
                self._write_digest_pair(self.digests_dir / f"{slug}.md", "latest.md", md_content)
            )
        if save_html:
            html_content = render_digest_html(report, tz_name=self.tz_name)
            written.append(
                self._write_digest_pair(
                    self.digests_dir / f"{slug}.html", "latest.html", html_content
                )
            )
        return written

    def save_alert(self, cluster: NewsCluster) -> Path:
        slug = format_date_slug(cluster.lead_article.published_at, self.tz_name)
        alert_file = self.alerts_dir / f"{slug}.log"
        entry = render_alert_text(cluster, tz_name=self.tz_name) + "\n" + ("-" * 60) + "\n"
        with alert_file.open("a", encoding="utf-8") as f:
            f.write(entry)
        return alert_file
