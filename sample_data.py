"""Жишээ хэрэглэгч, тайлангийн өгөгдөл үүсгэх.
Ажиллуулах: python sample_data.py   (өгөгдлийн санг шинээр үүсгэнэ)"""
import math
import random
import threading
from datetime import date, timedelta

import db

DEFAULT_PASSWORD = "1234"

USERS = [
    # username, бүтэн нэр, эрх, хэлтэс, албан тушаал
    ("admin", "Систем Админ", "admin", "Удирдлага", "Админ"),
    ("director", "Ганбат Батаа", "manager", "Удирдлага", "Гүйцэтгэх захирал"),
    ("hr_manager", "Оюун Сүх", "manager", "Хүний нөөц", "Хүний нөөцийн менежер"),
    ("hr1", "Номин Бат", "employee", "Хүний нөөц", "Мэргэжилтэн"),
    ("fin_manager", "Энхжаргал Дорж", "manager", "Санхүү", "Санхүүгийн менежер"),
    ("fin1", "Түвшин Гантулга", "employee", "Санхүү", "Нягтлан бодогч"),
    ("fin2", "Мөнхзул Баяр", "employee", "Санхүү", "Нягтлан бодогч"),
    ("sales_manager", "Болд Эрдэнэ", "manager", "Борлуулалт", "Борлуулалтын менежер"),
    ("bat", "Бат-Эрдэнэ Ганзориг", "employee", "Борлуулалт", "Борлуулагч"),
    ("saraa", "Сараа Дорж", "employee", "Борлуулалт", "Борлуулагч"),
    ("temuulen", "Тэмүүлэн Анар", "employee", "Борлуулалт", "Борлуулагч"),
    ("khulan", "Хулан Пүрэв", "employee", "Борлуулалт", "Борлуулагч"),
    ("it1", "Ариунболд Цэнд", "employee", "Мэдээллийн технологи", "Программист"),
    ("it2", "Золзаяа Төмөр", "employee", "Мэдээллийн технологи", "Систем админ"),
]

TASKS = {
    "Удирдлага": ["Стратегийн төлөвлөгөө хянах", "Хэлтсийн дарга нарын уулзалт", "Түншүүдтэй уулзалт", "Төсөв батлах"],
    "Хүний нөөц": ["Ажлын байрны зар байршуулах", "Ярилцлага хийх", "Цалингийн хүснэгт бэлтгэх", "Сургалт зохион байгуулах", "Ажилтны хувийн хэрэг шинэчлэх"],
    "Санхүү": ["Анхан шатны баримт бүртгэх", "Банкны тулгалт", "НӨАТ-ын тайлан", "Сарын санхүүгийн тайлан", "Төлбөрийн хүсэлт шалгах"],
    "Борлуулалт": ["Шинэ харилцагч руу залгах", "Үнийн санал бэлтгэх", "Харилцагчтай уулзалт", "Гэрээ байгуулах", "Борлуулалтын тайлан"],
    "Мэдээллийн технологи": ["Вэб сайт засвар", "Сервер шинэчлэл", "Хэрэглэгчийн дэмжлэг", "Тайлангийн систем хөгжүүлэх", "Сүлжээний асуудал шийдэх"],
}
CATEGORY_OF = {"уулзалт": "Уулзалт", "тайлан": "Тайлан бичих", "харилцагч": "Харилцагч", "сургалт": "Сургалт"}
ISSUES = [
    "Харилцагчаас хариу ирээгүй", "Мэдээлэл дутуу ирсэн", "Интернэт тасарсан",
    "Өөр яаралтай ажил орж ирсэн", "Баримт бичиг хоцорсон", "Програм хангамжийн алдаа",
]


def category_for(task: str) -> str:
    low = task.lower()
    for key, cat in CATEGORY_OF.items():
        if key in low:
            return cat
    return "Үндсэн ажил"


_LOCK = threading.Lock()


