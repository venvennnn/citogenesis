"""Curated case files. A downstream work with no url, ISBN, or DOI is rejected."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

VerdictName = Literal[
    "LOOP_SUSPECTED",
    "ECHO_NO_LOOP",
    "CLEAN",
    "UNCHECKABLE",
    "INCONCLUSIVE",
]
TierName = Literal["wikipedia", "press", "academic", "debunk", "other"]


class CaseError(ValueError):
    pass


class CitationRef(BaseModel):
    url: str | None = None
    isbn: str | None = None
    doi: str | None = None

    @model_validator(mode="after")
    def has_identifier(self) -> CitationRef:
        if not (self.url or self.isbn or self.doi):
            raise ValueError("downstream citation needs a url, isbn, or doi")
        if self.url is not None and not self.url.startswith(("http://", "https://")):
            raise ValueError("citation url must be http(s)")
        return self


class DownstreamWork(BaseModel):
    title: str
    publisher: str | None = None
    tier: TierName
    date: str | None = None
    citation: CitationRef
    cited_back_on_wikipedia: bool | None = None

    @field_validator("title")
    @classmethod
    def title_present(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("downstream title is empty")
        return value.strip()


class CaseFile(BaseModel):
    id: str
    article: str
    phrase: str
    expected: VerdictName
    kind: Literal["incident", "control"]
    downstream: list[DownstreamWork] = Field(default_factory=list)
    notes: str | None = None

    @field_validator("phrase")
    @classmethod
    def phrase_len(cls, value: str) -> str:
        text = value.strip()
        if not 3 <= len(text) <= 200:
            raise ValueError("phrase must be 3–200 characters")
        return text


def load_cases(root: Path, cache_dir: Path | None = None) -> list[CaseFile]:
    if not root.is_dir():
        return []
    paths = sorted(root.rglob("*.yaml"))
    cases: list[CaseFile] = []
    seen: set[str] = set()
    for path in paths:
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise CaseError(f"{path} is not a mapping")
        try:
            case = CaseFile.model_validate(payload)
        except ValueError as exc:
            raise CaseError(f"{path}: {exc}") from exc
        if case.id in seen:
            raise CaseError(f"duplicate case id {case.id}")
        seen.add(case.id)
        if cache_dir is not None:
            _verify_cited_back(case, cache_dir, path)
        cases.append(case)
    return cases


def _verify_cited_back(case: CaseFile, cache_dir: Path, path: Path) -> None:
    for work in case.downstream:
        if work.cited_back_on_wikipedia is not True:
            continue
        if not _cache_mentions(cache_dir, work.citation):
            raise CaseError(
                f"{path}: {work.title!r} sets cited_back_on_wikipedia true, "
                "but no cached revision contains its url, isbn, or doi"
            )


def _cache_mentions(cache_dir: Path, citation: CitationRef) -> bool:
    wiki = cache_dir / "wiki"
    if not wiki.is_dir():
        return False
    needles: list[str] = []
    if citation.url:
        needles.append(citation.url)
    if citation.doi:
        needles.append(citation.doi)
    if citation.isbn:
        digits = re.sub(r"[^0-9Xx]", "", citation.isbn)
        needles.append(citation.isbn)
        if digits:
            needles.append(digits)
    if not needles:
        return False
    for file in wiki.glob("*.json"):
        text = file.read_text(encoding="utf-8", errors="replace")
        if any(needle and needle in text for needle in needles):
            return True
    return False
