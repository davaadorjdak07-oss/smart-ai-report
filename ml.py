"""Машин сургалт (14–16-р хичээл):
- Өгөгдөл цэвэрлэх (preprocessing)
- Регресс: ирэх өдрүүдийн ажлын ачааллыг таамаглах
- Ангилал: ажил хоцрох эрсдэлийг таамаглах, үнэлгээ, overfitting шалгах
- Хяналтгүй сургалт: ажилтныг ажлын хэв маягаар бүлэглэх (KMeans)
"""
from dataclasses import dataclass, field
from datetime import timedelta

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import PCA
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import (
    accuracy_score, confusion_matrix, f1_score, mean_absolute_error, precision_score, r2_score,
    recall_score, roc_auc_score, silhouette_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

import db

MAX_HOURS_PER_TASK = 16


# ---------------------------------------------------------------- 14. Өгөгдөл цэвэрлэх
def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Давхардал, хэт их утга, хоосон утгыг цэвэрлэж, юу хийснээ тайлбарлана."""
    log = []
    d = df.copy()
    key = ["user_id", "report_date", "task", "hours", "status"]
    dups = d.duplicated(subset=key)
    if dups.any():
        log.append(f"Давхардсан {int(dups.sum())} мөрийг хассан.")
        d = d[~dups]
    out = d["hours"] > MAX_HOURS_PER_TASK
    if out.any():
        log.append(f"Нэг ажилд {MAX_HOURS_PER_TASK}-аас их цаг бичсэн {int(out.sum())} мөрийг (алдаатай гэж үзэж) хассан.")
        d = d[~out]
    zero = d["hours"] <= 0
    if zero.any():
        log.append(f"0 цагтай {int(zero.sum())} мөрийг хассан.")
        d = d[~zero]
    miss = d["category"].isna() | (d["category"].astype(str).str.strip() == "")
    if miss.any():
        log.append(f"Ангилал хоосон {int(miss.sum())} мөрийг 'Бусад' болгож нөхсөн.")
        d.loc[miss, "category"] = "Бусад"
    d["task"] = d["task"].astype(str).str.strip()
    if not log:
        log.append("Өгөгдөл цэвэр байна, засвар хийгдээгүй.")
    return d, log


# ---------------------------------------------------------------- 14. Регресс: ачааллын таамаглал
@dataclass
class Forecast:
    history: pd.DataFrame
    forecast: pd.DataFrame
    mae: float
    r2: float
    test_days: int


def _calendar_features(dates: pd.Series, t0: pd.Timestamp) -> pd.DataFrame:
    X = pd.DataFrame({"t": (dates - t0).dt.days})
    for wd in range(5):
        X[f"wd{wd}"] = (dates.dt.weekday == wd).astype(int)
    X["month_end"] = (dates.dt.day >= 25).astype(int)
    return X


def forecast_workload(df: pd.DataFrame, days_ahead=10, test_days=20) -> Forecast | None:
    """Өдөр бүрийн нийт ажлын цагийг хандлага, гараг, сарын эцэс гэсэн шинжээр шугаман регрессээр таамаглана."""
    daily = df.groupby("report_date")["hours"].sum().reset_index()
    daily = daily[daily["report_date"].dt.weekday < 5]
    if len(daily) < test_days + 20:
        return None
    t0 = daily["report_date"].min()
    X, y = _calendar_features(daily["report_date"], t0), daily["hours"]
    # Цаг хугацааны дарааллаар хуваана: сүүлийн test_days өдөр нь шалгах өгөгдөл
    model = LinearRegression().fit(X[:-test_days], y[:-test_days])
    pred_test = model.predict(X[-test_days:])
    mae, r2 = mean_absolute_error(y[-test_days:], pred_test), r2_score(y[-test_days:], pred_test)
    model.fit(X, y)  # бүх өгөгдлөөр дахин сургана
    future, d = [], daily["report_date"].max()
    while len(future) < days_ahead:
        d += timedelta(days=1)
        if d.weekday() < 5:
            future.append(d)
    future = pd.Series(pd.to_datetime(future))
    fc = pd.DataFrame({"report_date": future, "hours": model.predict(_calendar_features(future, t0))})
    daily["fitted"] = model.predict(X)
    return Forecast(daily, fc, float(mae), float(r2), test_days)


# ---------------------------------------------------------------- 15. Ангилал: хоцролтын эрсдэл
CAT_FEATURES = ["category", "department"]
NUM_FEATURES = ["hours", "lead_days", "has_deadline", "weekday", "emp_load_7d", "emp_delay_rate"]


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Ажил бүртгэх үед мэдэгдэж байгаа мэдээллээс л шинж чанар үүсгэнэ (ирээдүйн мэдээлэл ашиглахгүй)."""
    d = df.sort_values("report_date").copy()
    d["category"] = d["category"].fillna("Бусад")
    d["department"] = d["department"].fillna("-")
    d["has_deadline"] = d["deadline"].notna().astype(int)
    d["lead_days"] = (d["deadline"] - d["report_date"]).dt.days.fillna(-1).clip(-1, 30)
    d["weekday"] = d["report_date"].dt.weekday
    d["is_delayed"] = (d["status"] == "Хоцорсон").astype(int)

    # Ажилтны өмнөх 7 хоногийн өдрийн дундаж цаг ба өмнөх хоцролтын хувь (зөвхөн өмнөх өдрүүдээс)
    per_day = d.groupby(["user_id", "report_date"]).agg(h=("hours", "sum"), n=("id", "count"), late=("is_delayed", "sum"))
    per_day = per_day.reset_index().sort_values(["user_id", "report_date"])
    g = per_day.groupby("user_id")
    per_day["emp_load_7d"] = g["h"].transform(lambda s: s.shift(1).rolling(5, min_periods=1).mean())
    cum_late = g["late"].transform(lambda s: s.shift(1).cumsum())
    cum_n = g["n"].transform(lambda s: s.shift(1).cumsum())
    per_day["emp_delay_rate"] = (cum_late / cum_n)
    d = d.merge(per_day[["user_id", "report_date", "emp_load_7d", "emp_delay_rate"]], on=["user_id", "report_date"], how="left")
    d["emp_load_7d"] = d["emp_load_7d"].fillna(8.0)
    d["emp_delay_rate"] = d["emp_delay_rate"].fillna(d["is_delayed"].mean())
    return d


def _preprocessor():
    return ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore"), CAT_FEATURES),
        ("num", StandardScaler(), NUM_FEATURES),
    ])


