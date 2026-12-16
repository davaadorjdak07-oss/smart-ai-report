# SMART AI REPORT — Demo Day материал

## 1. Хичээл → Төсөлд хэрэгжүүлсэн байдал

| № | Хичээл | Төсөлд хаана, юу хийсэн | Файл |
|---|---|---|---|
| 1 | What is AI? | Асуудлыг AI-аар шийдэх боломжтой хэсгүүдийг тодорхойлсон: дүгнэлт (LLM), таамаг (ML), ангилал (NLP) | `docs/PROJECT_CHARTER.md` |
| 2 | Generative AI, LLM, prompt engineering | Role → Context → Task → Constraints → Format → Few-shot бүтэцтэй prompt, 3 хэв маяг, илгээсэн prompt-ыг ил харуулна | `prompts.py`, AI дүгнэлт хуудас |
| 3 | Vibe coding | Системийг AI coding assistant-тай хамтран бүтээсэн | — |
| 4 | Creative AI | Demo-гийн слайд, зургийг AI хэрэгслээр бэлтгэх | — |
| 5 | Python I | Функц, нөхцөл, давталт: бүх модуль | `analytics.py` |
| 6 | Python II: data, files | Excel/CSV унших, шалгах, импортлох; CSV, Markdown татах | `importer.py` |
| 7 | AI agents I: agent vs chatbot, tools | Агент асуултыг ойлгоод мэдээллийн сангаас 7 хэрэгслийн аль нэгийг сонгож дуудна | `agent.py`, AI агент хуудас |
| 8 | Python III: web app + database | Streamlit веб апп, SQLite (users, reports, ai_summaries, agent_memory) | `app.py`, `db.py` |
| 9 | Python IV: APIs, LLM, GitHub | Ollama REST API (`/api/chat`), GitHub Actions автомат тест | `ai.py`, `.github/workflows/ci.yml` |
| 10 | AI agents II: tool calling, memory, LLM API | Ollama tool calling давталт (≤5 алхам), богино (яриа) ба урт хугацааны (save_memory) санах ой | `agent.py` |
| 11–12 | Capstone kick-off: шаардлага, charter | Бизнес ба системийн шаардлага, хамрах хүрээ | `docs/PROJECT_CHARTER.md` |
| 13 | Ethical & responsible AI | AI бодлого, нэр нууцлах, эрхийн хязгаар, "AI зөвлөнө, хүн шийднэ" | `docs/AI_POLICY.md`, `privacy.py` |
| 14 | Preprocessing, regression | Давхардал/хэт утга/хоосон утга цэвэрлэх; шугаман регрессээр ачааллын таамаг (MAE, R²) | `ml.py` → `clean`, `forecast_workload` |
| 15 | Classification, evaluation, overfitting | Хоцролтын эрсдэл: Logistic Regression, Decision Tree, Random Forest; Precision/Recall/F1/ROC-AUC, confusion matrix, модны гүн-overfitting муруй, цаг хугацаагаар train/test хуваалт | `ml.py` → `train_delay_models` |
| 16 | Unsupervised, pre-trained, Hugging Face | KMeans + PCA-аар ажилтныг бүлэглэх (silhouette); Hugging Face multilingual загвараар асуудлын текст ангилах | `ml.py`, `nlp.py` |
| 19 | System deployment | Docker, docker-compose (апп + Ollama), байршуулах заавар | `Dockerfile`, `docs/DEPLOYMENT.md` |

## 2. Танилцуулгын бүтэц (7 слайд, ~5 минут)

1. **Асуудал** — Ажилтнууд тайлангаа Excel-д гараар бэлтгэж, удирдлага тус тусад нь нэгтгэдэг → цаг их, алдаа, хяналт сул.
2. **Хэрэглэгч** — 10–30 ажилтантай байгууллагын удирдлага, менежер, ажилтнууд.
3. **Шийдэл** — Нэг мэдээллийн сан + удирдлагын самбар + AI дүгнэлт + AI агент + ML таамаг.
4. **Live demo** (доорх скрипт).
5. **AI хэрхэн ажилладаг вэ** — Архитектур: Streamlit → SQLite → Pandas/scikit-learn → Ollama (локал LLM, tool calling).
6. **Үр дүн ба хэмжүүр** — Хоцролтын загвар ROC-AUC ~0.7, overfitting-ийг гүн хязгаарлаж засварласан; тайлан нэгтгэх хугацаа хэдэн цагаас хэдэн секунд болсон.
7. **Ёс зүй ба цаашдын алхам** — Локал AI, нэр нууцлах, "AI зөвлөнө, хүн шийднэ"; сануулга, PDF тайлан, сервер байршуулалт.

## 3. Live demo скрипт (3 минут)

| Хугацаа | Хийх үйлдэл | Хэлэх санаа |
|---|---|---|
| 0:00 | `tushig / 1234`-ээр нэвтэрч 2 ажил бичээд **🔮 Хоцрох эрсдэл** дарах | "Ажилтан тайлангаа 1 минутад бөглөнө, ML загвар хоцрох эрсдэлийг шууд анхааруулна" |
| 0:40 | `gerelgua / 1234` → **Удирдлагын самбар**, хугацаа: Сар | "Ачаалал, хоцролт, бүтээмжийн өөрчлөлт нэг дэлгэцэнд" |
| 1:20 | **AI дүгнэлт** → "Удирдлагад зориулсан" → Дүгнэлт гаргах, prompt-ыг нээж харуулах | "Локал LLM, нэрийг нууцалж илгээсэн" |
| 2:00 | **AI агент** → "Энэ долоо хоногт хэн хамгийн их ачаалалтай байна?" | "Агент `get_workload` хэрэгслийг өөрөө сонгож дуудлаа" |
| 2:30 | **ML шинжилгээ** → Overfitting муруй, Ажилтны бүлэг | "Гүн хязгааргүй мод 99% train, 30% test — overfitting" |

**Бэлтгэл:** Demo-гийн өмнө `python sample_data.py` ажиллуулж, Ollama-г асааж, `qwen2.5:7b` загварыг нэг удаа дуудаж "халаана"
(анхны хариулт удаан байдаг). Интернэт/Ollama асуудал гарвал систем автоматаар дүрэмд суурилсан горимд шилжинэ.

## 4. Шүүгчдийн асууж болох асуулт

- *Өгөгдөл хаана хадгалагддаг, аюулгүй юу?* → Локал SQLite, локал LLM, нэр нууцлалт, эрхийн түвшин.
- *Загвар хэр найдвартай?* → ROC-AUC ~0.7; зөвлөмж төдий, шийдвэр гаргахад ганцаараа ашиглахгүй.
- *Бодит өгөгдөл байхгүй бол?* → Excel импортоор хуучин тайлангаа оруулна; жишээ өгөгдөл нь бодит хэв маягийг дуурайлгасан.
- *Яагаад ChatGPT биш Ollama?* → Байгууллагын нууц мэдээлэл гадагш гарахгүй, үнэгүй.