def generate_if_needed(max_age_days=3) -> bool:
    """Демо горим: өгөгдөл байхгүй эсвэл хуучирсан бол нэг л удаа үүсгэнэ.
    Streamlit олон хэрэглэгчийг нэг процесс дотор thread-ээр ажиллуулдаг тул lock ашиглана."""
    with _LOCK:
        db.init_db()
        with db.get_conn() as conn:
            users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            last = conn.execute("SELECT MAX(report_date) FROM reports").fetchone()[0]
        if users and last and date.fromisoformat(last) >= date.today() - timedelta(days=max_age_days):
            return False
        generate()
        return True


def generate(days=200, seed=42):
    random.seed(seed)
    db.reset_db()
    for u in USERS:
        db.create_user(u[0], u[1], DEFAULT_PASSWORD, role=u[2], department=u[3], position=u[4])

    users = db.list_users()
    today = date.today()
    # Хэв маяг: зарим ажилтан хэт ачаалалтай, зарим нь сүүлийн үед гүйцэтгэл буурсан
    overloaded = {"saraa", "fin1"}
    declining = {"temuulen"}
    total = 0
    for u in users.itertuples():
        if u.role == "admin":
            continue
        rows = []
        for offset in range(days, -1, -1):
            d = today - timedelta(days=offset)
            if d.weekday() >= 5 or random.random() < 0.06:  # амралтын өдөр, чөлөө
                continue
            recent = offset < 30
            target_hours = random.uniform(9, 11) if u.username in overloaded else random.uniform(6.5, 8.5)
            target_hours *= 0.9 + 0.2 * (days - offset) / days  # ачаалал аажмаар өсөх хандлага
            if d.day >= 25:  # сарын эцсийн ачаалал (тайлан, тооцоо)
                target_hours += 1.5 if u.department == "Санхүү" else 0.7
            n_tasks = random.randint(2, 4)
            weights = [random.uniform(0.5, 1.5) for _ in range(n_tasks)]
            for w in weights:
                task = random.choice(TASKS[u.department])
                category = category_for(task)
                hours = max(0.5, round(target_hours * w / sum(weights) * 2) / 2)
                lead = random.choice([0, 0, 1, 1, 2, 3, 5])  # дуусах хугацаа хүртэлх өдөр
                # Хоцрох магадлал: хугацаа бага, ажил их, ачаалал өндөр үед өсөх (ML-д сурах хэв маяг)
                z = -2.4 + {0: 1.1, 1: 0.5}.get(lead, -0.6 if lead >= 3 else 0) + 0.3 * (hours - 2)
                z += 0.8 if u.username in overloaded else 0
                z += 1.2 if (u.username in declining and recent) else 0
                z += {"Харилцагч": 0.4, "Тайлан бичих": 0.3, "Уулзалт": -1.0}.get(category, 0)
                z += 0.3 if d.weekday() == 4 else 0
                p_delay = 1 / (1 + math.exp(-z))
                roll = random.random()
                if roll < p_delay:
                    status, progress = "Хоцорсон", random.choice([10, 30, 50])
                elif random.random() < 0.85:
                    status, progress = "Дууссан", 100
                else:
                    status, progress = "Хийгдэж байна", random.choice([30, 50, 70])
                issue = random.choice(ISSUES) if status != "Дууссан" and random.random() < 0.6 else None
                rows.append(
                    dict(
                        report_date=d.isoformat(), task=task, description=None, category=category,
                        hours=hours, status=status, progress=progress,
                        deadline=(d + timedelta(days=lead)).isoformat(), issues=issue,
                    )
                )
        # Өгөгдөл цэвэрлэх хичээлд зориулж санаатай "бохир" мөрүүд (давхардал, хэт их цаг, хоосон ангилал)
        if rows and u.role == "employee":
            rows.append(dict(rows[-1]))
            bad = dict(rows[len(rows) // 2]); bad["hours"] = 30.0; rows.append(bad)
            rows[len(rows) // 3]["category"] = None
        total += db.add_reports(u.id, rows, source="sample")
    return len(USERS), total


if __name__ == "__main__":
    n_users, n_reports = generate()
    print(f"Жишээ өгөгдөл үүслээ: {n_users} хэрэглэгч, {n_reports} тайлангийн мөр -> {db.DB_PATH}")
    print(f"Бүх хэрэглэгчийн нууц үг: {DEFAULT_PASSWORD}  (жишээ нь admin / {DEFAULT_PASSWORD})")
