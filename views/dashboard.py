import plotly.graph_objects as go
import streamlit as st

import analytics
from views.common import INK2, LOAD_COLORS, STATUS_COLORS, period_filters, style


def _delta(now, prev, fmt="{:+.0f}"):
    return None if prev in (None, 0) else fmt.format(now - prev)


def render():
    st.header("📊 Удирдлагын самбар")
    df, prev, start, end, label, department, period = period_filters("dash")

    if df.empty:
        st.info("Сонгосон хугацаанд тайлан алга. Өөр огноо сонгоно уу.")
        return

    k, kp = analytics.kpis(df), analytics.kpis(prev)
    c = st.columns(5)
    c[0].metric("Тайлан ирүүлсэн ажилтан", k["employees"], _delta(k["employees"], kp["employees"]))
    c[1].metric("Нийт цаг", f"{k['hours']:.0f}", _delta(k["hours"], kp["hours"]))
    c[2].metric("Өдрийн дундаж цаг", f"{k['avg_hours']:.1f}", _delta(k["avg_hours"], kp["avg_hours"], "{:+.1f}"))
    c[3].metric("Дууссан ажил", f"{k['done_rate']:.0f}%", _delta(k["done_rate"], kp["done_rate"], "{:+.0f} пункт"))
    c[4].metric("Хоцорсон ажил", k["delayed"], _delta(k["delayed"], kp["delayed"]), delta_color="inverse")
    st.caption("Сумтай тоо нь өмнөх ижил хугацаатай харьцуулсан өөрчлөлт.")

    wl = analytics.workload(df)
    left, right = st.columns(2)

    # 1. Ажлын ачаалал
    with left:
        w = wl.sort_values("avg_daily_hours")
        fig = go.Figure()
        for level, color in LOAD_COLORS.items():
            part = w[w["load_level"] == level]
            fig.add_bar(
                y=part["employee"], x=part["avg_daily_hours"], orientation="h", name=level, marker_color=color,
                customdata=part[["hours", "days", "department"]],
                hovertemplate="<b>%{y}</b><br>%{customdata[2]}<br>Өдрийн дундаж: %{x} цаг"
                              "<br>Нийт: %{customdata[0]} цаг, %{customdata[1]} өдөр<extra></extra>",
            )
        fig.add_vline(x=analytics.STANDARD_DAY_HOURS, line_dash="dot", line_color=INK2,
                      annotation_text=f"хэвийн {analytics.STANDARD_DAY_HOURS} цаг", annotation_position="bottom right", annotation_font_color=INK2)
        fig.update_layout(title="Ажилтны өдрийн дундаж ажлын цаг", barmode="stack", yaxis=dict(categoryorder="array", categoryarray=w["employee"]))
        fig.update_xaxes(title="цаг / өдөр")
        st.plotly_chart(style(fig, height=max(320, 28 * len(w) + 90)), width="stretch", theme=None)

    # 2. Ажлын төлөв ажилтнаар
    with right:
        counts = df.groupby(["employee", "status"]).size().unstack(fill_value=0)
        order = counts.sum(axis=1).sort_values().index
        fig = go.Figure()
        for status, color in STATUS_COLORS.items():
            if status in counts:
                fig.add_bar(y=order, x=counts.loc[order, status], orientation="h", name=status, marker_color=color,
                            hovertemplate="<b>%{y}</b><br>" + status + ": %{x}<extra></extra>")
        fig.update_layout(title="Ажлын төлөв (ажлын тоо)", barmode="stack")
        st.plotly_chart(style(fig, height=max(320, 28 * len(order) + 90)), width="stretch", theme=None)

    # 3. Цаг хугацааны хандлага
    if period != "day":
        trend = analytics.daily_trend(df)
        t1, t2 = st.columns(2)
        with t1:
            fig = go.Figure(go.Scatter(x=trend["report_date"], y=trend["hours"], mode="lines+markers",
                                       line=dict(color="#257de0", width=2), marker=dict(size=8),
                                       hovertemplate="%{x|%Y-%m-%d}<br>%{y} цаг<extra></extra>"))
            fig.update_layout(title="Өдөр бүрийн нийт ажлын цаг", hovermode="x")
            fig.update_yaxes(rangemode="tozero")
            st.plotly_chart(style(fig), width="stretch", theme=None)
        with t2:
            fig = go.Figure(go.Scatter(x=trend["report_date"], y=trend["done_rate"], mode="lines+markers",
                                       line=dict(color="#0aac23", width=2), marker=dict(size=8),
                                       hovertemplate="%{x|%Y-%m-%d}<br>Дууссан %{y}%<extra></extra>"))
            fig.update_layout(title="Өдөр бүрийн дууссан ажлын хувь", hovermode="x")
            fig.update_yaxes(range=[0, 105], ticksuffix="%")
            st.plotly_chart(style(fig), width="stretch", theme=None)

    # 4. Бүтээмжийн өөрчлөлт
    b1, b2 = st.columns(2)
    with b1:
        ch = analytics.productivity_change(df, prev)
        ch = ch[ch["hours_prev"] > 0]
        if not ch.empty:
            colors = ["#ec4647" if v < 0 else "#257de0" for v in ch["done_rate_change"]]
            fig = go.Figure(go.Bar(
                y=ch["employee"], x=ch["done_rate_change"], orientation="h", marker_color=colors,
                customdata=ch[["done_rate_prev", "done_rate_now"]].round(0),
                hovertemplate="<b>%{y}</b><br>Өмнө: %{customdata[0]}% → Одоо: %{customdata[1]}%"
                              "<br>Өөрчлөлт: %{x:+} пункт<extra></extra>",
            ))
            fig.update_layout(title="Бүтээмжийн өөрчлөлт (өмнөх үетэй)", showlegend=False)
            fig.update_xaxes(title="дууссан ажлын хувийн өөрчлөлт, пункт", zeroline=True, zerolinecolor=INK2)
            st.plotly_chart(style(fig, height=max(320, 28 * len(ch) + 90)), width="stretch", theme=None)
        else:
            st.info("Өмнөх үеийн өгөгдөл байхгүй тул бүтээмжийн өөрчлөлт харуулах боломжгүй.")
    with b2:
        cat = df.groupby("category")["hours"].sum().sort_values()
        fig = go.Figure(go.Bar(y=cat.index, x=cat.values, orientation="h", marker_color="#257de0",
                               hovertemplate="%{y}: %{x} цаг<extra></extra>"))
        fig.update_layout(title="Цагийн зарцуулалт ажлын ангиллаар", showlegend=False)
        fig.update_xaxes(title="цаг")
        st.plotly_chart(style(fig), width="stretch", theme=None)

    # 5. Хоцролт
    st.subheader("⏰ Хоцорсон ажлууд")
    d = analytics.mark_delays(df)
    late = d[d["is_delayed"]][["report_date", "employee", "department", "task", "deadline", "progress", "issues"]]
    if late.empty:
        st.success("Хоцорсон ажил алга.")
    else:
        late = late.assign(report_date=late["report_date"].dt.date, deadline=late["deadline"].dt.date)
        st.dataframe(late.rename(columns={
            "report_date": "Огноо", "employee": "Ажилтан", "department": "Хэлтэс", "task": "Ажил",
            "deadline": "Дуусах хугацаа", "progress": "Гүйцэтгэл %", "issues": "Асуудал"}),
            hide_index=True, width="stretch")

    # 6. Ачааллын хүснэгт + татах
    st.subheader("👥 Ажилтны ачааллын хүснэгт")
    table = wl.rename(columns={
        "employee": "Ажилтан", "department": "Хэлтэс", "tasks": "Ажлын тоо", "hours": "Нийт цаг", "days": "Өдөр",
        "done": "Дууссан", "delayed": "Хоцорсон", "avg_daily_hours": "Өдрийн дундаж цаг",
        "done_rate": "Дууссан %", "load_level": "Ачаалал"})
    st.dataframe(table, hide_index=True, width="stretch")
    st.download_button("⬇️ Түүхий өгөгдлийг CSV-ээр татах", df.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"tailan_{start}_{end}.csv", mime="text/csv")
