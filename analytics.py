"""Тайлангийн өгөгдөлд дүн шинжилгээ хийх (Pandas)."""
from datetime import date, timedelta

import pandas as pd

PERIODS = {"day": "Өдөр", "week": "Долоо хоног", "month": "Сар", "quarter": "Улирал"}
PERIOD_TITLES = {"day": "Өдрийн", "week": "Долоо хоногийн", "month": "Сарын", "quarter": "Улирлын"}
STANDARD_DAY_HOURS = 8  # Нэг өдрийн хэвийн ажлын цаг (таамаглал)


def period_range(period: str, ref: date) -> tuple[date, date]:
    """Сонгосон огноо агуулсан өдөр/долоо хоног/сар/улирлын эхлэл, төгсгөл."""
    if period == "day":
        return ref, ref
    if period == "week":
        start = ref - timedelta(days=ref.weekday())
        return start, start + timedelta(days=6)
    if period == "month":
        start = ref.replace(day=1)
        nxt = (start + timedelta(days=32)).replace(day=1)
        return start, nxt - timedelta(days=1)
    if period == "quarter":
        q_month = 3 * ((ref.month - 1) // 3) + 1
        start = ref.replace(month=q_month, day=1)
        nxt = (start + timedelta(days=95)).replace(day=1)
        return start, nxt - timedelta(days=1)
    raise ValueError(period)


def previous_range(period: str, start: date) -> tuple[date, date]:
    return period_range(period, start - timedelta(days=1))


def compare_ranges(period: str, ref: date, today: date | None = None):
    """Одоогийн үе (өнөөдрөөр тасалсан) болон өмнөх үеийн ижил урттай хэсэг.
    Жишээ нь 12-р сарын 10 бол 12/01–12/10-ыг 11/01–11/10-тай харьцуулна."""
    today = today or date.today()
    start, end = period_range(period, ref)
    end = min(end, max(today, start))
    pstart, pend = previous_range(period, start)
    pend = min(pend, pstart + (end - start))
    return start, end, pstart, pend


def mark_delays(df: pd.DataFrame) -> pd.DataFrame:
    """Хоцролт: төлөв нь 'Хоцорсон', эсвэл дуусах хугацаа өнгөрсөн ч дуусаагүй."""
    if df.empty:
        return df.assign(is_delayed=pd.Series(dtype=bool))
    overdue = df["deadline"].notna() & (df["deadline"] < df["report_date"]) & (df["status"] != "Дууссан")
    return df.assign(is_delayed=(df["status"] == "Хоцорсон") | overdue)


def kpis(df: pd.DataFrame) -> dict:
    if df.empty:
        return dict(reports=0, employees=0, hours=0.0, done_rate=0.0, delayed=0, avg_hours=0.0, issues=0)
    df = mark_delays(df)
    person_days = df.groupby(["user_id", "report_date"]).ngroups
    return dict(
        reports=len(df),
        employees=df["user_id"].nunique(),
        hours=float(df["hours"].sum()),
        done_rate=float((df["status"] == "Дууссан").mean() * 100),
        delayed=int(df["is_delayed"].sum()),
        avg_hours=float(df["hours"].sum() / person_days) if person_days else 0.0,
        issues=int(df["issues"].fillna("").str.strip().ne("").sum()),
    )


def workload(df: pd.DataFrame) -> pd.DataFrame:
    """Ажилтан бүрийн ачаалал: нийт цаг, өдрийн дундаж, ачааллын түвшин."""
    if df.empty:
        return pd.DataFrame()
    df = mark_delays(df)
    g = df.groupby(["employee", "department"], dropna=False).agg(
        tasks=("id", "count"),
        hours=("hours", "sum"),
        days=("report_date", "nunique"),
        done=("status", lambda s: (s == "Дууссан").sum()),
        delayed=("is_delayed", "sum"),
    )
    g["avg_daily_hours"] = (g["hours"] / g["days"]).round(1)
    g["done_rate"] = (g["done"] / g["tasks"] * 100).round(0)
    g["load_level"] = pd.cut(
        g["avg_daily_hours"],
        bins=[-1, STANDARD_DAY_HOURS * 0.75, STANDARD_DAY_HOURS * 1.1, 100],
        labels=["Сул", "Хэвийн", "Хэт ачаалалтай"],
    )
    return g.reset_index().sort_values("hours", ascending=False)


def daily_trend(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    df = mark_delays(df)
    return (
        df.groupby("report_date")
        .agg(hours=("hours", "sum"), tasks=("id", "count"),
             done=("status", lambda s: (s == "Дууссан").sum()), delayed=("is_delayed", "sum"))
        .assign(done_rate=lambda x: (x["done"] / x["tasks"] * 100).round(1))
        .reset_index()
    )


def productivity_change(cur: pd.DataFrame, prev: pd.DataFrame) -> pd.DataFrame:
    """Ажилтан бүрийн гүйцэтгэлийн өөрчлөлт өмнөх үетэй харьцуулахад."""
    def per_emp(d):
        if d.empty:
            return pd.DataFrame(columns=["employee", "done_rate", "hours"]).set_index("employee")
        return d.groupby("employee").agg(
            done_rate=("status", lambda s: (s == "Дууссан").mean() * 100), hours=("hours", "sum")
        )

    c, p = per_emp(cur), per_emp(prev)
    out = c.join(p, lsuffix="_now", rsuffix="_prev", how="outer").fillna(0)
    out["done_rate_change"] = (out["done_rate_now"] - out["done_rate_prev"]).round(1)
    out["hours_change"] = (out["hours_now"] - out["hours_prev"]).round(1)
    return out.reset_index().sort_values("done_rate_change")


def build_facts(df: pd.DataFrame, prev: pd.DataFrame, period_label: str, start, end) -> dict:
    """AI-д болон автомат дүгнэлтэд өгөх нэгтгэсэн баримтууд."""
    k, kp = kpis(df), kpis(prev)
    wl = workload(df)
    d = mark_delays(df) if not df.empty else df
    delayed_items = (
        d[d["is_delayed"]][["employee", "task", "report_date", "deadline", "issues"]].head(15)
        if not df.empty else pd.DataFrame()
    )
    issues = (
        df[df["issues"].fillna("").str.strip() != ""][["employee", "issues"]].head(20)
        if not df.empty else pd.DataFrame()
    )
    return dict(
        period_label=period_label, start=str(start), end=str(end), kpi=k, kpi_prev=kp,
        workload=wl, delayed_items=delayed_items, issues=issues,
        change=productivity_change(df, prev),
    )
