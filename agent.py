"""7 ба 10-р хичээл: AI агент — tool calling + санах ой.

Чатбот зөвхөн текст үүсгэдэг бол агент нь шаардлагатай үед хэрэгсэл (tool) дуудаж,
мэдээллийн сангаас бодит тоо авч, үр дүнд нь тулгуурлан хариулна.

- Хэрэгслүүд: TOOLS (JSON schema) + TOOL_FUNCS (Python функц)
- Богино хугацааны санах ой: сүүлийн яриа (agent_messages хүснэгт)
- Урт хугацааны санах ой: save_memory хэрэгслээр хадгалсан тэмдэглэл (agent_memory хүснэгт)
- Ollama байхгүй үед: түлхүүр үгээр хэрэгсэл сонгодог энгийн горим
"""
import json
import re
from datetime import date

import pandas as pd
import requests

import ai
import analytics
import db
import ml
import privacy
from prompts import AGENT_SYSTEM_PROMPT

MAX_STEPS = 5
PERIOD_ENUM = list(analytics.PERIODS)


def _fn(name, description, props=None, required=None):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": props or {}, "required": required or []}}}


_period = {"type": "string", "enum": PERIOD_ENUM, "description": "day=өнөөдөр, week=энэ долоо хоног, month=энэ сар, quarter=энэ улирал"}
_dep = {"type": "string", "description": "Хэлтсийн нэр (заавал биш)"}

TOOLS = [
    _fn("get_kpis", "Сонгосон хугацааны үндсэн үзүүлэлт (цаг, дууссан %, хоцролт) ба өмнөх үетэй харьцуулалт",
        {"period": _period, "department": _dep}, ["period"]),
    _fn("get_workload", "Ажилтан бүрийн ачаалал: нийт цаг, өдрийн дундаж, ачааллын түвшин",
        {"period": _period, "department": _dep}, ["period"]),
    _fn("list_delayed_tasks", "Хоцорсон ажлуудын жагсаалт",
        {"period": _period, "employee": {"type": "string", "description": "Ажилтны нэр (заавал биш)"}, "department": _dep}, ["period"]),
    _fn("get_employee_summary", "Нэг ажилтны тайлангийн товч мэдээлэл",
        {"employee": {"type": "string"}, "period": _period}, ["employee", "period"]),
    _fn("forecast_workload", "Ирэх ажлын өдрүүдийн байгууллагын нийт ажлын цагийг регрессээр таамаглах",
        {"days": {"type": "integer", "description": "Хэдэн ажлын өдөр (1-20)"}}),
    _fn("predict_delay_risk", "Шинэ ажил хоцрох магадлалыг ML загвараар таамаглах",
        {"employee": {"type": "string"}, "category": {"type": "string", "enum": db.CATEGORIES},
         "hours": {"type": "number"}, "lead_days": {"type": "integer", "description": "Дуусах хугацаа хүртэл хэдэн өдөр"}},
        ["employee", "category", "hours", "lead_days"]),
    _fn("save_memory", "Хэрэглэгчийн хүссэн чухал мэдээллийг урт хугацааны санах ойд хадгалах",
        {"note": {"type": "string"}}, ["note"]),
]


