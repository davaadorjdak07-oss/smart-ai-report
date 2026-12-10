import streamlit as st

import db
from views.common import current_user


def render():
    user = current_user()
    st.header("🔑 Миний бүртгэл")
    st.write(f"**{user['full_name']}** · `{user['username']}` · {db.ROLES[user['role']]} · {user.get('department') or '-'}")
    if st.session_state.get("demo"):
        st.info("Демо хувилбарт нууц үг солих боломжийг хаасан.")
        return
    with st.form("pw", clear_on_submit=True):
        old = st.text_input("Одоогийн нууц үг", type="password")
        new = st.text_input("Шинэ нууц үг (8+ тэмдэгт)", type="password")
        new2 = st.text_input("Шинэ нууц үг давтах", type="password")
        if st.form_submit_button("Нууц үг солих", type="primary"):
            if len(new) < 8:
                st.error("Шинэ нууц үг дор хаяж 8 тэмдэгт байна.")
            elif new != new2:
                st.error("Шинэ нууц үг таарахгүй байна.")
            elif not db.change_password(user["id"], old, new):
                st.error("Одоогийн нууц үг буруу байна.")
            else:
                st.success("Нууц үг солигдлоо.")
