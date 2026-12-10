"""Мэдээллийн сантай ажиллах функцууд (SQLAlchemy).

- Локал: SQLite файл (data/smart_report.db) — тохиргоо шаардлагагүй.
- Онлайн/жинхэнэ хэрэглээ: DATABASE_URL (PostgreSQL, жишээ нь Neon/Supabase) тохируулбал түүнийг ашиглана.
  DATABASE_URL-ийг орчны хувьсагч эсвэл Streamlit secrets-ээс уншина.
"""
import hashlib
import os
import secrets
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import (
    CheckConstraint, Column, Float, ForeignKey, Integer, MetaData, String, Table, Text, create_engine, event,
    func, select, text,
)
from sqlalchemy.exc import IntegrityError  # noqa: F401 - views-д ашиглана

DB_PATH = Path(os.environ.get("SMART_REPORT_DB", Path(__file__).parent / "data" / "smart_report.db"))

ROLES = {"admin": "Админ", "manager": "Менежер", "employee": "Ажилтан"}
STATUSES = ["Дууссан", "Хийгдэж байна", "Хоцорсон", "Эхлээгүй"]
CATEGORIES = ["Үндсэн ажил", "Уулзалт", "Тайлан бичих", "Харилцагч", "Сургалт", "Бусад"]


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


metadata = MetaData()
departments = Table("departments", metadata,
                    Column("id", Integer, primary_key=True, autoincrement=True),
                    Column("name", String(200), unique=True, nullable=False))
users = Table("users", metadata,
              Column("id", Integer, primary_key=True, autoincrement=True),
              Column("username", String(100), unique=True, nullable=False),
              Column("full_name", String(200), nullable=False),
              Column("role", String(20), nullable=False),
              Column("department_id", Integer, ForeignKey("departments.id")),
              Column("position", String(200)),
              Column("password_hash", String(200), nullable=False),
              Column("salt", String(100), nullable=False),
              Column("active", Integer, nullable=False, default=1),
              Column("created_at", String(30), nullable=False, default=_now),
              CheckConstraint("role IN ('admin','manager','employee')", name="ck_users_role"))
reports = Table("reports", metadata,
                Column("id", Integer, primary_key=True, autoincrement=True),
                Column("user_id", Integer, ForeignKey("users.id"), nullable=False, index=True),
                Column("report_date", String(10), nullable=False, index=True),
                Column("task", Text, nullable=False),
                Column("description", Text),
                Column("category", String(100)),
                Column("hours", Float, nullable=False, default=0),
                Column("status", String(50), nullable=False),
                Column("progress", Integer, nullable=False, default=0),
                Column("deadline", String(10)),
                Column("issues", Text),
                Column("source", String(20), nullable=False, default="form"),
                Column("created_at", String(30), nullable=False, default=_now))
ai_summaries = Table("ai_summaries", metadata,
                     Column("id", Integer, primary_key=True, autoincrement=True),
                     Column("period_type", String(20), nullable=False),
                     Column("start_date", String(10), nullable=False),
                     Column("end_date", String(10), nullable=False),
                     Column("scope", String(200), nullable=False),
                     Column("content", Text, nullable=False),
                     Column("engine", String(100), nullable=False),
                     Column("created_by", Integer, ForeignKey("users.id")),
                     Column("created_at", String(30), nullable=False, default=_now))
agent_messages = Table("agent_messages", metadata,
                       Column("id", Integer, primary_key=True, autoincrement=True),
                       Column("user_id", Integer, ForeignKey("users.id"), nullable=False),
                       Column("role", String(20), nullable=False),
                       Column("content", Text, nullable=False),
                       Column("tools_used", Text),
                       Column("created_at", String(30), nullable=False, default=_now))
agent_memory = Table("agent_memory", metadata,
                     Column("id", Integer, primary_key=True, autoincrement=True),
                     Column("user_id", Integer, ForeignKey("users.id"), nullable=False),
                     Column("note", Text, nullable=False),
                     Column("created_at", String(30), nullable=False, default=_now))


# ---------- Холболт ----------
def database_url() -> str | None:
    url = os.environ.get("DATABASE_URL")
    if not url:
        try:
            import streamlit as st
            url = st.secrets.get("DATABASE_URL")
        except Exception:  # noqa: BLE001 - secrets байхгүй
            url = None
    if url and url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url and url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url or None


_engine = None
_engine_lock = threading.Lock()