class Agent:
    def __init__(self, user: dict, allowed_departments: list[str] | None):
        self.user, self.allowed = user, allowed_departments

    # ------------------------------------------------------------ хэрэгслүүд
    def _dep(self, department):
        if self.allowed is None:
            return department or None
        return self.allowed[0]  # менежер зөвхөн өөрийн хэлтэс

    def _load(self, period, department=None):
        start, end, ps, pe = analytics.compare_ranges(period if period in PERIOD_ENUM else "week", date.today())
        dep = self._dep(department)
        return db.load_reports(start, end, department=dep), db.load_reports(ps, pe, department=dep), start, end

    def get_kpis(self, period="week", department=None):
        df, prev, s, e = self._load(period, department)
        return {"хугацаа": f"{s} – {e}", "одоо": analytics.kpis(df), "өмнөх_үе": analytics.kpis(prev)}

    def get_workload(self, period="week", department=None):
        df, _, s, e = self._load(period, department)
        wl = analytics.workload(df)
        if wl.empty:
            return {"хугацаа": f"{s} – {e}", "мэдээлэл": "тайлан алга"}
        wl["load_level"] = wl["load_level"].astype(str)
        return {"хугацаа": f"{s} – {e}", "ажилтнууд": wl[["employee", "department", "hours", "avg_daily_hours", "done_rate", "delayed", "load_level"]].to_dict("records")}

    def list_delayed_tasks(self, period="week", employee=None, department=None):
        df, _, s, e = self._load(period, department)
        if df.empty:
            return {"хугацаа": f"{s} – {e}", "хоцорсон": []}
        d = analytics.mark_delays(df)
        d = d[d["is_delayed"]]
        if employee:
            d = d[d["employee"].str.contains(employee, case=False, na=False)]
        items = d[["report_date", "employee", "task", "issues"]].head(20).assign(report_date=lambda x: x["report_date"].dt.date.astype(str))
        return {"хугацаа": f"{s} – {e}", "нийт": int(len(d)), "жагсаалт": items.to_dict("records")}

    def get_employee_summary(self, employee, period="month"):
        df, _, s, e = self._load(period)
        d = df[df["employee"].str.contains(employee, case=False, na=False)]
        if d.empty:
            return {"алдаа": f"'{employee}' нэртэй ажилтны тайлан олдсонгүй эсвэл харах эрхгүй"}
        k = analytics.kpis(d)
        top = d.groupby("category")["hours"].sum().sort_values(ascending=False).head(3).to_dict()
        return {"ажилтан": d["employee"].iloc[0], "хугацаа": f"{s} – {e}", "үзүүлэлт": k, "их цаг зарцуулсан ангилал": top}

    def forecast_workload(self, days=5):
        df, _ = ml.clean(db.load_reports(department=self._dep(None)))
        fc = ml.forecast_workload(df, days_ahead=max(1, min(int(days or 5), 20)))
        if fc is None:
            return {"алдаа": "Таамаглахад өгөгдөл хангалтгүй"}
        rows = fc.forecast.assign(report_date=fc.forecast["report_date"].dt.date.astype(str), hours=fc.forecast["hours"].round(1))
        return {"таамаг": rows.to_dict("records"), "загварын_алдаа_MAE_цаг": round(fc.mae, 1), "R2": round(fc.r2, 2)}

    def predict_delay_risk(self, employee, category, hours, lead_days):
        users = db.list_users()
        u = users[users["full_name"].str.contains(str(employee), case=False) | (users["username"] == employee)]
        if u.empty:
            return {"алдаа": f"'{employee}' ажилтан олдсонгүй"}
        u = u.iloc[0]
        model = get_delay_model()
        if model is None:
            return {"алдаа": "ML загвар сургах өгөгдөл хангалтгүй"}
        hist = db.load_reports(user_id=int(u["id"]))
        task = pd.DataFrame({"category": [category], "hours": [float(hours)],
                             "deadline": [pd.Timestamp(date.today()) + pd.Timedelta(days=int(lead_days))]})
        p = float(ml.predict_risk(model, hist, int(u["id"]), u["department"], task, date.today())[0])
        return {"ажилтан": u["full_name"], "хоцрох_магадлал": round(p, 2),
                "түвшин": "Өндөр" if p >= 0.6 else "Дунд" if p >= 0.4 else "Бага"}

    def save_memory(self, note):
        db.add_memory(self.user["id"], note)
        return {"хадгалсан": note}

    def call_tool(self, name, args) -> str:
        fn = getattr(self, name, None) if name in {t["function"]["name"] for t in TOOLS} else None
        if fn is None:
            return json.dumps({"алдаа": f"'{name}' хэрэгсэл байхгүй"}, ensure_ascii=False)
        try:
            return json.dumps(fn(**(args or {})), ensure_ascii=False, default=str)
        except TypeError as e:
            return json.dumps({"алдаа": f"буруу аргумент: {e}"}, ensure_ascii=False)

    # ------------------------------------------------------------ LLM (Ollama) горим
    def system_prompt(self):
        mems = db.list_memories(self.user["id"])
        return AGENT_SYSTEM_PROMPT.format(
            memories="\n".join(f"- {m['note']}" for m in mems) or "(хоосон)",
            today=date.today().isoformat(), user=self.user["full_name"], role=db.ROLES[self.user["role"]],
            scope="бүх хэлтэс" if self.allowed is None else ", ".join(self.allowed))

    def run_llm(self, question: str, model: str, anonymize=True) -> tuple[str, list[str]]:
        masker = privacy.NameMasker(names=db.list_users()["full_name"].tolist()) if anonymize else None
        mask = masker.mask if masker else (lambda x: x)
        unmask = masker.unmask if masker else (lambda x: x)

        history = db.agent_history(self.user["id"], limit=10)  # богино хугацааны санах ой
        messages = [{"role": "system", "content": mask(self.system_prompt())}]
        messages += [{"role": m["role"], "content": mask(m["content"])} for m in history]
        messages.append({"role": "user", "content": mask(question)})
        used = []
        for _ in range(MAX_STEPS):
            r = requests.post(f"{ai.OLLAMA_URL}/api/chat", timeout=300, json={
                "model": model, "messages": messages, "tools": TOOLS, "stream": False, "options": {"temperature": 0.2}})
            r.raise_for_status()
            msg = r.json()["message"]
            calls = msg.get("tool_calls") or []
            if not calls:
                return unmask(msg.get("content", "").strip()), used
            messages.append(msg)
            for c in calls:
                name, args = c["function"]["name"], c["function"].get("arguments") or {}
                if isinstance(args, str):
                    args = json.loads(args or "{}")
                args = {k: unmask(v) if isinstance(v, str) else v for k, v in args.items()}
                used.append(f"{name}({json.dumps(args, ensure_ascii=False)})")
                messages.append({"role": "tool", "tool_name": name, "content": mask(self.call_tool(name, args))})
        return "Алхамын хязгаарт хүрлээ. Асуултаа тодруулна уу.", used

    # ------------------------------------------------------------ Ollama-гүй горим
    def run_rules(self, question: str) -> tuple[str, list[str]]:
        q = question.lower()
        period = ("day" if "өнөөдөр" in q else "month" if "сар" in q else "quarter" if "улирал" in q else "week")
        names = db.list_users()["full_name"].tolist()
        person = next((n for n in names if n.split()[0].lower() in q), None)

        if q.startswith("санаарай") or "санаж ав" in q:
            note = question.split(":", 1)[-1].strip()
            name, args = "save_memory", {"note": note}
        elif "эрсдэл" in q and person:
            m = re.search(r"(\d+(?:[.,]\d+)?)\s*цаг", q)
            lead = 0 if "өнөөдөр" in q else 1 if "маргааш" in q else int(re.search(r"(\d+)\s*(?:хоног|өдөр)", q).group(1)) if re.search(r"(\d+)\s*(?:хоног|өдөр)", q) else 2
            cat = next((c for c in db.CATEGORIES if c.split()[0].lower()[:6] in q), "Үндсэн ажил")
            name, args = "predict_delay_risk", {"employee": person.split()[0], "category": cat,
                                                "hours": float(m.group(1).replace(",", ".")) if m else 2.0, "lead_days": lead}
        elif "таамаг" in q or "ирэх" in q:
            name, args = "forecast_workload", {"days": 5}
        elif "хоцр" in q or "хоцор" in q:
            name, args = "list_delayed_tasks", {"period": period, "employee": person.split()[0] if person else None}
        elif person:
            name, args = "get_employee_summary", {"employee": person.split()[0], "period": period}
        elif "ачаал" in q:
            name, args = "get_workload", {"period": period}
        else:
            name, args = "get_kpis", {"period": period}
        result = json.loads(self.call_tool(name, args))
        text = (f"_(Ollama холбогдоогүй тул энгийн горимоор `{name}` хэрэгслийг дуудаж, үр дүнг шууд харууллаа.)_\n\n"
                + to_markdown(result))
        return text, [f"{name}({json.dumps(args, ensure_ascii=False)})"]

    def ask(self, question: str, model: str | None, anonymize=True) -> tuple[str, list[str], str]:
        db.add_agent_message(self.user["id"], "user", question)
        engine = "rules"
        if model:
            try:
                answer, used = self.run_llm(question, model, anonymize)
                engine = f"ollama:{model}"
            except requests.RequestException as e:
                answer, used = self.run_rules(question)
                answer = f"_Ollama алдаа: {e}_\n\n" + answer
        else:
            answer, used = self.run_rules(question)
        db.add_agent_message(self.user["id"], "assistant", answer, "; ".join(used))
        return answer, used, engine


