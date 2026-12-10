"""13-р хичээл: Ёс зүйтэй, хариуцлагатай AI — системийн AI бодлого."""
from pathlib import Path

import streamlit as st

POLICY = Path(__file__).resolve().parent.parent / "docs" / "AI_POLICY.md"


def render():
    st.header("⚖️ AI ашиглалтын бодлого")
    if POLICY.exists():
        st.markdown(POLICY.read_text(encoding="utf-8"))
    else:
        st.warning("docs/AI_POLICY.md файл олдсонгүй.")