MODELS = {
    "Logistic Regression": lambda: LogisticRegression(max_iter=1000, class_weight="balanced"),
    "Decision Tree (гүн хязгааргүй)": lambda: DecisionTreeClassifier(random_state=0, class_weight="balanced"),
    "Decision Tree (гүн=4)": lambda: DecisionTreeClassifier(max_depth=4, random_state=0, class_weight="balanced"),
    "Random Forest": lambda: RandomForestClassifier(n_estimators=150, max_depth=8, random_state=0, class_weight="balanced", n_jobs=-1),
}


@dataclass
class DelayModelResult:
    table: pd.DataFrame
    best_name: str
    best: Pipeline
    confusion: np.ndarray
    depth_curve: pd.DataFrame
    importances: pd.DataFrame
    n_train: int
    n_test: int
    split_date: pd.Timestamp
    extra: dict = field(default_factory=dict)


def _time_split(feat: pd.DataFrame, test_frac=0.2):
    dates = np.sort(feat["report_date"].unique())
    split = dates[int(len(dates) * (1 - test_frac))]
    return feat[feat["report_date"] < split], feat[feat["report_date"] >= split], pd.Timestamp(split)


def train_delay_models(df: pd.DataFrame) -> DelayModelResult | None:
    feat = build_features(df)
    # "Хийгдэж байна" ажлын эцсийн үр дүн тодорхойгүй тул сургалтаас хасна
    feat = feat[feat["status"].isin(["Дууссан", "Хоцорсон"])]
    if len(feat) < 200 or feat["is_delayed"].nunique() < 2:
        return None
    train, test, split = _time_split(feat)
    Xtr, ytr = train[CAT_FEATURES + NUM_FEATURES], train["is_delayed"]
    Xte, yte = test[CAT_FEATURES + NUM_FEATURES], test["is_delayed"]

    rows, fitted = [], {}
    for name, make in MODELS.items():
        pipe = Pipeline([("prep", _preprocessor()), ("model", make())]).fit(Xtr, ytr)
        p_tr, p_te = pipe.predict(Xtr), pipe.predict(Xte)
        proba = pipe.predict_proba(Xte)[:, 1]
        rows.append({
            "Загвар": name,
            "Accuracy": accuracy_score(yte, p_te),
            "Precision": precision_score(yte, p_te, zero_division=0),
            "Recall": recall_score(yte, p_te),
            "F1 (test)": f1_score(yte, p_te),
            "F1 (train)": f1_score(ytr, p_tr),
            "ROC-AUC": roc_auc_score(yte, proba),
        })
        fitted[name] = pipe
    table = pd.DataFrame(rows)
    table["Overfitting (F1 train−test)"] = table["F1 (train)"] - table["F1 (test)"]
    best_name = table.sort_values("ROC-AUC", ascending=False).iloc[0]["Загвар"]
    best = fitted[best_name]

    # Модны гүнээс хамаарсан overfitting муруй
    curve = []
    for depth in [1, 2, 3, 4, 6, 8, 10, 14, 18, None]:
        pipe = Pipeline([("prep", _preprocessor()),
                         ("model", DecisionTreeClassifier(max_depth=depth, random_state=0, class_weight="balanced"))]).fit(Xtr, ytr)
        curve.append({"depth": depth or 25, "label": str(depth or "∞"),
                      "train": f1_score(ytr, pipe.predict(Xtr)), "test": f1_score(yte, pipe.predict(Xte))})

    # Шинж чанарын ач холбогдол (Random Forest)
    rf = fitted["Random Forest"]
    names = rf.named_steps["prep"].get_feature_names_out()
    imp = pd.DataFrame({"feature": [_pretty(n) for n in names], "importance": rf.named_steps["model"].feature_importances_})
    imp = imp.groupby("feature", as_index=False)["importance"].sum().sort_values("importance", ascending=False).head(12)

    return DelayModelResult(table, best_name, best, confusion_matrix(yte, best.predict(Xte)), pd.DataFrame(curve), imp,
                            len(train), len(test), split, {"base_rate": float(ytr.mean())})