def get_engine():
    global _engine
    with _engine_lock:
        if _engine is None:
            url = database_url()
            if url:
                _engine = create_engine(url, pool_pre_ping=True, pool_size=3, max_overflow=2, pool_recycle=300)
            else:
                DB_PATH.parent.mkdir(parents=True, exist_ok=True)
                _engine = create_engine(f"sqlite:///{DB_PATH}",
                                        connect_args={"timeout": 30, "check_same_thread": False})

                @event.listens_for(_engine, "connect")
                def _fk(dbapi_conn, _):
                    dbapi_conn.execute("PRAGMA foreign_keys = ON")
        return _engine


def is_postgres() -> bool:
    return get_engine().dialect.name == "postgresql"


@contextmanager
def get_conn():
    """Транзакцтай холболт (амжилттай бол commit, алдаа гарвал rollback)."""
    with get_engine().begin() as conn:
        yield conn


def init_db():
    metadata.create_all(get_engine())


def reset_db():
    """Бүх хүснэгтийг устгаад дахин үүсгэнэ (жишээ өгөгдөлд)."""
    eng = get_engine()
    metadata.drop_all(eng)
    metadata.create_all(eng)


# ---------- Нууц үг ----------
def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()
    return digest, salt


def authenticate(username: str, password: str):
    with get_conn() as conn:
        row = conn.execute(
            text("""SELECT u.*, d.name AS department FROM users u
                    LEFT JOIN departments d ON d.id = u.department_id
                    WHERE u.username = :u AND u.active = 1"""),
            {"u": username.strip()},
        ).mappings().fetchone()
    if not row:
        return None
    digest, _ = hash_password(password, row["salt"])
    if secrets.compare_digest(digest, row["password_hash"]):
        return dict(row)
    return None


def change_password(user_id: int, old: str, new: str) -> bool:
    with get_conn() as conn:
        row = conn.execute(select(users.c.salt, users.c.password_hash).where(users.c.id == user_id)).mappings().fetchone()
        if not row or not secrets.compare_digest(hash_password(old, row["salt"])[0], row["password_hash"]):
            return False
        digest, salt = hash_password(new)
        conn.execute(users.update().where(users.c.id == user_id).values(password_hash=digest, salt=salt))
    return True


# ---------- Хэлтэс ----------
def get_or_create_department(conn, name: str) -> int | None:
    if not name:
        return None
    dep_id = conn.execute(select(departments.c.id).where(departments.c.name == name)).scalar()
    if dep_id:
        return dep_id
    return conn.execute(departments.insert().values(name=name).returning(departments.c.id)).scalar()


def list_departments() -> list[str]:
    with get_conn() as conn:
        return list(conn.execute(select(departments.c.name).order_by(departments.c.name)).scalars())


# ---------- Хэрэглэгч ----------
def create_user(username, full_name, password, role="employee", department=None, position=None):
    digest, salt = hash_password(password)
    with get_conn() as conn:
        dep_id = get_or_create_department(conn, department)
        return conn.execute(users.insert().values(
            username=username.strip(), full_name=full_name.strip(), role=role, department_id=dep_id,
            position=position, password_hash=digest, salt=salt).returning(users.c.id)).scalar()


def update_user(user_id, full_name, role, department, position, active, password=None):
    with get_conn() as conn:
        dep_id = get_or_create_department(conn, department)
        values = dict(full_name=full_name, role=role, department_id=dep_id, position=position, active=int(active))
        if password:
            values["password_hash"], values["salt"] = hash_password(password)
        conn.execute(users.update().where(users.c.id == user_id).values(**values))


def list_users(include_inactive=True) -> pd.DataFrame:
    q = """SELECT u.id, u.username, u.full_name, u.role, d.name AS department, u.position, u.active
           FROM users u LEFT JOIN departments d ON d.id = u.department_id"""
    if not include_inactive:
        q += " WHERE u.active = 1"
    with get_conn() as conn:
        return pd.read_sql_query(text(q + " ORDER BY d.name, u.full_name"), conn)


def find_user_id(conn, name_or_username: str) -> int | None:
    """Нэвтрэх нэр эсвэл бүтэн нэрээр (том жижиг үсэг хамаарахгүй) хэрэглэгч хайх."""
    key = str(name_or_username).strip().lower()
    for uid, uname, fname in conn.execute(select(users.c.id, users.c.username, users.c.full_name)):
        if key in (uname.lower(), fname.lower()):
            return uid
    return None


def user_count() -> int:
    with get_conn() as conn:
        return conn.execute(select(func.count()).select_from(users)).scalar()


