"""13-р хичээл: Ёс зүйтэй, хариуцлагатай AI.
Хувийн мэдээллийг хамгаалах: LLM-д илгээхийн өмнө ажилтны нэрийг код болгож нууцална."""
import re

import pandas as pd


class NameMasker:
    """facts доторх ажилтны нэрийг "Ажилтан-01" гэх мэт кодоор сольж, хариуг буцааж сэргээнэ."""

    def __init__(self, facts: dict | None = None, names: list[str] | None = None):
        found = set(names or [])
        for v in (facts or {}).values():
            if isinstance(v, pd.DataFrame) and "employee" in v.columns:
                found.update(v["employee"].dropna().astype(str))
        self.to_code = {n: f"Ажилтан-{i:02d}" for i, n in enumerate(sorted(found, key=len, reverse=True), 1)}
        self.to_name = {c: n for n, c in self.to_code.items()}
        self.facts = self._mask_facts(facts) if facts else None

    def mask(self, text: str) -> str:
        for name, code in self.to_code.items():  # урт нэрийг эхэлж солино
            text = text.replace(name, code)
        return text

    def unmask(self, text: str) -> str:
        return re.sub(r"Ажилтан-\d{2}", lambda m: self.to_name.get(m.group(0), m.group(0)), text)

    def _mask_facts(self, facts: dict) -> dict:
        out = {}
        for k, v in facts.items():
            if isinstance(v, pd.DataFrame):
                v = v.copy()
                for col in v.columns:
                    if pd.api.types.is_object_dtype(v[col]) or pd.api.types.is_string_dtype(v[col]):
                        v[col] = v[col].map(lambda x: self.mask(x) if isinstance(x, str) else x)
            elif isinstance(v, str):
                v = self.mask(v)
            out[k] = v
        return out
