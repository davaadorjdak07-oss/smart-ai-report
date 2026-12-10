# Байршуулах заавар (19-р хичээл: System deployment)

## Сонголт 0 — Онлайн, жинхэнэ хэрэглээ (Streamlit Cloud + Neon PostgreSQL) ✅ санал болгох

Ажилтнууд утас, компьютерээсээ хаанаас ч орно. Өгөгдөл Neon-ы үнэгүй PostgreSQL санд байнга хадгалагдана.
Демо холбоос (багшид үзүүлэх) тусдаа хэвээр үлдэнэ.

1. **Мэдээллийн сан үүсгэх:** https://neon.tech → *Sign up with GitHub* → *Create project* (нэр: `smart-ai-report`,
   бүс: Singapore/AWS ap-southeast-1). Dashboard дээрх **Connection string**-ийг хуулна
   (`postgresql://...neon.tech/neondb?sslmode=require` хэлбэртэй).
2. **Хоёр дахь апп нийтлэх:** https://share.streamlit.io → *Create app* → repo `smart-ai-report`, branch `main`,
   file `app.py`, URL жишээ нь `smart-ai-report-ajil`.
3. Deploy дарахаас өмнө **Advanced settings → Secrets** хэсэгт:
   ```toml
   DATABASE_URL = "postgresql://...neon.tech/neondb?sslmode=require"
   ADMIN_USERNAME = "admin"
   ADMIN_PASSWORD = "Хүчтэй-нууц-үг-123"
   ADMIN_NAME = "Таны нэр"
   ```
   (Secrets нь GitHub-д орохгүй, зөвхөн Streamlit дээр хадгалагдана.)
4. Deploy → `admin`-ээр нэвтэрч **Хэрэглэгчид → Excel-ээр бөөнөөр** хэсгээс ажилтнуудаа нэмнэ. Татаж авсан
   нэвтрэх мэдээллийг ажилтан бүрт өгнө. Ажилтан **Миний бүртгэл**-ээс нууц үгээ солино.

> Анхаар: Онлайн хувилбарт Ollama байхгүй тул AI дүгнэлт/агент энгийн горимоор ажиллана. ML, самбар бүрэн ажиллана.
> Бүрэн AI хэрэгтэй бол Сонголт A/B (Ollama-тай компьютер)-г ашиглаж, мөн ижил `DATABASE_URL`-ийг тохируулж болно.

## Сонголт A — Байгууллагын нэг компьютер/сервер дээр (санал болгох)
Ollama-тай бүрэн AI боломж ажиллана, өгөгдөл байгууллагаас гарахгүй.

```bash
git clone https://github.com/<таны-нэр>/smart-ai-report.git
cd smart-ai-report
pip install -r requirements.txt
ollama pull qwen2.5:7b
streamlit run app.py --server.address 0.0.0.0
```
Дотоод сүлжээний бусад компьютерээс `http://<серверийн-IP>:8501` хаягаар орно.

## Сонголт B — Docker (апп + Ollama хамт)
```bash
docker compose up -d --build
docker compose exec ollama ollama pull qwen2.5:7b
```
`http://localhost:8501` нээнэ. Мэдээллийн сан `./data` хавтсанд хадгалагдана.
GPU-тэй бол `docker-compose.yml`-ийн `ollama` service-д GPU тохиргоо нэмж хурдасгана.

## Сонголт C — Streamlit Community Cloud (үнэгүй, демо)
1. Кодоо GitHub-д public repo болгон оруулна.
2. https://share.streamlit.io → **New app** → repo, `app.py`-г сонгоно.
3. Cloud дээр апп автоматаар **демо горим**д ажиллана: жишээ өгөгдөл өөрөө үүсч, нэвтрэх хуудсан дээр туршилтын бүртгэл харагдана,
   хэрэглэгч засах боломж хаалттай. (Локал дээр демо горимыг `SMART_REPORT_DEMO=1` орчны хувьсагчаар асаана.)
4. Cloud дээр Ollama ажиллахгүй тул AI дүгнэлт, агент нь **дүрэмд суурилсан горимоор** ажиллана. ML хэсгүүд бүрэн ажиллана.
5. Cloud дээрх SQLite нь апп дахин асахад устаж болзошгүй — зөвхөн демо зорилгоор ашиглана.

## Аюулгүй байдлын шалгах хуудас
- [ ] `admin`-ийн нууц үгийг `1234`-ээс сольсон
- [ ] Жишээ хэрэглэгчдийг устгасан/идэвхгүй болгосон (бодит хэрэглээнд)
- [ ] `data/` хавтсыг GitHub-д оруулаагүй (`.gitignore`)
- [ ] Интернэтэд нээх бол HTTPS (reverse proxy, жишээ нь Caddy/Nginx) ашигласан
- [ ] Мэдээллийн сангийн нөөц хуулбарыг (`data/smart_report.db`) тогтмол авдаг
