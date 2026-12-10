from datetime import date

import pandas as pd
import streamlit as st

import agent
import db
import ml
from views.common import current_user


def _empty_rows(n=3):
    return pd.DataFrame(
        {
            "Ажил": [""] * n,
            "Тайлбар": [""] * n,
            "Ангилал": ["Үндсэн ажил"] * n,
            "Цаг": [0.0] * n,
            "Төлөв": ["Дууссан"] * n,
            "Гүйцэтгэл %": [100] * n,
            "Дуусах хугацаа": [None] * n,
            "Асуудал": [""] * n,
        }
    ).astype({"Дуусах хугацаа": "datetime64[ns]"})


def _txt(v):
    return str(v).strip() if pd.notna(v) and str(v).strip() else None


def rows_to_records(rows: pd.DataFrame, report_date) -> list[dict]:
    records = []
    for _, r in rows.iterrows():
        deadline = pd.to_datetime(r["Дуусах хугацаа"], errors="coerce")
        hours = pd.to_numeric(r["Цаг"], errors="coerce")
        progress = pd.to_numeric(r["Гүйцэтгэл %"], errors="coerce")
        status = r["Төлөв"] if r["Төлөв"] in db.STATUSES else "Дууссан"
        records.append(
            dict(
                report_date=report_date.isoformat(),
                task=str(r["Ажил"]).strip(),
                description=_txt(r["Тайлбар"]),
                category=r["Ангилал"] if pd.notna(r["Ангилал"]) else "Бусад",
                hours=float(hours) if pd.notna(hours) else 0.0,
                status=status,
                progress=int(progress) if pd.notna(progress) else (100 if status == "Дууссан" else 0),
                deadline=deadline.date().isoformat() if pd.notna(deadline) else None,
                issues=_txt(r["Асуудал"]),
            )
        )
    return records


def render():
    user = current_user()
    st.header("📝 Өдрийн тайлан оруулах")
    st.write(f"**{user['full_name']}** · {user.get('department') or '-'} · {user.get('position') or ''}")

    report_date = st.date_input("Тайлангийн огноо", value=date.today(), max_value=date.today(), format="YYYY-MM-DD")

    existing = db.load_reports(report_date, report_date, user_id=user["id"])
    if not existing.empty:
        st.info(f"Энэ өдөр аль хэдийн {len(existing)} ажил тайлагнасан ({existing['hours'].sum():g} цаг). Шинээр нэмж болно.")

    st.caption("Хийсэн ажил бүрээ нэг мөрөнд бичнэ. Доод талын ➕ дээр дарж мөр нэмнэ.")
    edited = st.data_editor(
        _empty_rows(),
        key=f"editor_{report_date}",
        num_rows="dynamic",
        width="stretch",
        column_config={
            "Ажил": st.column_config.TextColumn(required=True, width="large"),
            "Тайлбар": st.column_config.TextColumn(width="medium"),
            "Ангилал": st.column_config.SelectboxColumn(options=db.CATEGORIES, required=True),
            "Цаг": st.column_config.NumberColumn(min_value=0.0, max_value=24.0, step=0.5, format="%.1f"),
            "Төлөв": st.column_config.SelectboxColumn(options=db.STATUSES, required=True),
            "Гүйцэтгэл %": st.column_config.NumberColumn(min_value=0, max_value=100, step=10),
            "Дуусах хугацаа": st.column_config.DateColumn(format="YYYY-MM-DD"),
            "Асуудал": st.column_config.TextColumn(help="Тулгарсан саад, асуудал (байвал)"),
        },
    )

    rows = edited[edited["Ажил"].fillna("").str.strip() != ""]
    total = rows["Цаг"].fillna(0).sum()
    st.metric("Энэ удаа оруулах нийт цаг", f"{total:g}")
    if total + (existing["hours"].sum() if not existing.empty else 0) > 12:
        st.warning("Өдрийн нийт цаг 12-оос их байна. Зөв эсэхийг шалгана уу.")

    if st.button("🔮 Хоцрох эрсдэлийг ML-ээр шалгах", disabled=rows.empty,
                 help="15-р хичээлийн ангиллын загвар: ажлын ангилал, цаг, дуусах хугацаа, таны сүүлийн ачааллаас хоцрох магадлалыг тооцно"):
        with st.spinner("Загвар ажиллаж байна..."):
            model = agent.get_delay_model()
        if model is None:
            st.info("Загвар сургах өгөгдөл хараахан хангалтгүй байна.")
        else:
            tasks = pd.DataFrame({"category": rows["Ангилал"], "hours": rows["Цаг"],
                                  "deadline": pd.to_datetime(rows["Дуусах хугацаа"], errors="coerce")})
            hist = db.load_reports(user_id=user["id"])
            risk = ml.predict_risk(model, hist, user["id"], user.get("department"), tasks, report_date)
            out = pd.DataFrame({"Ажил": rows["Ажил"].values, "Хоцрох магадлал": (risk * 100).round(0)})
            out["Түвшин"] = pd.cut(out["Хоцрох магадлал"], [-1, 40, 60, 101], labels=["🟢 Бага", "🟡 Дунд", "🔴 Өндөр"])
            st.dataframe(out, hide_index=True, width="stretch",
                         column_config={"Хоцрох магадлал": st.column_config.ProgressColumn(format="%d%%", min_value=0, max_value=100)})
            st.caption("Таамаг нь зөвлөмж төдий. Эрсдэл өндөр бол менежертэйгээ хугацаа, ачааллаа ярилцаарай.")

    if st.button("💾 Хадгалах", type="primary", disabled=rows.empty):
        records = rows_to_records(rows, report_date)
        n = db.add_reports(user["id"], records)
        st.session_state["flash"] = f"{n} ажил амжилттай хадгалагдлаа."
        st.session_state.pop(f"editor_{report_date}", None)
        st.rerun()
