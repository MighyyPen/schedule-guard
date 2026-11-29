"""Browser tests: three views, limitations notice, displayed = stored, keyboard use, WCAG 2.2 AA.

Every displayed value is compared with the stored document, formatted by the same functions the
app uses (``schedule_guard.app_view``), so a mismatch means the app changed a value.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from schedule_guard import app_queries as q
from schedule_guard import app_view as v
from schedule_guard.explain.template import value_text
from tests.app.conftest import AXE

TOLERANCES = (0, 1, 7)
APP_SOURCE = (Path(__file__).resolve().parents[2] / "app" / "main.py").read_text()


def goto(page, url: str, ready: str) -> None:
    page.goto(url)
    page.wait_for_selector(ready, timeout=30_000)


def table_rows(page, table_id: str) -> list[list[str]]:
    return page.eval_on_selector_all(
        f"#{table_id} tbody tr",
        "rows => rows.map(r => Array.from(r.cells).map(c => c.innerText.trim()))",
    )


# ---- structure -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path, heading",
    [
        ("", "Risk list"),
        ("issue", "Issue explanation"),
        ("importance", "Global feature importance"),
    ],
)
def test_each_view_loads_with_the_limitations_notice(page, app_url, path, heading) -> None:
    goto(page, f"{app_url}/{path}", "h1")
    assert page.locator("h1").first.inner_text().strip() == heading
    notice = page.get_by_text("These are predictions, not causes", exact=False)
    assert notice.count() == 1 and notice.first.is_visible()


def test_exactly_three_views(page, app_url) -> None:
    goto(page, f"{app_url}/", "#risk-table")
    links = page.locator('[data-testid="stSidebarNav"] a')
    assert sorted(links.all_inner_texts()) == sorted(
        ["Risk list", "Issue explanation", "Global feature importance"]
    )


def test_app_code_never_writes() -> None:
    writes = re.findall(
        r"\.(insert_\w+|update_\w+|replace_\w+|delete_\w+|drop\w*|bulk_write)\(", APP_SOURCE
    )
    assert writes == []


# ---- displayed = stored --------------------------------------------------------------------


@pytest.mark.parametrize("tolerance", TOLERANCES)
def test_risk_list_shows_stored_values(page, app_url, app_db, tolerance) -> None:
    _, _, db = app_db
    model = q.current_model(db, tolerance)
    stored = q.risk_page(db, model["model_version"], tolerance)
    goto(page, f"{app_url}/?tolerance={tolerance}", "#risk-table tbody tr")
    shown = table_rows(page, "risk-table")
    expected = [
        [
            r["display_id"],
            r["project"],
            v.fmt_probability(r["probability_late"]),
            "Yes" if r["predicted_late"] else "No",
            v.fmt_date(r["snapshot_time"]),
            str(k + 1),
        ]
        for k, r in enumerate(stored.rows)
    ]
    assert shown == expected
    assert re.search(rf"\b{stored.total} issues\b", page.inner_text("body"))


def test_issue_view_shows_stored_explanation(page, app_url, app_db) -> None:
    _, _, db = app_db
    t = 0
    model = q.current_model(db, t)
    rows = q.risk_page(db, model["model_version"], t, page_size=5).rows
    checked = 0
    for r in rows:
        pred, expl = q.issue(db, r["display_id"], model["model_version"], t)
        goto(
            page,
            f"{app_url}/issue?issue={r['display_id']}&tolerance={t}",
            "#contributions-table tbody tr",
        )
        body = page.inner_text("body")
        assert r["display_id"] in body
        assert v.fmt_probability(pred["probability_late"]) in body
        assert v.fmt_date(pred["snapshot_time"]) in body
        for s in expl["statements"]:
            assert s["text"] in body
        shown = table_rows(page, "contributions-table")[:10]
        expected = [
            [
                v.feature_label(c["feature"]),
                value_text(c["feature"], c["value"]),
                v.fmt_signed(c["shap"]),
                str(c["rank"]),
            ]
            for c in expl["contributions"][:10]
        ]
        assert shown == expected
        assert v.fmt_signed(expl["model_output"]) in body
        checked += 1
    assert checked == len(rows) > 0


def test_risk_list_link_opens_the_issue(page, app_url, app_db) -> None:
    _, _, db = app_db
    goto(page, f"{app_url}/?tolerance=0", "#risk-table tbody tr")
    first = page.locator("#risk-table tbody tr a").first
    did = first.inner_text().strip()
    first.click()
    page.wait_for_selector("#contributions-table", timeout=30_000)
    assert did in page.inner_text("body")


@pytest.mark.parametrize("tolerance", TOLERANCES)
def test_importance_view_shows_stored_values(page, app_url, app_db, tolerance) -> None:
    _, _, db = app_db
    model = q.current_model(db, tolerance)
    goto(page, f"{app_url}/importance?tolerance={tolerance}", "#importance-table tbody tr")
    expected = [
        [v.feature_label(i["feature"]), f"{i['mean_abs_shap']:.3f}", str(i["rank"])]
        for i in q.importance(db, model["model_version"], tolerance)
    ]
    assert table_rows(page, "importance-table") == expected


def test_unknown_issue_shows_a_message_not_an_error(page, app_url) -> None:
    goto(page, f"{app_url}/issue?issue=JBIDE-0000000000&tolerance=0", "h1")
    page.wait_for_timeout(1500)
    assert "No test-period prediction for JBIDE-0000000000" in page.inner_text("body")


def test_anonymised_ids_only(page, app_url) -> None:
    goto(page, f"{app_url}/?tolerance=0", "#risk-table tbody tr")
    body = page.inner_text("body")
    assert not re.search(r"\b(JBIDE|FLINK|JRASERVER)-\d+\b", body)  # no Jira keys
    assert not re.search(r"\b[A-Za-z]+:\d+\b", body)  # no internal issue_id
    assert re.search(r"\b(JBIDE|FLINK|JRASERVER)-[0-9a-f]{10}\b", body)


# ---- keyboard and accessibility -----------------------------------------------------------


def test_keyboard_only_reaches_an_issue(page, app_url) -> None:
    goto(page, f"{app_url}/?tolerance=0", "#risk-table tbody tr a")
    for _ in range(80):
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement.closest('#risk-table') !== null"):
            break
    else:
        pytest.fail("Tab never reached an issue link in the risk table")
    page.keyboard.press("Enter")
    page.wait_for_selector("#contributions-table", timeout=30_000)


@pytest.mark.parametrize(
    "path", ["?tolerance=0", "issue?tolerance=0&issue=", "importance?tolerance=0"]
)
def test_no_serious_or_critical_wcag_violations(page, app_url, app_db, path) -> None:
    if path.startswith("issue"):
        _, _, db = app_db
        model = q.current_model(db, 0)
        path += q.risk_page(db, model["model_version"], 0, page_size=1).rows[0]["display_id"]
        ready = "#contributions-table"
    else:
        ready = "#importance-table" if path.startswith("importance") else "#risk-table"
    goto(page, f"{app_url}/{path}", ready)
    page.add_script_tag(content=AXE)
    result = page.evaluate(
        "async () => await axe.run(document, {runOnly: {type: 'tag', values: "
        "['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']}})"
    )
    bad = [
        (x["id"], x["impact"], len(x["nodes"]))
        for x in result["violations"]
        if x["impact"] in ("critical", "serious")
    ]
    assert bad == [], f"axe-core violations on {path}: {bad}"
