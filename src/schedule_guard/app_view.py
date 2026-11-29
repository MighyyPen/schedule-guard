"""HTML for the app's tables and text (pure; no Streamlit, no database).

Tables are plain semantic HTML: a ``<caption>``, ``<th scope>`` headers and one ``<tr>`` per row,
so screen readers can navigate them. Streamlit's default data grid draws on a canvas, which
they cannot. Every value is escaped. Formatting lives here so tests can compare displayed text
with stored values exactly (``tests/app/``).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from html import escape
from typing import Any
from urllib.parse import quote

from schedule_guard.explain.template import FEATURE_TEXT, value_text

LIMITATIONS = (
    "**Limitations.** These are predictions, not causes. A factor *contributed to* a "
    "prediction; it did not cause a delay. Contributions (SHAP values) explain the model's "
    "score on its internal log-odds scale, not the project itself. The risk shown is the "
    "model's calibrated probability that the issue misses the release it was first planned "
    "for. Results come from three public Jira projects (JBIDE, FLINK, JRASERVER) and may not "
    "carry over to other teams. The prototype shows anonymised issue ids only."
)

SCALE_NOTE = (
    "Contributions are on the model's internal (log-odds) scale. Positive values pushed the "
    "predicted risk up, negative values pushed it down. They add up, with the base value, to "
    "the model's raw score."
)


def fmt_probability(p: float) -> str:
    """Calibrated probability as a whole percentage, e.g. ``48%``."""
    return f"{p:.0%}"


def fmt_date(d: datetime) -> str:
    """Snapshot date as ``YYYY-MM-DD``."""
    return d.strftime("%Y-%m-%d")


def fmt_signed(x: float) -> str:
    """Contribution with sign and three decimals, e.g. ``+0.223``."""
    return f"{x:+.3f}"


def feature_label(feature: str) -> str:
    return FEATURE_TEXT[feature][0]


def _table(
    caption: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    table_id: str,
    numeric: Sequence[int] = (),
) -> str:
    head = "".join(f'<th scope="col">{escape(h)}</th>' for h in headers)
    body = []
    for r in rows:
        cells = []
        for j, cell in enumerate(r):
            cls = ' class="num"' if j in numeric else ""
            tag = 'th scope="row"' if j == 0 else "td"
            close = "th" if j == 0 else "td"
            cells.append(f"<{tag}{cls}>{cell}</{close}>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    return (
        f'<table id="{table_id}" class="sg-table"><caption>{escape(caption)}</caption>'
        f"<thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"
    )


def issue_link(display_id: str, tolerance: int) -> str:
    """Link from the risk list to the issue view (same tab, keyboard-focusable)."""
    href = f"issue?issue={quote(display_id)}&tolerance={tolerance}"
    return f'<a href="{escape(href)}" target="_self">{escape(display_id)}</a>'


def risk_table(rows: Sequence[dict[str, Any]], tolerance: int, start_rank: int) -> str:
    """The risk list as an accessible HTML table."""
    out = []
    for k, r in enumerate(rows):
        out.append(
            [
                issue_link(r["display_id"], tolerance),
                escape(r["project"]),
                escape(fmt_probability(r["probability_late"])),
                "Yes" if r["predicted_late"] else "No",
                escape(fmt_date(r["snapshot_time"])),
                str(start_rank + k),
            ]
        )
    return _table(
        f"Issues ranked by predicted risk of being late ({tolerance}-day tolerance)",
        ["Issue", "Project", "Predicted risk", "Flagged as likely late", "Committed on", "Rank"],
        out,
        "risk-table",
        numeric=(2, 5),
    )


def contributions_table(contributions: Sequence[dict[str, Any]], limit: int | None = None) -> str:
    """One issue's contributions, largest first."""
    rows = []
    for c in contributions[:limit] if limit else contributions:
        rows.append(
            [
                escape(feature_label(c["feature"])),
                escape(value_text(c["feature"], c["value"])),
                escape(fmt_signed(c["shap"])),
                str(c["rank"]),
            ]
        )
    return _table(
        "What contributed to this prediction (largest first)",
        ["Factor", "Value at commitment", "Contribution (log-odds)", "Rank"],
        rows,
        "contributions-table",
        numeric=(2, 3),
    )


def importance_table(items: Sequence[dict[str, Any]]) -> str:
    """Global importance: mean |SHAP| per feature over the test period."""
    rows = [
        [escape(feature_label(i["feature"])), escape(f"{i['mean_abs_shap']:.3f}"), str(i["rank"])]
        for i in items
    ]
    return _table(
        "Average size of each factor's contribution across test-period predictions",
        ["Factor", "Mean absolute contribution (log-odds)", "Rank"],
        rows,
        "importance-table",
        numeric=(1, 2),
    )


TABLE_CSS = """
<style>
.sg-table { border-collapse: collapse; width: 100%; font-size: 0.95rem; }
.sg-table caption { text-align: left; font-weight: 600; padding: 0.5rem 0; }
.sg-table th, .sg-table td { border: 1px solid #8a8a8a; padding: 0.35rem 0.6rem;
  text-align: left; }
.sg-table thead th { background: #e8eaed; color: #111; }
.sg-table td.num, .sg-table th.num { text-align: right; font-variant-numeric: tabular-nums; }
.sg-table a { color: #0b57d0; text-decoration: underline; }
.sg-table a:focus { outline: 3px solid #0b57d0; outline-offset: 2px; }
@media (prefers-color-scheme: dark) {
  .sg-table thead th { background: #2b2f36; color: #f1f3f4; }
  .sg-table a { color: #8ab4f8; }
}
</style>
"""
