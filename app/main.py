"""Schedule Guard: read-only Streamlit prototype (CLAUDE.md §8).

Three views: risk list, issue explanation and global feature importance. A limitations notice
appears on every page. The app connects as the read-only database user (``MONGO_APP_URI``), shows
anonymised ids only, and displays stored values unchanged (``tests/app/``).

Run: ``make app`` (needs ``make db-app-user`` once).
"""

from __future__ import annotations

import os

import streamlit as st
from dotenv import load_dotenv
from pymongo import MongoClient

from schedule_guard import app_queries as q
from schedule_guard import app_view as v

load_dotenv(override=False)
st.set_page_config(page_title="Schedule Guard", layout="wide")


@st.cache_resource
def _db():
    uri = os.environ.get("MONGO_APP_URI", "").strip()
    name = os.environ.get("MONGO_DB_NAME", "").strip()
    if not uri or not name:
        st.error("MONGO_APP_URI and MONGO_DB_NAME must be set (run `make db-app-user`).")
        st.stop()
    return MongoClient(uri, serverSelectionTimeoutMS=5000)[name]


def _tolerance(db) -> int:
    """Tolerance chosen in the sidebar, kept in the URL so links preserve it."""
    options = q.tolerances(db)
    if not options:
        st.error("No current model found. Run `make reproduce` first.")
        st.stop()
    try:
        wanted = int(st.query_params.get("tolerance", options[0]))
    except ValueError:
        wanted = options[0]
    index = options.index(wanted) if wanted in options else 0
    t = st.sidebar.radio(
        "Late means resolved more than this many days after the release date",
        options,
        index=index,
        format_func=lambda d: f"{d} day" + ("" if d == 1 else "s"),
    )
    st.query_params["tolerance"] = str(t)
    return t


def risk_list() -> None:
    db = _db()
    t = _tolerance(db)
    model = q.current_model(db, t)
    st.title("Risk list")
    st.write("Test-period issues, highest predicted risk first. Select an issue to see why.")
    project_options = ["All projects", *q.projects(db, model["model_version"])]
    project = st.selectbox("Project", project_options)
    page_no = st.number_input("Page", min_value=1, value=1, step=1)
    page = q.risk_page(
        db,
        model["model_version"],
        t,
        None if project == "All projects" else project,
        int(page_no) - 1,
    )
    st.write(
        f"Page {page.page + 1} of {page.n_pages} · {page.total} issues · issues with risk at "
        f"or above {v.fmt_probability(model['threshold'])} are flagged as likely late."
    )
    st.markdown(
        v.TABLE_CSS + v.risk_table(page.rows, t, page.page * page.page_size + 1),
        unsafe_allow_html=True,
    )


def issue_explanation() -> None:
    db = _db()
    t = _tolerance(db)
    model = q.current_model(db, t)
    st.title("Issue explanation")
    display_id = st.text_input(
        "Anonymised issue id (for example JBIDE-0247bb26e5)", value=st.query_params.get("issue", "")
    ).strip()
    if not display_id:
        st.write("Enter an issue id, or open one from the risk list.")
        return
    st.query_params["issue"] = display_id
    found = q.issue(db, display_id, model["model_version"], t)
    if found is None:
        st.warning(f"No test-period prediction for {display_id} at this tolerance.")
        return
    pred, expl = found
    st.header(display_id)
    c1, c2, c3 = st.columns(3)
    c1.metric("Predicted risk of being late", v.fmt_probability(pred["probability_late"]))
    c2.metric(
        "Flagged as likely late",
        "Yes" if pred["predicted_late"] else "No",
        help=f"Flagged when the risk is at least {v.fmt_probability(pred['threshold'])}.",
    )
    c3.metric("Committed to its release on", v.fmt_date(pred["snapshot_time"]))
    st.subheader("Main factors")
    st.markdown("\n".join(f"- {s['text']}" for s in expl["statements"]) or "No large factors.")
    st.markdown(v.SCALE_NOTE)
    st.markdown(
        v.TABLE_CSS + v.contributions_table(expl["contributions"], limit=10), unsafe_allow_html=True
    )
    with st.expander("All 36 factors"):
        st.markdown(v.contributions_table(expl["contributions"]), unsafe_allow_html=True)
    st.markdown(
        f"Base value {v.fmt_signed(expl['base_value'])} + contributions = raw score "
        f"{v.fmt_signed(expl['model_output'])} (log-odds). Project {pred['project']}."
    )


def global_importance() -> None:
    db = _db()
    t = _tolerance(db)
    model = q.current_model(db, t)
    st.title("Global feature importance")
    st.write(
        "How much each factor contributed, on average, to predictions in the test period "
        "(mean absolute contribution). A large value means the factor often moved the "
        "prediction; it does not mean it causes delays."
    )
    st.markdown(
        v.TABLE_CSS + v.importance_table(q.importance(db, model["model_version"], t)),
        unsafe_allow_html=True,
    )


nav = st.navigation(
    [
        st.Page(risk_list, title="Risk list", default=True),  # default page lives at "/"
        st.Page(issue_explanation, title="Issue explanation", url_path="issue"),
        st.Page(global_importance, title="Global feature importance", url_path="importance"),
    ]
)
st.info(v.LIMITATIONS)
nav.run()
