from datetime import date, timedelta

import streamlit as st

import db
from views.common import current_user


def render():
    user = current_user()
    st.header("📋 Миний тайлангууд")
    c1, c2 = st.columns(2)
    start = c1.date_input("Эхлэх", value=date.today() - timedelta(days=14), format="YYYY-MM-DD")
    end = c2.date_input("Дуусах", value=date.today(), format="YYYY-MM-DD")
    df = db.load_reports(start, end, user_id=user["id"])
    if df.empty:
        st.info("Энэ хугацаанд тайлан алга.")
        return

    m1, m2, m3 = st.columns(3)
    m1.metric("Ажлын тоо", len(df))
    m2.metric("Нийт цаг", f"{df['hours'].sum():g}")
    m3.metric("Дууссан", f"{(df['status'] == 'Дууссан').mean() * 100:.0f}%")

    show = df[["id", "report_date", "task", "category", "hours", "status", "progress", "deadline", "issues"]].copy()
    show["report_date"] = show["report_date"].dt.date
    show["deadline"] = show["deadline"].dt.date
    st.dataframe(
        show.rename(columns={
            "id": "№", "report_date": "Огноо", "task": "Ажил", "category": "Ангилал", "hours": "Цаг",
            "status": "Төлөв", "progress": "Гүйцэтгэл %", "deadline": "Дуусах хугацаа", "issues": "Асуудал",
        }),
        hide_index=True, width="stretch",
    )

    with st.expander("🗑️ Буруу оруулсан мөр устгах"):
        rid = st.selectbox(
            "Устгах мөр", df["id"].tolist(),
            format_func=lambda i: f"№{i} · " + df.loc[df["id"] == i, "task"].iloc[0],
        )
        if st.button("Устгах"):
            db.delete_report(int(rid), user_id=user["id"])
            st.session_state["flash"] = f"№{rid} мөр устгагдлаа."
            st.rerun()
