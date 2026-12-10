"""AI туслах: Ollama (локал загвар) ашиглан дүгнэлт гаргах.
Ollama ажиллахгүй үед дүрэмд суурилсан автомат дүгнэлт гаргана."""
import os

import requests

import privacy
from prompts import SYSTEM_PROMPT, summary_prompt

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")

def ollama_status() -> tuple[bool, list[str]]:
    """Ollama ажиллаж байгаа эсэх, суулгасан загваруудын жагсаалт."""
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=3)
        r.raise_for_status()
        return True, [m["name"] for m in r.json().get("models", [])]
    except (requests.RequestException, ValueError):
        return False, []


def ask_ollama(prompt: str, model: str = DEFAULT_MODEL, timeout=300) -> str:
    r = requests.post(
        f"{OLLAMA_URL}/api/chat",
        json={
            "model": model,
            "stream": False,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
            "options": {"temperature": 0.3},
        },
        timeout=timeout,
    )
    r.raise_for_status()
    return r.json()["message"]["content"].strip()


def _pct_change(now, prev):
    if not prev:
        return ""
    ch = (now - prev) / prev * 100
    return f" (өмнөх үеэс {'+' if ch >= 0 else ''}{ch:.0f}%)"


def rule_based_summary(f: dict) -> str:
    """Ollama байхгүй үед тоон өгөгдлөөс автоматаар дүгнэлт гаргана."""
    k, kp, wl = f["kpi"], f["kpi_prev"], f["workload"]
    if k["reports"] == 0:
        return f"**{f['period_label']} ({f['start']} – {f['end']})**: энэ хугацаанд тайлан ирээгүй байна."

    lines = [f"### {f['period_label']} ({f['start']} – {f['end']})", "", "**1. Ерөнхий дүгнэлт**"]
    lines.append("")
    tone = "сайн" if k["done_rate"] >= 75 else "дунд" if k["done_rate"] >= 50 else "сул"
    lines.append(
        f"{k['employees']} ажилтан нийт {k['reports']} ажлын мөр тайлагнаж, {k['hours']:.0f} цаг ажилласан. "
        f"Ажлын гүйцэтгэл {tone} түвшинд байна (дууссан {k['done_rate']:.0f}%)."
    )

    lines += ["", "**2. Гол үзүүлэлт ба өөрчлөлт**"]
    lines.append(f"- Нийт цаг: {k['hours']:.0f}{_pct_change(k['hours'], kp['hours'])}")
    diff = round(k["done_rate"]) - round(kp["done_rate"])
    if kp["reports"]:
        lines.append(f"- Дууссан ажлын хувь: {k['done_rate']:.0f}% (өмнөх үеэс {diff:+.0f} пункт)")
    else:
        lines.append(f"- Дууссан ажлын хувь: {k['done_rate']:.0f}%")
    lines.append(f"- Ажилтны өдрийн дундаж ачаалал: {k['avg_hours']:.1f} цаг")
    lines.append(f"- Хоцорсон ажил: {k['delayed']} (өмнөх үед {kp['delayed']})")

    lines += ["", "**3. Ажлын ачаалал**"]
    over = wl[wl["load_level"] == "Хэт ачаалалтай"]
    low = wl[wl["load_level"] == "Сул"]
    if len(over):
        lines.append("- Хэт ачаалалтай: " + ", ".join(f"{r.employee} ({r.avg_daily_hours} ц/өдөр)" for r in over.itertuples()))
    if len(low):
        lines.append("- Ачаалал багатай: " + ", ".join(f"{r.employee} ({r.avg_daily_hours} ц/өдөр)" for r in low.itertuples()))
    if not len(over) and not len(low):
        lines.append("- Бүх ажилтны ачаалал хэвийн түвшинд байна.")

    lines += ["", "**4. Хоцролт ба эрсдэл**"]
    if k["delayed"]:
        top = wl[wl["delayed"] > 0].sort_values("delayed", ascending=False).head(3)
        lines.append("- Хамгийн их хоцролттой: " + ", ".join(f"{r.employee} ({int(r.delayed)})" for r in top.itertuples()))
    else:
        lines.append("- Хоцорсон ажил бүртгэгдээгүй.")
    if k["issues"]:
        lines.append(f"- Ажилтнууд {k['issues']} удаа асуудал, саад тотгор дурдсан.")
    drops = f["change"]
    drops = drops[(drops["done_rate_change"] <= -15) & (drops["hours_prev"] > 0)]
    if len(drops):
        lines.append("- Гүйцэтгэл мэдэгдэхүйц буурсан: " + ", ".join(f"{r.employee} ({r.done_rate_change:+.0f} пункт)" for r in drops.itertuples()))

    lines += ["", "**5. Зөвлөмж**"]
    recs = []
    if len(over):
        recs.append("Хэт ачаалалтай ажилтнуудын ажлыг ачаалал багатай ажилтнуудтай дахин хуваарилах.")
    if k["delayed"]:
        recs.append("Хоцорсон ажлуудын шалтгааныг тодруулж, шинэ хугацаа, хариуцагчийг тогтоох.")
    if k["done_rate"] < 60:
        recs.append("Ажлыг жижиг үе шатад хувааж, өдөр бүр явцыг хянах.")
    if k["issues"]:
        recs.append("Ажилтнуудын дурдсан асуудлуудыг долоо хоногийн уулзалтаар хэлэлцэж шийдвэрлэх.")
    if len(drops):
        recs.append("Гүйцэтгэл нь буурсан ажилтнуудтай ганцаарчилсан уулзалт хийх.")
    recs.append("Тайланг өдөр бүр тогтмол бөглөх дадлыг хадгалах.")
    lines += [f"{i}. {r}" for i, r in enumerate(recs, 1)]
    lines += ["", "_Энэ дүгнэлтийг дүрэмд суурилсан автомат аргаар гаргасан (Ollama холбогдоогүй)._"]
    return "\n".join(lines)


def generate_summary(facts: dict, model: str = DEFAULT_MODEL, use_ai=True, style="Удирдлагад зориулсан",
                     anonymize=True) -> tuple[str, str, str]:
    """(дүгнэлтийн текст, ашигласан хөдөлгүүр, LLM-д илгээсэн prompt) буцаана.
    anonymize=True үед ажилтны нэрийг LLM-д илгээхээс өмнө нууцалж, хариуг буцааж сэргээнэ (13-р хичээл)."""
    if use_ai:
        ok, models = ollama_status()
        if ok and model in models:
            masker = privacy.NameMasker(facts) if anonymize else None
            prompt = summary_prompt(masker.facts if masker else facts, style)
            try:
                answer = ask_ollama(prompt, model)
                return (masker.unmask(answer) if masker else answer), f"ollama:{model}", prompt
            except requests.RequestException as e:
                note = f"\n\n_Ollama алдаа гарсан тул автомат дүгнэлт харуулав: {e}_"
                return rule_based_summary(facts) + note, "rule-based", prompt
    return rule_based_summary(facts), "rule-based", ""
