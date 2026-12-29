"""Normalização dos nomes de coluna do IF.data."""

from __future__ import annotations

import re
import unicodedata

_PARENS = re.compile(r"\s+\(")
_SPACES = re.compile(r"\s+")


def fold(text: str) -> str:
    text = text.replace("\n", " ").replace("\r", " ")
    text = _SPACES.sub(" ", text).strip()
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.casefold()


def clean_label(text: str) -> str:
    """Nome da coluna sem o sufixo '(a)' ou '(n) = (e) / (j)'."""
    text = text.replace("\n", " ").replace("\r", " ")
    text = _SPACES.sub(" ", text).strip()
    text = _PARENS.split(text, maxsplit=1)[0].strip()
    return fold(text)


def clean_report(text: str) -> str:
    return fold(text)
