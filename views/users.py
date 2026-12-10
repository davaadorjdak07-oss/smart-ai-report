import streamlit as st

import db
import importer


def render():
    st.header("👤 Хэрэглэгч удирдах")
    users = db.list_users()
    show = users.assign(role=users["role"].map(db.ROLES), active=users["active"].map({1: "Тийм", 0: "Үгүй"}))
    st.dataframe(show.rename(columns={"id": "№", "username": "Нэвтрэх нэр", "full_name": "Нэр", "role": "Эрх",
                                      "department": "Хэлтэс", "position": "Албан тушаал", "active": "Идэвхтэй"}),
                 hide_index=True, width="stretch")

    if st.session_state.get("demo"):
        st.info("Демо хувилбарт хэрэглэгч нэмэх, засах боломжийг хаасан (бусад үзэгчдэд нөлөөлөхгүйн тулд).")
        return
    departments = db.list_departments()
    tab_new, tab_bulk, tab_edit = st.tabs(["➕ Шинэ хэрэглэгч", "📥 Excel-ээр бөөнөөр", "✏️ Засах"])
    with tab_bulk:
        bulk_import()
    with tab_new, st.form("new_user", clear_on_submit=True):
        c1, c2 = st.columns(2)
        username = c1.text_input("Нэвтрэх нэр*")
        full_name = c2.text_input("Бүтэн нэр*")
        role = c1.selectbox("Эрх", list(db.ROLES), format_func=db.ROLES.get, index=2)
        dep = c2.selectbox("Хэлтэс", departments + ["(шинэ хэлтэс)"])
        new_dep = c2.text_input("Шинэ хэлтсийн нэр", help="Дээр '(шинэ хэлтэс)' сонгосон бол")
        position = c1.text_input("Албан тушаал")
        pw = c1.text_input("Нууц үг*", type="password")
        if st.form_submit_button("Нэмэх", type="primary"):
            department = new_dep.strip() if dep == "(шинэ хэлтэс)" else dep
            if not (username and full_name and pw and department):
                st.error("Од (*) тэмдэгтэй талбар болон хэлтсийг бөглөнө үү.")
            else:
                try:
                    db.create_user(username, full_name, pw, role, department, position)
                    st.session_state["flash"] = f"{full_name} нэмэгдлээ."
                    st.rerun()
                except db.IntegrityError:
                    st.error("Ийм нэвтрэх нэр бүртгэлтэй байна.")

    with tab_edit:
        uid = st.selectbox("Хэрэглэгч", users["id"].tolist(),
                           format_func=lambda i: users.set_index("id").loc[i, "full_name"])
        u = users.set_index("id").loc[uid]
        with st.form("edit_user"):
            c1, c2 = st.columns(2)
            full_name = c1.text_input("Бүтэн нэр", u["full_name"])
            role = c2.selectbox("Эрх", list(db.ROLES), format_func=db.ROLES.get, index=list(db.ROLES).index(u["role"]))
            dep = c1.selectbox("Хэлтэс", departments,
                               index=departments.index(u["department"]) if u["department"] in departments else 0)
            position = c2.text_input("Албан тушаал", u["position"] or "")
            active = c1.checkbox("Идэвхтэй", bool(u["active"]))
            pw = c2.text_input("Шинэ нууц үг (солих бол)", type="password")
            if st.form_submit_button("Хадгалах", type="primary"):
                db.update_user(int(uid), full_name, role, dep, position, active, pw or None)
                st.session_state["flash"] = "Хадгалагдлаа."
                st.rerun()


def bulk_import():
    st.write("Ажилтнуудаа нэг Excel файлаар нэг дор нэмнэ. Нууц үгийг хоосон орхивол систем үүсгэж өгнө.")
    st.download_button("⬇️ Ажилтны загвар файл", importer.users_template_bytes(), file_name="ajiltnuud_zagvar.xlsx")
    up = st.file_uploader("Ажилтнуудын Excel/CSV", type=["xlsx", "csv"], key="users_upload")
    if not up:
        return
    try:
        valid, errors = importer.parse_users(up)
    except Exception as e:  # noqa: BLE001
        st.error(f"Файл уншихад алдаа: {e}")
        return
    if errors:
        st.warning("Алгасах мөрүүд:\n" + "\n".join(f"- {e}" for e in errors))
    if valid.empty:
        return
    preview = valid.drop(columns="password").assign(role=valid["role"].map(db.ROLES))
    st.dataframe(preview, hide_index=True, width="stretch")
    if st.button(f"✅ {len(valid)} ажилтныг нэмэх", type="primary"):
        importer.create_users(valid)
        st.session_state["new_credentials"] = valid[["full_name", "username", "password"]].rename(
            columns={"full_name": "Нэр", "username": "Нэвтрэх нэр", "password": "Түр нууц үг"})
    if "new_credentials" in st.session_state:
        cred = st.session_state["new_credentials"]
        st.success(f"{len(cred)} ажилтан нэмэгдлээ. Доорх файлыг татаж, ажилтан бүрт нэвтрэх мэдээллийг нь өгнө үү. "
                   "Нэвтэрсний дараа 'Миний бүртгэл' хэсгээс нууц үгээ солихыг сануулаарай.")
        st.download_button("⬇️ Нэвтрэх мэдээлэл (CSV)", cred.to_csv(index=False).encode("utf-8-sig"),
                           file_name="nevtreh_medeelel.csv", mime="text/csv")