# ---------- Тайлан ----------
REPORT_COLS = ["report_date", "task", "description", "category", "hours", "status", "progress", "deadline", "issues"]


def add_reports(user_id: int, rows: list[dict], source="form") -> int:
    if not rows:
        return 0
    payload = [{"user_id": user_id, "source": source, "created_at": _now(), **{c: r.get(c) for c in REPORT_COLS}}
               for r in rows]
    with get_conn() as conn:
        conn.execute(reports.insert(), payload)
    return len(rows)


def delete_report(report_id: int, user_id: int | None = None):
    q = reports.delete().where(reports.c.id == report_id)
    if user_id is not None:
        q = q.where(reports.c.user_id == user_id)
    with get_conn() as conn:
        conn.execute(q)


def last_report_date() -> str | None:
    with get_conn() as conn:
        return conn.execute(select(func.max(reports.c.report_date))).scalar()


def load_reports(start=None, end=None, user_id=None, department=None) -> pd.DataFrame:
    q = """SELECT r.id, r.report_date, r.task, r.description, r.category, r.hours, r.status,
                  r.progress, r.deadline, r.issues, r.source, r.created_at,
                  u.id AS user_id, u.full_name AS employee, u.position, d.name AS department
           FROM reports r JOIN users u ON u.id = r.user_id
           LEFT JOIN departments d ON d.id = u.department_id WHERE 1=1"""
    params = {}
    if start:
        q += " AND r.report_date >= :start"
        params["start"] = str(start)
    if end:
        q += " AND r.report_date <= :end"
        params["end"] = str(end)
    if user_id:
        q += " AND r.user_id = :uid"
        params["uid"] = int(user_id)
    if department:
        q += " AND d.name = :dep"
        params["dep"] = department
    q += " ORDER BY r.report_date DESC, u.full_name"
    with get_conn() as conn:
        df = pd.read_sql_query(text(q), conn, params=params)
    if not df.empty:
        df["report_date"] = pd.to_datetime(df["report_date"])
        df["deadline"] = pd.to_datetime(df["deadline"], errors="coerce")
        df["hours"] = df["hours"].astype(float)
    return df


# ---------- AI дүгнэлт ----------
def save_summary(period_type, start, end, scope, content, engine, created_by):
    with get_conn() as conn:
        conn.execute(ai_summaries.insert().values(
            period_type=period_type, start_date=str(start), end_date=str(end), scope=scope,
            content=content, engine=engine, created_by=created_by))


def list_summaries(limit=20) -> pd.DataFrame:
    with get_conn() as conn:
        return pd.read_sql_query(
            text("""SELECT s.*, u.full_name AS author FROM ai_summaries s
                    LEFT JOIN users u ON u.id = s.created_by ORDER BY s.id DESC LIMIT :n"""),
            conn, params={"n": int(limit)})


# ---------- AI агентын санах ой (10-р хичээл) ----------
def add_agent_message(user_id, role, content, tools_used=None):
    with get_conn() as conn:
        conn.execute(agent_messages.insert().values(user_id=user_id, role=role, content=content, tools_used=tools_used))


def agent_history(user_id, limit=20) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            select(agent_messages.c.role, agent_messages.c.content, agent_messages.c.tools_used, agent_messages.c.created_at)
            .where(agent_messages.c.user_id == user_id).order_by(agent_messages.c.id.desc()).limit(limit)
        ).mappings().all()
    return [dict(r) for r in reversed(rows)]


def clear_agent_history(user_id):
    with get_conn() as conn:
        conn.execute(agent_messages.delete().where(agent_messages.c.user_id == user_id))


def add_memory(user_id, note):
    with get_conn() as conn:
        conn.execute(agent_memory.insert().values(user_id=user_id, note=note))


def list_memories(user_id) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(select(agent_memory.c.id, agent_memory.c.note, agent_memory.c.created_at)
                            .where(agent_memory.c.user_id == user_id).order_by(agent_memory.c.id)).mappings().all()
    return [dict(r) for r in rows]


def delete_memory(user_id, memory_id):
    with get_conn() as conn:
        conn.execute(agent_memory.delete().where((agent_memory.c.id == memory_id) & (agent_memory.c.user_id == user_id)))


def update_report_status(report_id: int, user_id: int, status: str, progress: int | None = None):
    values = {"status": status}
    if progress is not None:
        values["progress"] = progress
    with get_conn() as conn:
        conn.execute(reports.update().where((reports.c.id == report_id) & (reports.c.user_id == user_id)).values(**values))
