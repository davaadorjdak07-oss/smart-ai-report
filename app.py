"""SMART AI REPORT – Байгууллагын тайлан, ажлын ачааллыг бууруулах ухаалаг систем.
Ажиллуулах: streamlit run app.py"""
import os
from datetime import date, timedelta
from pathlib import Path

import streamlit as st

import db
import sample_data
from views import agent_chat, ai_policy, ai_summary, dashboard, import_excel, ml_page, my_reports, report_entry, users
from views.common import can_manage

st.set_page_config(page_title="SMART AI REPORT", page_icon="📊", layout="wide")
db.init_db()


def is_demo() -> bool:
    """Онлайн демо горим: Streamlit Community Cloud дээр (/mount/src) эсвэл SMART_REPORT_DEMO=1 үед."""
    if os.environ.get("SMART_REPORT_DEMO") == "1" or Path(__file__).resolve().as_posix().startswith("/mount/src/"):
        return True
    try:
        return bool(st.secrets.get("DEMO_MODE", False))
    except Exception:  # noqa: BLE001 - secrets файл байхгүй
        return False


DEMO = is_demo()
st.session_state["demo"] = DEMO


def ensure_demo_data():
    """Демо горимд жишээ өгөгдлийг автоматаар үүсгэж, хуучирсан бол шинэчилнэ."""
    if db.user_count() == 0:
        sample_data.generate()
        return
    with db.get_conn() as conn:
        last = conn.execute("SELECT MAX(report_date) FROM reports").fetchone()[0]
    if last is None or date.fromisoformat(last) < date.today() - timedelta(days=3):
        sample_data.generate()


DEMO_ACCOUNTS = [
    ("director", "Гүйцэтгэх захирал — бүх хэлтэс, самбар, AI, ML"),
    ("sales_manager", "Борлуулалтын менежер — зөвхөн өөрийн хэлтэс"),
    ("saraa", "Ажилтан — тайлан оруулах, хоцрох эрсдэл"),
    ("admin", "Админ — хэрэглэгч удирдах"),
]


def first_run():
    st.title("📊 SMART AI REPORT")
    st.subheader("Анхны тохиргоо")
    st.write("Систем хоосон байна. Жишээ өгөгдлөөр турших эсвэл өөрийн админ эрхийг үүсгэнэ үү.")
    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.markdown("**Жишээ өгөгдөл ачаалах**\n\n14 хэрэглэгч, 5 хэлтэс, сүүлийн 6 гаруй сарын тайлан. "
                    f"Бүх нууц үг: `{sample_data.DEFAULT_PASSWORD}`")
        if st.button("Жишээ өгөгдөл үүсгэх", type="primary"):
            sample_data.generate()
            st.rerun()
    with c2, st.container(border=True), st.form("admin"):
        st.markdown("**Хоосноос эхлэх (админ үүсгэх)**")
        username = st.text_input("Нэвтрэх нэр", "admin")
        full_name = st.text_input("Бүтэн нэр")
        department = st.text_input("Хэлтэс", "Удирдлага")
        pw = st.text_input("Нууц үг", type="password")
        if st.form_submit_button("Үүсгэх") and username and full_name and pw:
            db.create_user(username, full_name, pw, "admin", department, "Админ")
            st.rerun()


def login():
    st.title("📊 SMART AI REPORT")
    st.caption("Байгууллагын тайлан, ажлын ачааллыг бууруулах ухаалаг систем")
    if DEMO:
        st.info("**Демо хувилбар.** Доорх бүртгэлээр нэвтэрч үзнэ үү. Бүгдийн нууц үг: `1234`. "
                "Онлайн хувилбарт локал AI (Ollama) байхгүй тул AI дүгнэлт, агент энгийн горимоор ажиллана.")
        st.table({"Нэвтрэх нэр": [a for a, _ in DEMO_ACCOUNTS], "Юуг үзэх вэ": [b for _, b in DEMO_ACCOUNTS]})
    with st.form("login"):
        username = st.text_input("Нэвтрэх нэр")
        password = st.text_input("Нууц үг", type="password")
        if st.form_submit_button("Нэвтрэх", type="primary"):
            user = db.authenticate(username, password)
            if user:
                st.session_state["user"] = user
                st.rerun()
            st.error("Нэвтрэх нэр эсвэл нууц үг буруу байна.")


def main():
    if DEMO:
        ensure_demo_data()
    if db.user_count() == 0:
        first_run()
        return
    if "user" not in st.session_state:
        login()
        return

    user = st.session_state["user"]
    with st.sidebar:
        st.markdown(f"### {user['full_name']}")
        st.caption(f"{db.ROLES[user['role']]} · {user.get('department') or ''}")
        if st.button("Гарах"):
            st.session_state.clear()
            st.rerun()

    pages = {
        "Ажилтан": [
            st.Page(report_entry.render, title="Тайлан оруулах", icon="📝", url_path="entry", default=True),
            st.Page(my_reports.render, title="Миний тайлан", icon="📋", url_path="my"),
            st.Page(ai_policy.render, title="AI ёс зүйн бодлого", icon="⚖️", url_path="policy"),
        ]
    }
    if can_manage(user):
        pages["Удирдлага"] = [
            st.Page(dashboard.render, title="Удирдлагын самбар", icon="📊", url_path="dashboard"),
            st.Page(ai_summary.render, title="AI дүгнэлт", icon="✨", url_path="ai"),
            st.Page(agent_chat.render, title="AI агент", icon="🤖", url_path="agent"),
            st.Page(ml_page.render, title="ML шинжилгээ", icon="🧠", url_path="ml"),
            st.Page(import_excel.render, title="Excel импорт", icon="📥", url_path="import"),
        ]
    if user["role"] == "admin":
        pages["Тохиргоо"] = [st.Page(users.render, title="Хэрэглэгчид", icon="👤", url_path="users")]

    nav = st.navigation(pages)
    if msg := st.session_state.pop("flash", None):
        st.toast(msg, icon="✅")
    nav.run()


main()
