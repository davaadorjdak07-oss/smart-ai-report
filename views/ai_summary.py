import streamlit as st

import ai
import analytics
import db
from prompts import STYLES
from views.common import current_user, period_filters


def render():
    st.header("🤖 AI дүгнэлт, зөвлөмж")
    ok, models = ai.ollama_status()
    if ok and models:
        st.success(f"Ollama холбогдсон ({ai.OLLAMA_URL}). Суулгасан загвар: {', '.join(models)}")
        default = models.index(ai.DEFAULT_MODEL) if ai.DEFAULT_MODEL in models else 0
        model = st.selectbox("AI загвар", models, index=default)
    elif ok:
        st.warning(f"Ollama ажиллаж байгаа ч загвар суулгаагүй байна. Терминалд: `ollama pull {ai.DEFAULT_MODEL}`")
        model = None
    else:
        st.warning("Ollama холбогдоогүй байна. Дүрэмд суурилсан автомат дүгнэлт гарна. "
                   "AI ашиглахын тулд Ollama-г асаана уу (README-г үзнэ үү).")
        model = None

    df, prev, start, end, label, department, period = period_filters("ai")
    scope = department or "Бүх хэлтэс"

    c1, c2, c3 = st.columns(3)
    use_ai = c1.toggle("AI загвар ашиглах", value=model is not None, disabled=model is None)
    anonymize = c2.toggle("Нэрийг нууцлаж илгээх", value=True, help="LLM-д ажилтны нэрийг 'Ажилтан-01' гэх мэт кодоор илгээж, хариуг буцааж сэргээнэ")
    style_name = c3.selectbox("Prompt-ын хэв маяг", list(STYLES))
    if st.button("✨ Дүгнэлт гаргах", type="primary"):
        facts = analytics.build_facts(df, prev, f"{analytics.PERIOD_TITLES[period]} тайлан · {scope}", start, end)
        with st.spinner("Дүн шинжилгээ хийж байна... (локал загвар 1-2 минут болж магадгүй)"):
            text, engine, prompt = ai.generate_summary(facts, model or ai.DEFAULT_MODEL, use_ai=use_ai, style=style_name, anonymize=anonymize)
        db.save_summary(period, start, end, scope, text, engine, current_user()["id"])
        st.session_state["last_summary"] = (text, engine, prompt)

    if "last_summary" in st.session_state:
        text, engine, prompt = st.session_state["last_summary"]
        st.caption(f"Хөдөлгүүр: {engine}")
        st.info("AI-ийн дүгнэлт нь зөвлөмжийн шинжтэй. Шийдвэр гаргахаасаа өмнө тоо баримтыг самбараас шалгана уу.", icon="⚖️")
        if prompt:
            with st.expander("🔍 LLM-д илгээсэн prompt (ил тод байдал)"):
                st.code(prompt, language="markdown")
        st.markdown(text)
        st.download_button("⬇️ Дүгнэлтийг татах (.md)", text.encode("utf-8"), file_name=f"dugnelt_{start}_{end}.md")

    with st.expander("🕑 Өмнө гаргасан дүгнэлтүүд"):
        hist = db.list_summaries()
        if hist.empty:
            st.write("Одоогоор алга.")
        for r in hist.itertuples():
            with st.container(border=True):
                st.caption(f"{r.created_at} · {analytics.PERIODS.get(r.period_type, r.period_type)} "
                           f"{r.start_date} – {r.end_date} · {r.scope} · {r.engine} · {r.author}")
                st.markdown(r.content)
