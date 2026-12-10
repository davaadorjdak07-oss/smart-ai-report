"""Хуудсуудад хамтран ашиглах туслах функцууд."""
from datetime import date

import plotly.graph_objects as go
import streamlit as st

import analytics
import db

# Өнгө (dataviz лавлах палитр)
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
STATUS_COLORS = {"Дууссан": "#0aac23", "Хийгдэж байна": "#257de0", "Хоцорсон": "#dc3c3d", "Эхлээгүй": "#9c9c9c"}
LOAD_COLORS = {"Сул": "#84b9f3", "Хэвийн": "#0aac23", "Хэт ачаалалтай": "#dc3c3d"}
INK, INK2, GRID = "#191919", "#666666", "#e7e7e7"


def current_user() -> dict:
    return st.session_state["user"]


def can_manage(user=None) -> bool:
    user = user or current_user()
    return user["role"] in ("admin", "manager")


def allowed_departments(user=None) -> list[str] | None:
    """None = бүх хэлтэс. Менежер зөвхөн өөрийн хэлтсийг харна (Удирдлагын хэлтэс бүгдийг)."""
    user = user or current_user()
    if user["role"] == "admin" or user.get("department") == "Удирдлага":
        return None
    return [user["department"]]


def style(fig: go.Figure, height=340) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=10, r=20, t=80, b=50),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=INK, size=13, family="Source Sans Pro, sans-serif"),
        title=dict(font=dict(size=15), x=0, xref="paper", xanchor="left", y=0.98, yref="container", yanchor="top"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title_text="", font=dict(color=INK2)),
        bargap=0.25,
        hoverlabel=dict(bgcolor="white", font_color=INK),
    )
    fig.update_xaxes(automargin=True, showgrid=False, linecolor=GRID, tickfont=dict(color=INK2), title_font=dict(color=INK2))
    fig.update_yaxes(automargin=True, gridcolor=GRID, zeroline=False, tickfont=dict(color=INK2), title_font=dict(color=INK2))
    fig.update_traces(marker_line_color="white", marker_line_width=2, selector=dict(type="bar"))
    return fig


def period_filters(key: str, with_department=True):
    """Хугацаа, хэлтэс сонгох шүүлтүүр. (df, prev_df, start, end, label, department) буцаана."""
    cols = st.columns([1, 1, 1.4] if with_department else [1, 1])
    period = cols[0].selectbox(
        "Хугацаа", list(analytics.PERIODS), format_func=analytics.PERIODS.get, index=1, key=f"{key}_p"
    )
    ref = cols[1].date_input("Огноо", value=date.today(), key=f"{key}_d", format="YYYY-MM-DD")
    department = None
    if with_department:
        allowed = allowed_departments()
        options = (["Бүх хэлтэс"] + db.list_departments()) if allowed is None else allowed
        choice = cols[2].selectbox("Хэлтэс", options, key=f"{key}_dep")
        department = None if choice == "Бүх хэлтэс" else choice
    start, end, pstart, pend = analytics.compare_ranges(period, ref)
    df = db.load_reports(start, end, department=department)
    prev = db.load_reports(pstart, pend, department=department)
    label = analytics.PERIODS[period]
    st.caption(f"Сонгосон үе: **{start} – {end}** · Харьцуулах өмнөх үе: {pstart} – {pend}")
    return df, prev, start, end, label, department, period