COL_LABELS = {
    "employee": "Ажилтан", "department": "Хэлтэс", "hours": "Цаг", "avg_daily_hours": "Өдрийн дундаж",
    "done_rate": "Дууссан %", "delayed": "Хоцорсон", "load_level": "Ачаалал", "report_date": "Огноо",
    "task": "Ажил", "issues": "Асуудал", "reports": "Мөр", "employees": "Ажилтан", "done_rate_pct": "Дууссан %",
    "avg_hours": "Өдрийн дундаж цаг", "issues_count": "Асуудал",
}


def _fmt(v):
    if isinstance(v, float):
        return f"{v:,.1f}"
    return "" if v is None else str(v).replace("|", "/").replace("\n", " ")


def to_markdown(result: dict) -> str:
    """Хэрэгслийн JSON үр дүнг уншихад хялбар Markdown болгоно."""
    lines = []
    for key, val in result.items():
        if isinstance(val, list) and val and isinstance(val[0], dict):
            cols = list(val[0].keys())
            lines.append(f"**{key}:**\n")
            lines.append("| " + " | ".join(COL_LABELS.get(c, c) for c in cols) + " |")
            lines.append("|" + "---|" * len(cols))
            lines += ["| " + " | ".join(_fmt(r.get(c)) for c in cols) + " |" for r in val[:20]]
            lines.append("")
        elif isinstance(val, dict):
            lines.append(f"**{key}:** " + ", ".join(f"{COL_LABELS.get(k, k)}: {_fmt(v)}" for k, v in val.items()))
        elif isinstance(val, list):
            lines.append(f"**{key}:** {'(хоосон)' if not val else ', '.join(map(_fmt, val))}")
        else:
            lines.append(f"**{key}:** {_fmt(val)}")
        lines.append("")
    return "\n".join(lines)


_model_cache: dict = {}


def get_delay_model():
    """Хоцролтын ML загварыг сургаж, өгөгдлийн хэмжээ өөрчлөгдөх хүртэл кэшэлнэ."""
    df = db.load_reports()
    key = len(df)
    if key not in _model_cache:
        res = ml.train_delay_models(ml.clean(df)[0]) if not df.empty else None
        _model_cache.clear()
        _model_cache[key] = res.best if res else None
    return _model_cache[key]
