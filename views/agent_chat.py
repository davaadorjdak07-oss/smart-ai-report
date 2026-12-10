"""7, 10-р хичээл: AI агенттай чатлах."""
import streamlit as st

import agent
import ai
import db
from views.common import allowed_departments, current_user

EMPLOYEE_EXAMPLES = [
    "Энэ долоо хоногийн тайлангаа бичиж өг",
    "Миний дуусаагүй ажлууд юу вэ?",
    "Энэ долоо хоногт хэдэн цаг ажилласан бэ?",
    "4 цагийн тайлан бичих ажлыг маргааш дуусгах эрсдэл хэр вэ?",
]
EXAMPLES = [
    "Энэ долоо хоногт хэн хамгийн их ачаалалтай байна?",
    "Энэ сарын хоцорсон ажлуудыг жагсаа",
    "Ирэх 5 ажлын өдрийн ачааллыг таамагла",
    "Сараа 5 цагийн харилцагчийн ажлыг өнөөдөртөө дуусгах бол хоцрох эрсдэл хэр вэ?",
    "Санаарай: Би долоо хоног бүрийн Баасан гарагт тайлан хянадаг",
]


def render():
    user = current_user()
    is_employee = user["role"] == "employee"
    st.header("🤖 AI туслах")
    if is_employee:
        st.caption("Өөрийн тайлангаар асуулт асууж, тайлангаа бичүүлж, хоцрох эрсдэлээ шалгана. "
                   "Туслах зөвхөн таны өөрийн мэдээллийг хардаг.")
    else:
        st.caption("Агент нь асуултыг ойлгоод мэдээллийн сангаас хэрэгсэл (tool) дуудаж, бодит тоонд тулгуурлан хариулна. "
                   "Өмнөх яриа болон таны 'санаарай' гэсэн тэмдэглэлийг санана.")

    ok, models = ai.ollama_status()
    with st.sidebar:
        st.markdown("**Агентын тохиргоо**")
        model = st.selectbox("Загвар", models, index=models.index(ai.DEFAULT_MODEL) if ai.DEFAULT_MODEL in models else 0) if models else None
        anonymize = st.checkbox("Нэрийг нууцлаж илгээх", value=True, help="LLM-д ажилтны нэрийг кодоор илгээнэ")
        if not models:
            st.warning("Ollama холбогдоогүй: энгийн (түлхүүр үгийн) горим")
        st.markdown("**Урт хугацааны санах ой**")
        for m in db.list_memories(user["id"]):
            c1, c2 = st.columns([5, 1])
            c1.caption(m["note"])
            if c2.button("✕", key=f"mem{m['id']}"):
                db.delete_memory(user["id"], m["id"])
                st.rerun()
        if st.button("Яриаг цэвэрлэх"):
            db.clear_agent_history(user["id"])
            st.rerun()

    for m in db.agent_history(user["id"], limit=30):
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if m.get("tools_used"):
                st.caption("🔧 " + m["tools_used"])

    st.write("Жишээ асуулт:")
    examples = EMPLOYEE_EXAMPLES if is_employee else EXAMPLES
    clicked = None
    cols = st.columns(2)
    for i, ex in enumerate(examples):
        if cols[i % 2].button(ex, key=ex, width="stretch"):
            clicked = ex
    question = st.chat_input("Асуултаа бичнэ үү...") or clicked
    if question:
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"), st.spinner("Бодож байна..."):
            bot = agent.Agent(user, allowed_departments())
            answer, used, engine = bot.ask(question, model, anonymize)
            st.markdown(answer)
            st.caption(f"🔧 {'; '.join(used) or 'хэрэгсэл ашиглаагүй'} · {engine}")
