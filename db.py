"""SQLite мэдээллийн сантай ажиллах функцууд."""
import hashlib
import os
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import pandas as pd

DB_PATH = Path(os.environ.get("SMART_REPORT_DB", Path(__file__).parent / "data" / "smart_report.db"))

ROLES = {"admin": "Админ", "manager": "Менежер", "employee": "Ажилтан"}
STATUSES = ["Дууссан", "Хийгдэж байна", "Хоцорсон", "Эхлээгүй"]
CATEGORIES = ["Үндсэн ажил", "Уулзалт", "Тайлан бичих", "Харилцагч", "Сургалт", "Бусад"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin','manager','employee')),
    department_id INTEGER REFERENCES departments(id),
    position TEXT,
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    report_date TEXT NOT NULL,
    task TEXT NOT NULL,
    description TEXT,
    category TEXT,
    hours REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    progress INTEGER NOT NULL DEFAULT 0,
    deadline TEXT,
    issues TEXT,
    source TEXT NOT NULL DEFAULT 'form',
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_reports_date ON reports(report_date);
CREATE INDEX IF NOT EXISTS idx_reports_user ON reports(user_id);
CREATE TABLE IF NOT EXISTS ai_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period_type TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    scope TEXT NOT NULL,
    content TEXT NOT NULL,
    engine TEXT NOT NULL,
    created_by INTEGER REFERENCES users(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS agent_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    tools_used TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS agent_memory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    note TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
"""


@contextmanager
def get_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_conn() as conn:
        conn.executescript(SCHEMA)


def reset_db():
    """Бүх өгөгдлийг устгана (файлыг устгахгүй — нээлттэй байгаа холболтуудад саад болохгүй)."""
    init_db()
    with get_conn() as conn:
        for t in ["agent_messages", "agent_memory", "ai_summaries", "reports", "users", "departments"]:
            conn.execute(f"DELETE FROM {t}")
        conn.execute("DELETE FROM sqlite_sequence")


# ---------- Нууц үг ----------
def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()
    return digest, salt


def authenticate(username: str, password: str):
    with get_conn() as conn:
        row = conn.execute(
            """SELECT u.*, d.name AS department FROM users u
               LEFT JOIN departments d ON d.id = u.department_id
               WHERE u.username = ? AND u.active = 1""",
            (username.strip(),),
        ).fetchone()
    if not row:
        return None
    digest, _ = hash_password(password, row["salt"])
    if secrets.compare_digest(digest, row["password_hash"]):
        return dict(row)
    return None


# ---------- Хэлтэс ----------
def get_or_create_department(conn, name: str) -> int | None:
    if not name:
        return None
    row = conn.execute("SELECT id FROM departments WHERE name = ?", (name,)).fetchone()
    if row:
        return row["id"]
    return conn.execute("INSERT INTO departments(name) VALUES (?)", (name,)).lastrowid


def list_departments() -> list[str]:
    with get_conn() as conn:
        return [r["name"] for r in conn.execute("SELECT name FROM departments ORDER BY name")]


# ---------- Хэрэглэгч ----------
def create_user(username, full_name, password, role="employee", department=None, position=None):
    digest, salt = hash_password(password)
    with get_conn() as conn:
        dep_id = get_or_create_department(conn, department)
        return conn.execute(
            """INSERT INTO users(username, full_name, role, department_id, position, password_hash, salt)
               VALUES (?,?,?,?,?,?,?)""",
            (username.strip(), full_name.strip(), role, dep_id, position, digest, salt),
        ).lastrowid


def update_user(user_id, full_name, role, department, position, active, password=None):
    with get_conn() as conn:
        dep_id = get_or_create_department(conn, department)
        conn.execute(
            "UPDATE users SET full_name=?, role=?, department_id=?, position=?, active=? WHERE id=?",
            (full_name, role, dep_id, position, int(active), user_id),
        )
        if password:
            digest, salt = hash_password(password)
            conn.execute("UPDATE users SET password_hash=?, salt=? WHERE id=?", (digest, salt, user_id))


def list_users(include_inactive=True) -> pd.DataFrame:
    q = """SELECT u.id, u.username, u.full_name, u.role, d.name AS department, u.position, u.active
           FROM users u LEFT JOIN departments d ON d.id = u.department_id"""
    if not include_inactive:
        q += " WHERE u.active = 1"
    with get_conn() as conn:
        return pd.read_sql_query(q + " ORDER BY d.name, u.full_name", conn)


def find_user_id(conn, name_or_username: str) -> int | None:
    key = str(name_or_username).strip()
    row = conn.execute(
        "SELECT id FROM users WHERE username = ? OR full_name = ? COLLATE NOCASE", (key, key)
    ).fetchone()
    return row["id"] if row else None


def user_count() -> int:
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]


# ---------- Тайлан ----------
REPORT_COLS = ["report_date", "task", "description", "category", "hours", "status", "progress", "deadline", "issues"]


def add_reports(user_id: int, rows: list[dict], source="form") -> int:
    with get_conn() as conn:
        for r in rows:
            conn.execute(
                f"""INSERT INTO reports(user_id, {', '.join(REPORT_COLS)}, source)
                    VALUES (?, {', '.join('?' * len(REPORT_COLS))}, ?)""",
                (user_id, *[r.get(c) for c in REPORT_COLS], source),
            )
    return len(rows)


def delete_report(report_id: int, user_id: int | None = None):
    with get_conn() as conn:
        if user_id is None:
            conn.execute("DELETE FROM reports WHERE id = ?", (report_id,))
        else:
            conn.execute("DELETE FROM reports WHERE id = ? AND user_id = ?", (report_id, user_id))


def load_reports(start=None, end=None, user_id=None, department=None) -> pd.DataFrame:
    q = """SELECT r.id, r.report_date, r.task, r.description, r.category, r.hours, r.status,
                  r.progress, r.deadline, r.issues, r.source, r.created_at,
                  u.id AS user_id, u.full_name AS employee, u.position, d.name AS department
           FROM reports r JOIN users u ON u.id = r.user_id
           LEFT JOIN departments d ON d.id = u.department_id WHERE 1=1"""
    params = []
    if start:
        q += " AND r.report_date >= ?"
        params.append(str(start))
    if end:
        q += " AND r.report_date <= ?"
        params.append(str(end))
    if user_id:
        q += " AND r.user_id = ?"
        params.append(user_id)
    if department:
        q += " AND d.name = ?"
        params.append(department)
    q += " ORDER BY r.report_date DESC, u.full_name"
    with get_conn() as conn:
        df = pd.read_sql_query(q, conn, params=params)
    if not df.empty:
        df["report_date"] = pd.to_datetime(df["report_date"])
        df["deadline"] = pd.to_datetime(df["deadline"], errors="coerce")
    return df


# ---------- AI дүгнэлт ----------
def save_summary(period_type, start, end, scope, content, engine, created_by):
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO ai_summaries(period_type, start_date, end_date, scope, content, engine, created_by)
               VALUES (?,?,?,?,?,?,?)""",
            (period_type, str(start), str(end), scope, content, engine, created_by),
        )


def list_summaries(limit=20) -> pd.DataFrame:
    with get_conn() as conn:
        return pd.read_sql_query(
            """SELECT s.*, u.full_name AS author FROM ai_summaries s
               LEFT JOIN users u ON u.id = s.created_by ORDER BY s.id DESC LIMIT ?""",
            conn,
            params=[limit],
        )


# ---------- AI агентын санах ой (10-р хичээл) ----------
def add_agent_message(user_id, role, content, tools_used=None):
    with get_conn() as conn:
        conn.execute("INSERT INTO agent_messages(user_id, role, content, tools_used) VALUES (?,?,?,?)",
                     (user_id, role, content, tools_used))


def agent_history(user_id, limit=20) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT role, content, tools_used, created_at FROM agent_messages WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit)).fetchall()
    return [dict(r) for r in reversed(rows)]


def clear_agent_history(user_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM agent_messages WHERE user_id=?", (user_id,))


def add_memory(user_id, note):
    with get_conn() as conn:
        conn.execute("INSERT INTO agent_memory(user_id, note) VALUES (?,?)", (user_id, note))


def list_memories(user_id) -> list[dict]:
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT id, note, created_at FROM agent_memory WHERE user_id=? ORDER BY id", (user_id,))]


def delete_memory(user_id, memory_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM agent_memory WHERE id=? AND user_id=?", (memory_id, user_id))
