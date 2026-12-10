"""Excel/CSV файлаас тайлан импортлох."""
import io

import pandas as pd

import db

# Excel-ийн баганын нэр -> дотоод нэр
COLUMN_MAP = {
    "Огноо": "report_date",
    "Ажилтан": "employee",
    "Ажил": "task",
    "Тайлбар": "description",
    "Ангилал": "category",
    "Цаг": "hours",
    "Төлөв": "status",
    "Гүйцэтгэл %": "progress",
    "Дуусах хугацаа": "deadline",
    "Асуудал": "issues",
}
REQUIRED = ["report_date", "employee", "task", "hours", "status"]


def template_bytes() -> bytes:
    sample = pd.DataFrame(
        [
            ["2026-12-10", "bat", "Сарын борлуулалтын тайлан", "Нэгтгэл хийсэн", "Тайлан бичих", 3, "Дууссан", 100, "2026-12-10", ""],
            ["2026-12-10", "Сараа Дорж", "Харилцагчтай уулзалт", "ABC ХХК", "Харилцагч", 2, "Хийгдэж байна", 50, "2026-12-12", "Гэрээний төсөл хоцорсон"],
        ],
        columns=list(COLUMN_MAP.keys()),
    )
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        sample.to_excel(w, index=False, sheet_name="Тайлан")
        pd.DataFrame(
            {
                "Багана": list(COLUMN_MAP.keys()),
                "Тайлбар": [
                    "ОООО-СС-ӨӨ (заавал)", "Нэвтрэх нэр эсвэл бүтэн нэр (заавал)", "Ажлын нэр (заавал)",
                    "Дэлгэрэнгүй", ", ".join(db.CATEGORIES), "Зарцуулсан цаг (заавал)",
                    ", ".join(db.STATUSES) + " (заавал)", "0-100", "ОООО-СС-ӨӨ", "Тулгарсан асуудал",
                ],
            }
        ).to_excel(w, index=False, sheet_name="Заавар")
    return buf.getvalue()


def parse_file(uploaded) -> pd.DataFrame:
    name = uploaded.name.lower()
    df = pd.read_csv(uploaded) if name.endswith(".csv") else pd.read_excel(uploaded, sheet_name=0)
    df = df.rename(columns={c: COLUMN_MAP.get(str(c).strip(), str(c).strip()) for c in df.columns})
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        inv = {v: k for k, v in COLUMN_MAP.items()}
        raise ValueError("Дутуу багана: " + ", ".join(inv[m] for m in missing))
    return df.dropna(how="all")


def validate(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Мөр бүрийг шалгаж, хадгалахад бэлэн мөрүүд болон алдааны жагсаалт буцаана."""
    errors, good = [], []
    with db.get_conn() as conn:
        for i, r in df.iterrows():
            row_no = i + 2  # Excel дээрх мөрийн дугаар
            uid = db.find_user_id(conn, r["employee"]) if pd.notna(r["employee"]) else None
            date = pd.to_datetime(r["report_date"], errors="coerce")
            hours = pd.to_numeric(r["hours"], errors="coerce")
            status = str(r["status"]).strip()
            problems = []
            if uid is None:
                problems.append(f"ажилтан '{r['employee']}' олдсонгүй")
            if pd.isna(date):
                problems.append("огноо буруу")
            if pd.isna(hours) or hours < 0 or hours > 24:
                problems.append("цаг буруу")
            if status not in db.STATUSES:
                problems.append(f"төлөв '{status}' буруу")
            if pd.isna(r["task"]) or not str(r["task"]).strip():
                problems.append("ажлын нэр хоосон")
            if problems:
                errors.append(f"Мөр {row_no}: " + "; ".join(problems))
                continue
            deadline = pd.to_datetime(r.get("deadline"), errors="coerce")
            progress = pd.to_numeric(r.get("progress"), errors="coerce")
            good.append(
                dict(
                    user_id=uid,
                    report_date=date.date().isoformat(),
                    task=str(r["task"]).strip(),
                    description=_s(r.get("description")),
                    category=_s(r.get("category")) or "Бусад",
                    hours=float(hours),
                    status=status,
                    progress=int(progress) if pd.notna(progress) else (100 if status == "Дууссан" else 0),
                    deadline=deadline.date().isoformat() if pd.notna(deadline) else None,
                    issues=_s(r.get("issues")),
                )
            )
    return pd.DataFrame(good), errors


def _s(v):
    return None if v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() == "" else str(v).strip()


def save(valid: pd.DataFrame) -> int:
    n = 0
    for uid, grp in valid.groupby("user_id"):
        n += db.add_reports(int(uid), grp.drop(columns="user_id").to_dict("records"), source="excel")
    return n
