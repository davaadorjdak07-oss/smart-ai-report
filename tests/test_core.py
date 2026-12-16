"""Үндсэн функцуудын автомат тест: pytest -q"""
import importlib
import os
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def mods(tmp_path_factory):
    os.environ["SMART_REPORT_DB"] = str(tmp_path_factory.mktemp("db") / "test.db")
    import db
    importlib.reload(db)
    import sample_data
    importlib.reload(sample_data)
    sample_data.generate(days=120)
    import analytics, ml, privacy, agent, importer  # noqa: E401
    return dict(db=db, analytics=analytics, ml=ml, privacy=privacy, agent=agent, importer=importer)


def test_login(mods):
    db = mods["db"]
    assert db.authenticate("gerelgua", "1234")["role"] == "admin"
    assert db.authenticate("gerelgua", "буруу") is None


def test_period_ranges(mods):
    a = mods["analytics"]
    assert a.period_range("week", date(2026, 12, 10)) == (date(2026, 12, 7), date(2026, 12, 13))
    assert a.period_range("quarter", date(2026, 12, 10)) == (date(2026, 10, 1), date(2026, 12, 31))
    s, e, ps, pe = a.compare_ranges("month", date(2026, 12, 10), today=date(2026, 12, 10))
    assert (s, e, ps, pe) == (date(2026, 12, 1), date(2026, 12, 10), date(2026, 11, 1), date(2026, 11, 10))


def test_clean_removes_dirty_rows(mods):
    df = mods["db"].load_reports()
    clean, log = mods["ml"].clean(df)
    assert len(clean) < len(df)
    assert clean["hours"].max() <= mods["ml"].MAX_HOURS_PER_TASK
    assert clean["category"].notna().all()


def test_delay_model_beats_random(mods):
    ml = mods["ml"]
    res = ml.train_delay_models(ml.clean(mods["db"].load_reports())[0])
    assert res is not None
    assert res.table["ROC-AUC"].max() > 0.6
    # Гүн хязгааргүй мод overfit хийх ёстой
    deep = res.table.set_index("Загвар").loc["Decision Tree (гүн хязгааргүй)"]
    assert deep["F1 (train)"] - deep["F1 (test)"] > 0.3


def test_name_masking(mods):
    m = mods["privacy"].NameMasker(names=["Сараа Дорж", "Бат"])
    masked = m.mask("Сараа Дорж ба Бат хоцорсон")
    assert "Сараа" not in masked and "Бат " not in masked
    assert m.unmask(masked) == "Сараа Дорж ба Бат хоцорсон"


def test_agent_tools_respect_scope(mods):
    db, agent = mods["db"], mods["agent"]
    mgr = db.authenticate("davaadorj", "1234")
    bot = agent.Agent(mgr, ["Сургалтын алба"])
    import json
    res = json.loads(bot.call_tool("get_workload", {"period": "quarter", "department": "Захиргаа аж ахуй"}))
    assert {r["department"] for r in res["ажилтнууд"]} == {"Сургалтын алба"}
    assert "алдаа" in json.loads(bot.call_tool("no_such_tool", {}))


def test_excel_import_validation(mods):
    imp = mods["importer"]
    raw = pd.DataFrame({"report_date": ["2026-12-01", "bad"], "employee": ["nomin", "nobody"], "task": ["A", "B"],
                        "hours": [2, 3], "status": ["Дууссан", "Дууссан"]})
    valid, errors = imp.validate(raw)
    assert len(valid) == 1 and len(errors) == 1


def test_summary_prompt_has_no_real_names(mods):
    from datetime import date
    import prompts
    a, db = mods["analytics"], mods["db"]
    s, e, ps, pe = a.compare_ranges("month", date.today())
    facts = a.build_facts(db.load_reports(s, e), db.load_reports(ps, pe), "t", s, e)
    masked = mods["privacy"].NameMasker(facts).facts
    prompt = prompts.summary_prompt(masked)
    assert not [n for n in db.list_users()["full_name"] if n in prompt]


def test_demo_seeding_is_safe_under_concurrency(mods):
    import threading
    import sample_data
    errors, results = [], []

    def run():
        try:
            results.append(sample_data.generate_if_needed())
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=run) for _ in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors
    assert mods["db"].user_count() == len(sample_data.USERS)


def test_bulk_user_import(mods):
    import io
    imp, db = mods["importer"], mods["db"]
    df = pd.DataFrame({"Нэвтрэх нэр": ["newbie", "gerelgua", "bad name"], "Бүтэн нэр": ["Шинэ Хүн", "X", "Y"],
                       "Хэлтэс": ["Санхүү", "Санхүү", "Санхүү"], "Эрх": ["Менежер", "Ажилтан", "Ажилтан"]})
    buf = io.BytesIO()
    df.to_excel(buf, index=False)
    buf.seek(0)
    buf.name = "u.xlsx"
    valid, errors = imp.parse_users(buf)
    assert list(valid["username"]) == ["newbie"] and len(errors) == 2
    imp.create_users(valid)
    pw = valid.iloc[0]["password"]
    user = db.authenticate("newbie", pw)
    assert user["role"] == "manager" and user["department"] == "Санхүү"
    assert db.change_password(user["id"], pw, "шинэнууцүг123")
    assert db.authenticate("newbie", "шинэнууцүг123")


def test_employee_agent_sees_only_own_data(mods):
    import json
    db, agent = mods["db"], mods["agent"]
    emp = db.authenticate("tushig", "1234")
    bot = agent.Agent(emp, ["Сургалтын алба"])
    names = {t["function"]["name"] for t in bot.tools}
    assert "get_workload" not in names and "get_employee_summary" not in names
    assert "алдаа" in json.loads(bot.call_tool("get_employee_summary", {"employee": "Номин", "period": "week"}))
    res = json.loads(bot.call_tool("list_delayed_tasks", {"period": "quarter", "employee": "Бат"}))
    assert all(r["employee"] == emp["full_name"] for r in res["жагсаалт"])
    report = json.loads(bot.call_tool("write_my_report", {"period": "month"}))["тайлан"]
    assert emp["full_name"] in report
    risk = json.loads(bot.call_tool("predict_delay_risk", {"employee": "Номин", "category": "Уулзалт", "hours": 1, "lead_days": 2}))
    assert risk["ажилтан"] == emp["full_name"]
