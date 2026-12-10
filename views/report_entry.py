"""Өдрийн тайлан оруулах — утсан дээр ч хялбар байхаар ажил бүрийг тусдаа жижиг формоор оруулна."""
from datetime import date

import pandas as pd
import streamlit as st

import agent
import db
import ml
from views.common import current_user

DAY_LIMIT = 12  # Өдрийн нийт цаг үүнээс их бол сануулна


def _risk_for(user, task: dict, report_date) -> float | None:
    """15-р хичээлийн ML загвараар шинэ ажлын хоцрох магадлал (0–1)."""
    model = agent.get_delay_model()
    if model is None:
        return None
    hist = db.load_reports(user_id=user["id"])
    tasks = pd.DataFrame({"category": [task["category"]], "hours": [task["hours"]],
                          "deadline": [pd.to_datetime(task["deadline"]) if task["deadline"] else pd.NaT]})
    return float(ml.predict_risk(model, hist, user["id"], user.get("department"), tasks, report_date)[0])


def _risk_label(p: float) -> str:
    return "🔴 Өндөр" if p >= 0.6 else "🟡 Дунд" if p >= 0.4 else "🟢 Бага"


def render():
    user = current_user()
    st.header("📝 Өдрийн тайлан")
    st.caption(f"{user['full_name']} · {user.get('department') or '-'}")

    from views.my_dashboard import open_tasks
    ot = open_tasks(user["id"])
    if not ot.empty:
        soon = ot[ot["deadline"].notna() & (ot["deadline"].dt.date <= date.today() + pd.Timedelta(days=1))]
        if len(soon):
            st.info(f"⏰ {len(soon)} дуусаагүй ажлын хугацаа хэтэрсэн эсвэл маргаашаас өмнө дуусна. "
                    "**📈 Миний самбар** хэсгээс шалгаж, дууссаныг нь тэмдэглээрэй.")

    report_date = st.date_input("Огноо", value=date.today(), max_value=date.today(), format="YYYY-MM-DD")
    existing = db.load_reports(report_date, report_date, user_id=user["id"])
    done_hours = float(existing["hours"].sum()) if not existing.empty else 0.0

    # ---------- Нэг ажил нэмэх форм
    with st.form("task_form", clear_on_submit=True, border=True):
        st.markdown("**➕ Хийсэн ажил нэмэх**")
        task = st.text_input("Ажил*", placeholder="Жишээ нь: Сарын борлуулалтын тайлан бэлтгэсэн")
        c1, c2 = st.columns(2)
        hours = c1.number_input("Зарцуулсан цаг*", min_value=0.5, max_value=16.0, value=1.0, step=0.5)
        status = c2.selectbox("Төлөв", db.STATUSES)
        category = st.selectbox("Ангилал", db.CATEGORIES)
        with st.expander("Нэмэлт мэдээлэл (заавал биш)"):
            progress = st.slider("Гүйцэтгэл %", 0, 100, 100, step=10)
            deadline = st.date_input("Дуусах хугацаа", value=None, format="YYYY-MM-DD")
            description = st.text_area("Тайлбар", height=70)
            issues = st.text_area("Тулгарсан асуудал", height=70)
        submitted = st.form_submit_button("Нэмэх", type="primary", width="stretch")

    if submitted:
        if not task.strip():
            st.error("Ажлын нэрийг бичнэ үү.")
        else:
            record = dict(
                report_date=report_date.isoformat(), task=task.strip(), description=description.strip() or None,
                category=category, hours=float(hours), status=status,
                progress=100 if status == "Дууссан" else int(progress),
                deadline=deadline.isoformat() if deadline else None, issues=issues.strip() or None,
            )
            db.add_reports(user["id"], [record])
            msg = f"✅ \"{record['task']}\" нэмэгдлээ ({hours:g} цаг)."
            if status != "Дууссан":
                p = _risk_for(user, record, report_date)
                if p is not None:
                    msg += f" Хоцрох эрсдэл: {_risk_label(p)} ({p * 100:.0f}%)."
            if done_hours + hours > DAY_LIMIT:
                msg += f" ⚠️ Өнөөдрийн нийт цаг {done_hours + hours:g} боллоо."
            st.session_state["flash"] = msg
            st.rerun()

    # ---------- Тухайн өдрийн ажлууд
    st.markdown(f"**{report_date} — оруулсан ажлууд** · нийт **{done_hours:g} цаг**")
    if done_hours > DAY_LIMIT:
        st.warning(f"Энэ өдрийн нийт цаг {done_hours:g} байна ({DAY_LIMIT}-аас их). Зөв эсэхийг шалгана уу.")
    if existing.empty:
        st.info("Одоогоор ажил оруулаагүй байна. Дээрх формоор хийсэн ажил бүрээ нэмнэ үү.")
        return
    icons = {"Дууссан": "✅", "Хийгдэж байна": "🔄", "Хоцорсон": "⏰", "Эхлээгүй": "⏸️"}
    for r in existing.sort_values("id").itertuples():
        with st.container(border=True):
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"{icons.get(r.status, '')} **{r.task}**  \n{r.hours:g} цаг · {r.status} · {r.category or ''}"
                        + (f"  \n⚠️ {r.issues}" if isinstance(r.issues, str) and r.issues else ""))
            if c2.button("🗑️", key=f"del{r.id}", help="Устгах"):
                db.delete_report(int(r.id), user_id=user["id"])
                st.session_state["flash"] = "Устгагдлаа."
                st.rerun()
