"""Жишээ хэрэглэгч, тайлангийн өгөгдөл үүсгэх.
Ажиллуулах: python sample_data.py   (өгөгдлийн санг шинээр үүсгэнэ)"""
import math
import random
import threading
from datetime import date, timedelta

import db

DEFAULT_PASSWORD = "1234"

USERS = [
    # username, бүтэн нэр, эрх, хэлтэс, албан тушаал  (байгууллагын бодит бүтцээр, нууц үг демод 1234)
    ("gerelgua", "Гэрэлгуа", "admin", "Захиргаа аж ахуй", "Захирал"),
    ("boldbaatar", "Болдбаатар", "employee", "Захиргаа аж ахуй", "Харуул"),
    ("mygnarsuren", "Мягмарсүрэн", "employee", "Сургалтын алба", "Хувь хүний хөгжлийн менежер"),
    ("tushig", "Түшиг", "employee", "Сургалтын алба", "Багш"),
    ("baigalmaa", "Байгалмаа", "employee", "Сургалтын алба", "Багш"),
    ("davaadorj", "Даваадорж", "manager", "Сургалтын алба", "Нийгмийн ажилтан"),
    ("bayrsaihan", "Баярсайхан", "manager", "Сургалтын алба", "Менежер"),
    ("monhjargal", "Мөнхжаргал", "employee", "Захиргаа аж ахуй", "Манаач"),
    ("saruul", "Саруул", "employee", "Сургалтын алба", "Менежер"),
    ("urannawc", "Ураннавч", "employee", "Захиргаа аж ахуй", "Нягтлан бодогч"),
    ("altantsetseg", "Алтанцэцэг", "admin", "Захиргаа аж ахуй", "Архив, бичиг хэрэг"),
    ("nomin", "Номин", "employee", "Сургалтын алба", "Багш"),
    ("chinzaya", "Чинзаяа", "employee", "Сургалтын алба", "Багш"),
    ("munkhtuya", "Мөнхтуяа", "employee", "Сургалтын алба", "Менежер"),
    ("bayrmaa", "Баярмаа", "employee", "Захиргаа аж ахуй", "Нярав"),
    ("munkhtsetseg", "Мөнхцэцэг", "employee", "Сургалтын алба", "Багш"),
    ("soyl-erdene", "Соёл-Эрдэнэ", "employee", "Сургалтын алба", "Менежер"),
    ("gantuul", "Гантуул", "employee", "Сургалтын алба", "Хувь хүний хөгжлийн менежер"),
    ("battsetseg", "Батцэцэг", "employee", "Захиргаа аж ахуй", "СҮАХЗБ"),
    ("enhtuwshin", "Энхтөвшин", "employee", "Захиргаа аж ахуй", "Жижүүр"),
    ("battsetseg2", "Батцэцэг (Үйлчлэгч)", "employee", "Захиргаа аж ахуй", "Үйлчлэгч"),
]

