"""Excel/CSV файлаас тайлан импортлох."""
import io
import re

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


# ---------------------------------------------------------------- Ажилтнуудыг бөөнөөр нэмэх
USER_COLUMNS = {"Нэвтрэх нэр": "username", "Бүтэн нэр": "full_name", "Хэлтэс": "department",
                "Албан тушаал": "position", "Эрх": "role", "Нууц үг": "password"}
ROLE_BY_LABEL = {v: k for k, v in db.ROLES.items()} | {k: k for k in db.ROLES}


def users_template_bytes() -> bytes:
    sample = pd.DataFrame([
        ["bold", "Болд Дорж", "Борлуулалт", "Борлуулалтын менежер", "Менежер", ""],
        ["saraa", "Сараа Бат", "Борлуулалт", "Борлуулагч", "Ажилтан", ""],
    ], columns=list(USER_COLUMNS))
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        sample.to_excel(w, index=False, sheet_name="Ажилтнууд")
        pd.DataFrame({"Багана": list(USER_COLUMNS), "Тайлбар": [
            "Латин үсэг, давхцахгүй (заавал)", "Заавал", "Заавал", "", "Ажилтан / Менежер / Админ (хоосон бол Ажилтан)",
            "Хоосон бол систем 8 тэмдэгтийн нууц үг үүсгэнэ"]}).to_excel(w, index=False, sheet_name="Заавар")
    return buf.getvalue()


def parse_users(uploaded) -> tuple[pd.DataFrame, list[str]]:
    import secrets as _secrets
    name = uploaded.name.lower()
    df = pd.read_csv(uploaded) if name.endswith(".csv") else pd.read_excel(uploaded, sheet_name=0, dtype=str)
    df = df.rename(columns={c: USER_COLUMNS.get(str(c).strip(), str(c).strip()) for c in df.columns}).dropna(how="all")
    missing = [k for k, v in USER_COLUMNS.items() if v in ("username", "full_name", "department") and v not in df.columns]
    if missing:
        raise ValueError("Дутуу багана: " + ", ".join(missing))
    existing = set(db.list_users()["username"].str.lower())
    seen, good, errors = set(), [], []
    for i, r in df.iterrows():
        row_no = i + 2
        username = _s(r.get("username"))
        full_name, department = _s(r.get("full_name")), _s(r.get("department"))
        role = ROLE_BY_LABEL.get(_s(r.get("role")) or "Ажилтан")
        problems = []
        if not username or not re.fullmatch(r"[A-Za-z0-9_.\-]{2,50}", username):
            problems.append("нэвтрэх нэр хоосон эсвэл латин биш")
        elif username.lower() in existing or username.lower() in seen:
            problems.append(f"'{username}' нэр давхцаж байна")
        if not full_name:
            problems.append("бүтэн нэр хоосон")
        if not department:
            problems.append("хэлтэс хоосон")
        if role is None:
            problems.append(f"эрх '{r.get('role')}' буруу")
        if problems:
            errors.append(f"Мөр {row_no}: " + "; ".join(problems))
            continue
        seen.add(username.lower())
        good.append(dict(username=username, full_name=full_name, department=department,
                         position=_s(r.get("position")), role=role,
                         password=_s(r.get("password")) or _secrets.token_urlsafe(6)))
    return pd.DataFrame(good), errors


def create_users(valid: pd.DataFrame) -> int:
    for r in valid.itertuples():
        db.create_user(r.username, r.full_name, r.password, r.role, r.department, r.position)
    return len(valid)
