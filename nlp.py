"""16-р хичээл: Hugging Face-ийн урьдчилан сургасан (pre-trained) загвар ашиглах.
Ажилтнуудын бичсэн "Асуудал" текстийг ангилалд хуваана.

- Hugging Face загвар: sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
  (50+ хэл, монгол хэлийг дэмждэг). Текст бүрийг вектор болгоод ангиллын тайлбартай
  хамгийн төстэйг нь сонгоно (embedding-ээр zero-shot ангилал).
- Загвар суугаагүй / интернэтгүй үед түлхүүр үгэнд суурилсан энгийн ангилагч ажиллана.
"""
import os
import re

import numpy as np

HF_MODEL = os.environ.get("HF_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")

ISSUE_CATEGORIES = {
    "Харилцагч, гадны байгууллага": "Харилцагч хариу өгөөгүй, гадны байгууллага хүлээлгэсэн, гэрээ, уулзалт хойшилсон",
    "Мэдээлэл, баримт дутуу": "Мэдээлэл дутуу ирсэн, баримт бичиг хоцорсон, материал бүрэн биш",
    "Техникийн асуудал": "Интернэт тасарсан, компьютер, програм хангамжийн алдаа, систем ажиллахгүй",
    "Ачаалал, давхцал": "Өөр яаралтай ажил орж ирсэн, ажил давхцсан, цаг хүрэлцээгүй, хүн дутсан",
}
OTHER = "Бусад"

KEYWORDS = {
    "Харилцагч, гадны байгууллага": ["харилцагч", "хариу", "гэрээ", "байгууллага", "түнш", "уулзалт"],
    "Мэдээлэл, баримт дутуу": ["мэдээлэл", "баримт", "материал", "дутуу", "бичиг"],
    "Техникийн асуудал": ["интернэт", "програм", "систем", "компьютер", "алдаа", "сүлжээ", "сервер"],
    "Ачаалал, давхцал": ["яаралтай", "давхц", "ачаалал", "цаг хүрэлц", "хүн дутс", "завгүй"],
}

_model = None


def load_hf_model():
    """Hugging Face загварыг ачаална (анх удаа ~470MB татна). Амжилтгүй бол None."""
    global _model
    if _model is None:
        try:
            from sentence_transformers import SentenceTransformer
            _model = SentenceTransformer(HF_MODEL)
        except Exception:  # noqa: BLE001 - сан суугаагүй, интернэтгүй гэх мэт
            _model = False
    return _model or None


def classify_keywords(texts: list[str]) -> list[str]:
    out = []
    for t in texts:
        low = t.lower()
        scores = {c: sum(k in low for k in kws) for c, kws in KEYWORDS.items()}
        best = max(scores, key=scores.get)
        out.append(best if scores[best] > 0 else OTHER)
    return out


def classify_issues(texts: list[str], use_hf=True, threshold=0.25) -> tuple[list[str], list[float], str]:
    """(ангилал, итгэлийн оноо, ашигласан арга) буцаана."""
    texts = [re.sub(r"\s+", " ", str(t)).strip() for t in texts]
    model = load_hf_model() if use_hf else None
    if model is None:
        return classify_keywords(texts), [np.nan] * len(texts), "keywords"
    labels = list(ISSUE_CATEGORIES)
    label_emb = model.encode([f"{k}: {v}" for k, v in ISSUE_CATEGORIES.items()], normalize_embeddings=True)
    text_emb = model.encode(texts, normalize_embeddings=True, batch_size=64)
    sims = text_emb @ label_emb.T
    best = sims.argmax(axis=1)
    cats = [labels[i] if sims[j, i] >= threshold else OTHER for j, i in enumerate(best)]
    return cats, sims.max(axis=1).round(3).tolist(), f"hf:{HF_MODEL}"