# Албан тушаалд тохирсон ажлууд (эхний тохирох түлхүүр үг)
TASKS_BY_POSITION = [
    ("Захирал", ["Хэлтсийн дарга нарын уулзалт", "Стратегийн төлөвлөгөө хянах", "Төсөв батлах", "Түншүүдтэй уулзалт"]),
    ("Багш", ["Хичээл заах", "Хичээлийн төлөвлөгөө бэлтгэх", "Сурагчийн дүн оруулах", "Эцэг эхийн уулзалт", "Сургалтын материал бэлтгэх"]),
    ("хөгжлийн менежер", ["Хувь хүний хөгжлийн сургалт", "Сурагчтай ганцаарчилсан уулзалт", "Хөгжлийн төлөвлөгөө гаргах", "Сургалтын тайлан"]),
    ("Нийгмийн ажилтан", ["Сурагчтай ганцаарчилсан уулзалт", "Гэр бүлд зочлох", "Нийгмийн ажлын тайлан", "Сургалт зохион байгуулах"]),
    ("Менежер", ["Сургалтын хуваарь гаргах", "Багш нарын уулзалт", "Сургалтын тайлан", "Элсэлтийн бүртгэл", "Сургалт зохион байгуулах"]),
    ("Нягтлан", ["Анхан шатны баримт бүртгэх", "Банкны тулгалт", "Цалингийн хүснэгт бэлтгэх", "Сарын санхүүгийн тайлан"]),
    ("Нярав", ["Бараа материал хүлээн авах", "Агуулахын тооллого", "Зарлагын баримт бүртгэх", "Нярвын тайлан"]),
    ("Архив", ["Албан бичиг бүртгэх", "Архивын баримт цэгцлэх", "Тушаал шийдвэр бэлтгэх", "Бичиг хэргийн тайлан"]),
    ("СҮАХЗБ", ["Сургалтын үйл ажиллагаа хянах", "Багш нарын уулзалт", "Хичээл ажиглах", "Сургалтын тайлан"]),
    ("Үйлчлэгч", ["Анги танхим цэвэрлэх", "Коридор, ариун цэврийн өрөө цэвэрлэх", "Ариутгал хийх"]),
]
GUARD_TASKS = ["Харуулын жижүүр", "Байрны эргүүл", "Орох гарах хүмүүсийг бүртгэх", "Жижүүрийн тэмдэглэл хөтлөх"]
for _key in ("Харуул", "Манаач", "Жижүүр"):
    TASKS_BY_POSITION.append((_key, GUARD_TASKS))
DEFAULT_TASKS = ["Өдөр тутмын үндсэн ажил", "Хэлтсийн уулзалт", "Ажлын тайлан бичих"]


def tasks_for(position: str | None) -> list[str]:
    low = (position or "").lower()
    for key, tasks in TASKS_BY_POSITION:
        if key.lower() in low:
            return tasks
    return DEFAULT_TASKS


CATEGORY_OF = {"уулзалт": "Уулзалт", "тайлан": "Тайлан бичих", "эцэг эх": "Харилцагч", "зочлох": "Харилцагч",
               "сургалт": "Сургалт", "хичээл": "Сургалт"}
ISSUES = [
    "Эцэг эхээс хариу ирээгүй", "Мэдээлэл дутуу ирсэн", "Интернэт тасарсан",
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
        users, last = db.user_count(), db.last_report_date()
        same_users = users == len(USERS) and set(db.list_users()["username"]) == {u[0] for u in USERS}
        if same_users and last and date.fromisoformat(last) >= date.today() - timedelta(days=max_age_days):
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
    overloaded = {"tushig", "urannawc"}
    declining = {"saruul"}
    total = 0
    for u in users.itertuples():
        rows = []
        for offset in range(days, -1, -1):
            d = today - timedelta(days=offset)
            if d.weekday() >= 5 or random.random() < 0.06:  # амралтын өдөр, чөлөө
                continue
            recent = offset < 30
            target_hours = random.uniform(9, 11) if u.username in overloaded else random.uniform(6.5, 8.5)
            target_hours *= 0.9 + 0.2 * (days - offset) / days  # ачаалал аажмаар өсөх хандлага
            if d.day >= 25:  # сарын эцсийн ачаалал (тайлан, тооцоо)
                target_hours += 1.5 if "Нягтлан" in (u.position or "") else 0.7
            target_hours = min(target_hours, 11.5)
            n_tasks = random.randint(2, 4)
            weights = [random.uniform(0.5, 1.5) for _ in range(n_tasks)]
            for w in weights:
                task = random.choice(tasks_for(u.position))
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
            rows.append(dict(rows[len(rows) // 4]))
            bad = dict(rows[len(rows) // 2]); bad["hours"] = 30.0; rows.append(bad)
            rows[len(rows) // 3]["category"] = None
        total += db.add_reports(u.id, rows, source="sample")
    return len(USERS), total


if __name__ == "__main__":
    n_users, n_reports = generate()
    print(f"Жишээ өгөгдөл үүслээ: {n_users} хэрэглэгч, {n_reports} тайлангийн мөр -> {'PostgreSQL' if db.is_postgres() else db.DB_PATH}")
    print(f"Бүх хэрэглэгчийн нууц үг: {DEFAULT_PASSWORD}  (жишээ нь gerelgua / {DEFAULT_PASSWORD})")
