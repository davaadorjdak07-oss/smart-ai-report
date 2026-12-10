"""Ажилтны хувийн самбар: өөрийн үзүүлэлт, хандлага, дуусаагүй ажил, зөвлөгөө."""
from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import analytics
import db
from views.common import INK2, SERIES, current_user, style


def open_tasks(user_id: int, days=14) -> pd.DataFrame:
    df = db.load_reports(start=date.today() - timedelta(days=days), user_id=user_id)
    if df.empty:
        return df
    return df[df["status"] != "Дууссан"].sort_values(["deadline", "report_date"], na_position="last")


def streak(df: pd.DataFrame) -> int:
    """Сүүлийн ажлын өдрүүдэд тасралтгүй тайлан оруулсан өдрийн тоо."""
    days = set(df["report_date"].dt.date) if not df.empty else set()
    d, n = date.today(), 0
    if d not in days:  # өнөөдөр хараахан оруулаагүй бол өчигдрөөс тоолно
        d -= timedelta(days=1)
    while True:
        if d.weekday() >= 5:
            d -= timedelta(days=1)
            continue
        if d not in days:
            return n
        n += 1
        d -= timedelta(days=1)


def tips(k: dict, kp: dict, n_overdue: int) -> list[str]:
    out = []
    if k["avg_hours"] > 9.5:
        out.append(f"Өдөрт дунджаар {k['avg_hours']:.1f} цаг ажиллаж байна. Ачааллаа менежертэйгээ ярилцаж, ажлаа хуваарилуулаарай.")
    if n_overdue:
        out.append(f"{n_overdue} ажлын хугацаа хэтэрсэн байна. Шинэ хугацааг менежертэйгээ тохирох эсвэл дууссан бол доороос тэмдэглээрэй.")
    if kp["reports"] and k["done_rate"] < kp["done_rate"] - 10:
        out.append("Дууссан ажлын хувь өмнөх үеэс буурсан. Том ажлаа жижиг алхамд хувааж, өдөр бүр нэгийг дуусгахыг зорь.")
    if k["reports"] and k["done_rate"] >= 80:
        out.append("Ажлын гүйцэтгэл сайн байна, ингээд үргэлжлүүлээрэй! 👏")
    if not out:
        out.append("Тайлангаа өдөр бүр оруулснаар AI туслах танд илүү оновчтой зөвлөгөө өгнө.")
    return out


def _task_card(r, user):
    if pd.notna(r.deadline):
        left = (r.deadline.date() - date.today()).days
        when = (f"🔴 {-left} өдөр хэтэрсэн" if left < 0 else "🟠 Өнөөдөр дуусна" if left == 0
                else "🟡 Маргааш" if left == 1 else f"🟢 {left} өдөр үлдсэн")
    else:
        when = "хугацаагүй"
    with st.container(border=True):
        c1, c2 = st.columns([4, 1])
        c1.markdown(f"**{r.task}**  \n{r.status} · {r.progress}% · {when}  \n"
                    f"<span style='color:{INK2};font-size:0.85em'>{r.report_date:%Y-%m-%d}-нд бүртгэсэн</span>",
                    unsafe_allow_html=True)
        if c2.button("✅ Дууссан", key=f"done{r.id}", width="stretch"):
            db.update_report_status(int(r.id), user["id"], "Дууссан", 100)
            st.session_state["flash"] = f"\"{r.task}\" дууссан гэж тэмдэглэлээ."
            st.rerun()


def render():
    user = current_user()
    st.header("📈 Миний самбар")
    period = st.segmented_control("Хугацаа", ["week", "month"], format_func=analytics.PERIODS.get,
                                  default="week") or "week"
    s, e, ps, pe = analytics.compare_ranges(period, date.today())
    df = db.load_reports(s, e, user_id=user["id"])
    prev = db.load_reports(ps, pe, user_id=user["id"])
    k, kp = analytics.kpis(df), analytics.kpis(prev)

    today_rows = db.load_reports(date.today(), date.today(), user_id=user["id"])
    if today_rows.empty and date.today().weekday() < 5:
        st.warning("📝 Өнөөдрийн тайлангаа хараахан оруулаагүй байна. **Тайлан оруулах** хуудас руу орж нэмээрэй.")

    c = st.columns(4)
    delta = (lambda a, b, f="{:+.1f}": None if not kp["reports"] else f.format(a - b))
    c[0].metric("Нийт цаг", f"{k['hours']:g}", delta(k["hours"], kp["hours"]))
    c[1].metric("Өдрийн дундаж", f"{k['avg_hours']:.1f} ц", delta(k["avg_hours"], kp["avg_hours"]))
    c[2].metric("Дууссан", f"{k['done_rate']:.0f}%", delta(k["done_rate"], kp["done_rate"], "{:+.0f} пункт"))
    c[3].metric("Тасралтгүй тайлагнасан", f"{streak(db.load_reports(start=date.today() - timedelta(days=60), user_id=user['id']))} өдөр")
    st.caption(f"{s} – {e} · сумтай тоо нь өмнөх ижил хугацаатай харьцуулсан өөрчлөлт")

    # ---------- Дуусаагүй ажил
    ot = open_tasks(user["id"])
    overdue = ot[ot["deadline"].notna() & (ot["deadline"].dt.date < date.today())] if not ot.empty else ot
    st.subheader("🗂️ Дуусаагүй ажлууд")
    if ot.empty:
        st.success("Сүүлийн 14 хоногт дуусаагүй ажил алга. 🎉")
    else:
        first, rest = ot.head(5), ot.iloc[5:20]
        for r in first.itertuples():
            _task_card(r, user)
        if len(rest):
            with st.expander(f"Бусад {len(ot) - 5} ажил"):
                for r in rest.itertuples():
                    _task_card(r, user)

    # ---------- Зөвлөгөө
    st.subheader("💡 Танд зөвлөгөө")
    for t in tips(k, kp, len(overdue)):
        st.write("• " + t)
    st.caption("Илүү дэлгэрэнгүй асуух бол **🤖 AI туслах** руу ороорой.")

    # ---------- Графикууд
    hist = db.load_reports(start=date.today() - timedelta(days=30), user_id=user["id"])
    if not hist.empty:
        daily = hist.groupby("report_date")["hours"].sum().reset_index()
        fig = go.Figure(go.Bar(x=daily["report_date"], y=daily["hours"], marker_color=SERIES[0],
                               hovertemplate="%{x|%m-%d}: %{y} цаг<extra></extra>"))
        fig.add_hline(y=analytics.STANDARD_DAY_HOURS, line_dash="dot", line_color=INK2,
                      annotation_text="8 цаг", annotation_font_color=INK2)
        fig.update_layout(title="Сүүлийн 30 хоногийн ажлын цаг", showlegend=False)
        st.plotly_chart(style(fig, 300), width="stretch", theme=None)
    if not df.empty:
        cat = df.groupby("category")["hours"].sum().sort_values()
        fig = go.Figure(go.Bar(x=cat.values, y=cat.index, orientation="h", marker_color=SERIES[0],
                               hovertemplate="%{y}: %{x} цаг<extra></extra>"))
        fig.update_layout(title="Цагаа юунд зарцуулсан бэ", showlegend=False)
        st.plotly_chart(style(fig, 280), width="stretch", theme=None)