FEATURE_LABELS = {
    "hours": "Төлөвлөсөн цаг", "lead_days": "Хугацаа хүртэлх өдөр", "has_deadline": "Хугацаатай эсэх",
    "weekday": "Гараг", "emp_load_7d": "Ажилтны сүүлийн ачаалал", "emp_delay_rate": "Ажилтны өмнөх хоцролт",
}


def _pretty(n: str) -> str:
    kind, _, rest = n.partition("__")
    if kind == "num":
        return FEATURE_LABELS.get(rest, rest)
    col, _, val = rest.partition("_")
    return ("Ангилал: " if col == "category" else "Хэлтэс: ") + val


def predict_risk(model: Pipeline, history: pd.DataFrame, user_id: int, department: str, tasks: pd.DataFrame,
                 report_date) -> np.ndarray:
    """Шинэ ажлуудын хоцрох магадлал (0–1)."""
    feat = build_features(history[history["user_id"] == user_id]) if not history.empty else pd.DataFrame()
    recent = feat[feat["report_date"] >= feat["report_date"].max() - pd.Timedelta(days=7)] if not feat.empty else feat
    load = recent.groupby("report_date")["hours"].sum().mean() if not recent.empty else 8.0
    rate = feat["is_delayed"].mean() if not feat.empty else 0.15
    rd = pd.Timestamp(report_date)
    X = pd.DataFrame({
        "category": tasks["category"].fillna("Бусад").values,
        "department": department or "-",
        "hours": tasks["hours"].fillna(1).astype(float).values,
        "lead_days": [((pd.Timestamp(x) - rd).days if pd.notna(x) else -1) for x in tasks["deadline"]],
        "has_deadline": [int(pd.notna(x)) for x in tasks["deadline"]],
        "weekday": rd.weekday(),
        "emp_load_7d": load,
        "emp_delay_rate": rate,
    })
    return model.predict_proba(X)[:, 1]


# ---------------------------------------------------------------- 16. Хяналтгүй сургалт
def employee_profiles(df: pd.DataFrame) -> pd.DataFrame:
    d = df.assign(is_delayed=(df["status"] == "Хоцорсон"),
                  has_issue=df["issues"].fillna("").str.strip().ne(""),
                  meeting=df["category"].isin(["Уулзалт", "Харилцагч"]))
    g = d.groupby(["employee", "department"], dropna=False)
    prof = pd.DataFrame({
        "Өдрийн дундаж цаг": g.apply(lambda x: x["hours"].sum() / x["report_date"].nunique(), include_groups=False),
        "Хоцролтын хувь": g["is_delayed"].mean() * 100,
        "Асуудал дурдсан хувь": g["has_issue"].mean() * 100,
        "Уулзалт/харилцагчийн хувь": g["meeting"].mean() * 100,
        "Өдөрт ажлын тоо": g.apply(lambda x: len(x) / x["report_date"].nunique(), include_groups=False),
    })
    return prof.reset_index()


def cluster_employees(prof: pd.DataFrame, k=3):
    cols = [c for c in prof.columns if c not in ("employee", "department")]
    X = StandardScaler().fit_transform(prof[cols])
    km = KMeans(n_clusters=k, n_init=10, random_state=0).fit(X)
    out = prof.copy()
    out["cluster"] = km.labels_
    xy = PCA(n_components=2, random_state=0).fit_transform(X)
    out["pc1"], out["pc2"] = xy[:, 0], xy[:, 1]
    sil = silhouette_score(X, km.labels_) if k > 1 and len(prof) > k else float("nan")
    centers = out.groupby("cluster")[cols].mean()
    # Бүлэг бүрд утга учиртай нэр өгөх: хамгийн их хоцролттой -> эрсдэлтэй,
    # үлдсэнээс уулзалт их -> харилцаа голлосон, бусад -> тогтвортой
    remaining = list(centers.index)
    names = {}
    risky = centers.loc[remaining, "Хоцролтын хувь"].idxmax()
    names[risky] = "Хэт ачаалалтай, эрсдэлтэй"
    remaining.remove(risky)
    if len(remaining) > 1:
        social = centers.loc[remaining, "Уулзалт/харилцагчийн хувь"].idxmax()
        names[social] = "Харилцаа, уулзалт голлосон"
        remaining.remove(social)
    for i, c in enumerate(remaining):
        names[c] = "Тогтвортой гүйцэтгэлтэй" if i == 0 else f"Бүлэг {c + 1}"
    out["Бүлэг"] = out["cluster"].map(names)
    return out, centers.rename(index=names), float(sil)
