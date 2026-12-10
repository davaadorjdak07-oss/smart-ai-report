"""14–16-р хичээл: Машин сургалтын шинжилгээ."""
import plotly.graph_objects as go
import streamlit as st

import db
import ml
import nlp
from views.common import INK2, SERIES, allowed_departments, style


@st.cache_data(show_spinner=False)
def _data(n_rows: int, department):
    raw = db.load_reports(department=department)
    clean, log = ml.clean(raw)
    return raw, clean, log


@st.cache_resource(show_spinner="Загваруудыг сургаж байна...")
def _delay(n_rows: int, department):
    return ml.train_delay_models(_data(n_rows, department)[1])


@st.cache_data(show_spinner="Текст ангилж байна...")
def _issues(texts: tuple, use_hf: bool):
    return nlp.classify_issues(list(texts), use_hf=use_hf)


def render():
    st.header("🧠 Машин сургалтын шинжилгээ")
    allowed = allowed_departments()
    department = None if allowed is None else allowed[0]
    n = len(db.load_reports(department=department))
    if n < 200:
        st.info("ML шинжилгээ хийхэд дор хаяж 200 тайлангийн мөр хэрэгтэй.")
        return
    raw, df, log = _data(n, department)
    st.caption(f"Өгөгдөл: {len(df):,} мөр · {df['report_date'].min():%Y-%m-%d} – {df['report_date'].max():%Y-%m-%d}"
               + (f" · {department}" if department else " · бүх хэлтэс"))

    tabs = st.tabs(["🧹 Өгөгдөл цэвэрлэх", "📈 Ачааллын таамаглал", "⏰ Хоцролтын эрсдэл", "👥 Ажилтны бүлэг", "💬 Асуудлын ангилал"])

    # ---------- 14. Preprocessing
    with tabs[0]:
        st.subheader("Өгөгдөл цэвэрлэх (14-р хичээл)")
        c = st.columns(3)
        c[0].metric("Түүхий мөр", f"{len(raw):,}")
        c[1].metric("Цэвэрлэсний дараа", f"{len(df):,}")
        c[2].metric("Хассан", f"{len(raw) - len(df):,}")
        for line in log:
            st.write("✔️ " + line)
        st.caption("Дүрэм: ижил ажилтан, огноо, ажил, цаг, төлөвтэй мөр = давхардал · нэг ажилд 16-аас их цаг = алдаа · "
                   "хоосон ангилал → 'Бусад'. Бүх ML загвар цэвэрлэсэн өгөгдөл дээр сурна.")

    # ---------- 14. Regression
    with tabs[1]:
        st.subheader("Ажлын ачааллын таамаглал — шугаман регресс (14-р хичээл)")
        fc = ml.forecast_workload(df)
        if fc is None:
            st.info("Өгөгдөл хангалтгүй.")
        else:
            c = st.columns(3)
            c[0].metric("MAE (шалгах өгөгдөл)", f"{fc.mae:.1f} цаг", help="Таамаг бодит утгаас дунджаар хэдэн цагаар зөрөх")
            c[1].metric("R²", f"{fc.r2:.2f}", help="1-д ойр байх тусам сайн. 0 бол дундаж утгаас ялгаагүй")
            c[2].metric("Ирэх 10 ажлын өдрийн дундаж", f"{fc.forecast['hours'].mean():.0f} цаг/өдөр")
            fig = go.Figure()
            fig.add_scatter(x=fc.history["report_date"], y=fc.history["hours"], mode="markers", name="Бодит",
                            marker=dict(color="#84b9f3", size=8), hovertemplate="%{x|%Y-%m-%d}: %{y:.0f} цаг<extra></extra>")
            fig.add_scatter(x=fc.history["report_date"], y=fc.history["fitted"], mode="lines", name="Загвар",
                            line=dict(color=SERIES[0], width=2), hovertemplate="%{x|%Y-%m-%d}: %{y:.0f} цаг<extra></extra>")
            fig.add_scatter(x=fc.forecast["report_date"], y=fc.forecast["hours"], mode="lines+markers", name="Таамаг",
                            line=dict(color=SERIES[1], width=2, dash="dot"), marker=dict(size=8),
                            hovertemplate="%{x|%Y-%m-%d}: %{y:.0f} цаг<extra></extra>")
            fig.update_layout(title="Өдрийн нийт ажлын цаг: бодит, загвар, таамаг", hovermode="x")
            fig.update_yaxes(title="цаг", rangemode="tozero")
            st.plotly_chart(style(fig, 380), width="stretch", theme=None)
            st.caption(f"Шинж чанар: хугацааны хандлага, гараг, сарын эцэс (25-аас хойш). Сүүлийн {fc.test_days} ажлын өдрийг "
                       "шалгах өгөгдөл болгож салгаж үнэлсэн (цаг хугацааны дарааллаар хуваасан).")

    # ---------- 15. Classification
    with tabs[2]:
        st.subheader("Ажил хоцрох эрсдэл — ангилал (15-р хичээл)")
        res = _delay(n, department)
        if res is None:
            st.info("Ангилал хийх өгөгдөл хангалтгүй.")
        else:
            st.write(f"Сургалт: **{res.n_train:,}** ажил ({res.split_date:%Y-%m-%d}-с өмнө) · Шалгалт: **{res.n_test:,}** ажил (түүнээс хойш). "
                     f"Сургалтын өгөгдөлд хоцорсон ажлын эзлэх хувь {res.extra['base_rate'] * 100:.0f}%.")
            fmt = {c: "{:.2f}" for c in res.table.columns if c != "Загвар"}
            st.dataframe(res.table.style.format(fmt).highlight_max(subset=["ROC-AUC", "F1 (test)"], color="#cce3fd"),
                         hide_index=True, width="stretch")
            st.caption("Precision: 'хоцорно' гэсэн таамгийн хэд нь зөв · Recall: бодит хоцролтын хэдийг илрүүлсэн · "
                       "F1: хоёрын тэнцвэр · ROC-AUC: эрсдэлээр эрэмбэлэх чадвар (0.5 = санамсаргүй).")

            left, right = st.columns(2)
            with left:
                cv = res.depth_curve
                fig = go.Figure()
                fig.add_scatter(x=cv["label"], y=cv["train"], name="Сургалт (train)", mode="lines+markers",
                                line=dict(color=SERIES[0], width=2), marker=dict(size=8))
                fig.add_scatter(x=cv["label"], y=cv["test"], name="Шалгалт (test)", mode="lines+markers",
                                line=dict(color=SERIES[1], width=2), marker=dict(size=8))
                fig.update_layout(title="Overfitting: модны гүн ба F1", hovermode="x")
                fig.update_xaxes(title="Decision Tree-ийн гүн", type="category")
                fig.update_yaxes(title="F1", range=[0, 1.05])
                st.plotly_chart(style(fig, 360), width="stretch", theme=None)
                st.caption("Гүн нэмэгдэхэд сургалтын F1 ~1 хүрч, шалгалтынх буурдаг — загвар өгөгдлийг 'цээжилж' байна (overfitting).")
            with right:
                imp = res.importances.sort_values("importance")
                fig = go.Figure(go.Bar(x=imp["importance"], y=imp["feature"], orientation="h", marker_color=SERIES[0],
                                       hovertemplate="%{y}: %{x:.3f}<extra></extra>"))
                fig.update_layout(title="Шинж чанарын нөлөө (Random Forest)", showlegend=False)
                st.plotly_chart(style(fig, 360), width="stretch", theme=None)

            cm = res.confusion
            st.write(f"**Шилдэг загвар: {res.best_name}** — Confusion matrix (шалгалтын өгөгдөл)")
            st.table({"": ["Бодит: хоцроогүй", "Бодит: хоцорсон"],
                      "Таамаг: хоцрохгүй": [cm[0, 0], cm[1, 0]], "Таамаг: хоцорно": [cm[0, 1], cm[1, 1]]})
            st.info("Энэ загвар нь менежерт эрсдэлтэй ажлыг эрт анзаарахад туслах зорилготой. "
                    "Ажилтныг үнэлэх, шийтгэх шийдвэрт ашиглахгүй (AI ёс зүйн бодлогыг үзнэ үү).")

    # ---------- 16. Unsupervised
    with tabs[3]:
        st.subheader("Ажилтныг ажлын хэв маягаар бүлэглэх — KMeans (16-р хичээл)")
        prof = ml.employee_profiles(df)
        if len(prof) < 4:
            st.info("Бүлэглэхэд дор хаяж 4 ажилтан хэрэгтэй.")
        else:
            k = st.slider("Бүлгийн тоо (k)", 2, min(5, len(prof) - 1), 3)
            out, centers, sil = ml.cluster_employees(prof, k)
            st.metric("Silhouette оноо", f"{sil:.2f}", help="-1..1; өндөр байх тусам бүлгүүд тод ялгардаг")
            fig = go.Figure()
            for i, (name, g) in enumerate(out.groupby("Бүлэг")):
                fig.add_scatter(x=g["pc1"], y=g["pc2"], mode="markers+text", name=name, text=g["employee"],
                                textposition="top center", textfont=dict(size=11, color=INK2),
                                marker=dict(size=12, color=SERIES[i % len(SERIES)], line=dict(color="white", width=2)),
                                hovertemplate="<b>%{text}</b><extra>" + name + "</extra>")
            fig.update_layout(title="Ажилтнууд (PCA-аар 2 хэмжээст болгосон)")
            fig.update_xaxes(title="PC1", showticklabels=False)
            fig.update_yaxes(title="PC2", showticklabels=False)
            st.plotly_chart(style(fig, 420), width="stretch", theme=None)
            st.write("Бүлэг бүрийн дундаж үзүүлэлт:")
            st.dataframe(centers.round(1), width="stretch")

    # ---------- 16. Hugging Face
    with tabs[4]:
        st.subheader("Асуудлын текстийг ангилах — Hugging Face pre-trained загвар (16-р хичээл)")
        issues = df[df["issues"].fillna("").str.strip() != ""]
        if issues.empty:
            st.info("Ажилтнууд асуудал бичээгүй байна.")
        else:
            use_hf = st.toggle(f"Hugging Face загвар ашиглах (`{nlp.HF_MODEL.split('/')[-1]}`)", value=False,
                               help="Анх удаа ~470MB татна. Унтраалттай үед түлхүүр үгээр ангилна.")
            uniq = tuple(sorted(issues["issues"].unique()))
            cats, scores, method = _issues(uniq, use_hf)
            if use_hf and method == "keywords":
                st.warning("Hugging Face загвар ачаалж чадсангүй (`pip install sentence-transformers` хийсэн, интернэттэй эсэхийг шалгана уу). Түлхүүр үгээр ангиллаа.")
            mapping = dict(zip(uniq, cats))
            issues = issues.assign(Ангилал=issues["issues"].map(mapping))
            counts = issues["Ангилал"].value_counts().sort_values()
            fig = go.Figure(go.Bar(x=counts.values, y=counts.index, orientation="h", marker_color=SERIES[0],
                                   hovertemplate="%{y}: %{x}<extra></extra>"))
            fig.update_layout(title="Тулгарсан асуудлын төрөл (давтамж)", showlegend=False)
            st.plotly_chart(style(fig, 320), width="stretch", theme=None)
            st.caption(f"Арга: {method}")
            st.dataframe({"Асуудлын текст": list(uniq), "Ангилал": cats, "Төстэй байдал": scores},
                         hide_index=True, width="stretch")
