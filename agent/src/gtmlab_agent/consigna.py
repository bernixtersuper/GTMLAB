"""La consigna (spec 003 FR-07, requirements §6): the apertura script shown as "Cómo se juega".

Plain content from config/consigna.yaml, loaded once at startup. No LLM, no database.
"""

import asyncio
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator


class ConsignaItem(BaseModel):
    n: int = Field(ge=1)
    text_md: str = Field(min_length=1)


class Consigna(BaseModel):
    title_es: str = Field(min_length=1)
    items: list[ConsignaItem]

    @model_validator(mode="after")
    def numbered(self) -> "Consigna":
        if [i.n for i in self.items] != list(range(1, len(self.items) + 1)):
            raise ValueError("consigna items must be numbered 1..N in order")
        return self


EMPTY = Consigna(title_es="Cómo se juega", items=[])


async def load(path: Path) -> Consigna:
    if not await asyncio.to_thread(path.exists):
        return EMPTY
    doc = yaml.safe_load(await asyncio.to_thread(path.read_text, encoding="utf-8")) or {}
    return Consigna.model_validate(doc)
