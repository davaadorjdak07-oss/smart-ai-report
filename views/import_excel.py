import streamlit as st

import importer


def render():
    st.header("📥 Excel-ээс тайлан импортлох")
    st.write("Өмнө Excel-д хөтөлж байсан тайлангаа нэг мэдээллийн санд нэгтгэнэ. "
             "Эхлээд загвар файлыг татаж, баганын нэрийг яг ижил байлгана уу.")
    st.download_button("⬇️ Excel загвар татах", importer.template_bytes(), file_name="tailan_zagvar.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    up = st.file_uploader("Excel (.xlsx) эсвэл CSV файл", type=["xlsx", "xls", "csv"])
    if not up:
        return
    try:
        raw = importer.parse_file(up)
    except Exception as e:  # noqa: BLE001 - хэрэглэгчид ойлгомжтой мессеж харуулна
        st.error(f"Файл уншихад алдаа гарлаа: {e}")
        return

    valid, errors = importer.validate(raw)
    st.write(f"Нийт {len(raw)} мөр · ✅ зөв {len(valid)} · ❌ алдаатай {len(errors)}")
    if errors:
        with st.expander(f"Алдаатай {len(errors)} мөр (эдгээрийг алгасна)", expanded=True):
            st.write("\n".join(f"- {e}" for e in errors[:100]))
    if not valid.empty:
        st.dataframe(valid.head(50), hide_index=True, width="stretch")
        if st.button(f"💾 {len(valid)} мөрийг хадгалах", type="primary"):
            n = importer.save(valid)
            st.session_state["flash"] = f"{n} мөр амжилттай импортлогдлоо."
            st.rerun()
