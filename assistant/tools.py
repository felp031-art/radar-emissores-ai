"""Read-only tools over the IF.data base.

The model never writes SQL. It picks one of these functions, and every value they
return carries the reference date and the source, so the answer can be checked.
"""

from __future__ import annotations

import math
import os
import re
import sqlite3
from collections import Counter
from pathlib import Path

from pipeline.definitions import FONTE_IFDATA, INDICADORES
from pipeline.names import fold

ROOT = Path(__file__).resolve().parents[1]
COLUMNS = {
    "basileia": "indice_basileia_pct",
    "imobilizacao": "indice_imobilizacao_pct",
    "liquidez": "liquidez_pct",
    "lucro": "lucro_trimestre",
    "roe": "roe_pct",
    "crescimento_depositos": "crescimento_depositos_pct",
    "ativo": "ativo_total",
    "peso_depositos": "peso_depositos_pct",
}
INDICATORS = {item["id"]: item for item in INDICADORES}
MONTHS = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
SEGMENTS = ("S1", "S2", "S3", "S4", "S5")


class ToolError(ValueError):
    """A mistake the model can fix, sent back to it as text."""


def connect() -> sqlite3.Connection:
    path = Path(os.environ.get("RADAR_DB", ROOT / "data" / "radar.sqlite"))
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def label(ano_mes: int) -> str:
    return f"{MONTHS[ano_mes % 100 - 1]}/{ano_mes // 100}"


def _date(conn: sqlite3.Connection, value: str) -> int:
    dates = [row["ano_mes"] for row in conn.execute("SELECT ano_mes FROM datas_base ORDER BY ano_mes")]
    if value == "latest":
        return dates[-1]
    if not re.fullmatch(r"\d{6}", value) or int(value) not in dates:
        raise ToolError(f"No data for {value!r}. Available reference dates (YYYYMM): {dates}")
    return int(value)


def _indicator(name: str) -> dict:
    if name not in INDICATORS:
        raise ToolError(f"Unknown indicator {name!r}. Use one of {sorted(INDICATORS)}")
    return INDICATORS[name]


def _institution(conn: sqlite3.Connection, code: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM instituicoes WHERE cod_inst = ?", (code,)).fetchone()
    if row is None:
        raise ToolError(f"Unknown institution code {code!r}. Call search_institutions first")
    return row


def _unit(indicator: dict) -> str:
    return "BRL" if indicator["unidade"] == "brl" else "%"


def search_institutions(name: str) -> dict:
    """Finds institutions by name. Every word must match; the largest come first."""
    words = fold(name).split()
    if not words:
        raise ToolError("Give at least one word of the name")
    with connect() as conn:
        latest = _date(conn, "latest")
        rows = conn.execute(
            """SELECT i.cod_inst, i.nome, i.sr, i.uf, o.ativo_total FROM instituicoes i
               LEFT JOIN observacoes o ON o.cod_inst = i.cod_inst AND o.ano_mes = ?
               ORDER BY o.ativo_total IS NULL, o.ativo_total DESC""",
            (latest,),
        ).fetchall()
    found = [r for r in rows if all(w in fold(r["nome"]).replace("-", " ").split() for w in words)]
    found = found or [r for r in rows if all(w in fold(r["nome"]) for w in words)]
    return {
        "total_matches": len(found),
        "institutions": [
            {"code": r["cod_inst"], "name": r["nome"], "segment": r["sr"], "state": r["uf"]} for r in found[:8]
        ],
    }


def get_indicator(code: str, indicator: str, date: str) -> dict:
    """One indicator of one institution on one reference date."""
    meta = _indicator(indicator)
    with connect() as conn:
        inst, when = _institution(conn, code), _date(conn, date)
        row = conn.execute(
            "SELECT * FROM observacoes WHERE cod_inst = ? AND ano_mes = ?", (code, when)
        ).fetchone()
    value = row[COLUMNS[indicator]] if row else None
    return {
        "institution": inst["nome"],
        "code": code,
        "indicator": meta["nome"],
        "value": value,
        "unit": _unit(meta),
        "reference_date": label(when),
        "segment": row["sr"] if row else None,
        "percentile_in_segment": row[f"p_{indicator}"] if row else None,
        "segment_sample": row[f"n_{indicator}"] if row else None,
        "note": None if value is not None else "Not reported in IF.data for this date. Do not estimate it.",
        "source": FONTE_IFDATA,
    }


def get_history(code: str, indicator: str) -> dict:
    """The same indicator on every loaded reference date."""
    meta = _indicator(indicator)
    with connect() as conn:
        inst = _institution(conn, code)
        rows = conn.execute(
            f"SELECT ano_mes, {COLUMNS[indicator]} AS value FROM observacoes WHERE cod_inst = ? ORDER BY ano_mes",
            (code,),
        ).fetchall()
    return {
        "institution": inst["nome"],
        "code": code,
        "indicator": meta["nome"],
        "unit": _unit(meta),
        "series": [{"reference_date": label(r["ano_mes"]), "value": r["value"]} for r in rows],
        "source": FONTE_IFDATA,
    }


def list_by_indicator(indicator: str, segment: str, order: str, limit: int, date: str) -> dict:
    """Institutions of a segment sorted by an indicator. Position only, not a rating."""
    meta = _indicator(indicator)
    if segment != "all" and segment not in SEGMENTS:
        raise ToolError(f"Unknown segment {segment!r}. Use 'all' or one of {SEGMENTS}")
    if order not in ("highest", "lowest"):
        raise ToolError("order must be 'highest' or 'lowest'")
    column = COLUMNS[indicator]
    with connect() as conn:
        when = _date(conn, date)
        where, params = "o.ano_mes = ?", [when]
        if segment != "all":
            where, params = where + " AND o.sr = ?", [when, segment]
        rows = conn.execute(
            f"""SELECT i.cod_inst, i.nome, o.sr, o.{column} AS value FROM observacoes o
                JOIN instituicoes i ON i.cod_inst = o.cod_inst WHERE {where} AND o.{column} IS NOT NULL
                ORDER BY value {'DESC' if order == 'highest' else 'ASC'}, i.nome""",
            params,
        ).fetchall()
    return {
        "indicator": meta["nome"],
        "unit": _unit(meta),
        "reference_date": label(when),
        "segment": segment,
        "institutions_with_value": len(rows),
        "rows": [
            {"code": r["cod_inst"], "name": r["nome"], "segment": r["sr"], "value": r["value"]}
            for r in rows[: max(1, min(int(limit), 20))]
        ],
        "source": FONTE_IFDATA,
    }


def _passages() -> list[tuple[str, str]]:
    passages = [(i["nome"], f"{i['nome']}. {i['curta']} {i['formula']} Report: {i['relatorio']}.") for i in INDICADORES]
    readme = (ROOT / "docs" / "metodologia.md").read_text(encoding="utf-8")
    for block in re.split(r"^## ", readme, flags=re.M)[1:]:
        title, _, body = block.partition("\n")
        passages.append((title.strip(), " ".join(body.split())))
    return passages


def _tokens(text: str) -> list[str]:
    return [t[:7] for t in re.findall(r"[a-z0-9]{3,}", fold(text))]


def search_methodology(question: str) -> dict:
    """BM25 retrieval over the methodology: what a number means and how it is calculated."""
    passages = _passages()
    docs = [Counter(_tokens(f"{title} {title} {text}")) for title, text in passages]
    average = sum(sum(d.values()) for d in docs) / len(docs)
    scores = []
    for doc, (title, text) in zip(docs, passages):
        score = 0.0
        for term in set(_tokens(question)):
            seen = sum(1 for d in docs if term in d)
            if term in doc:
                idf = math.log(1 + (len(docs) - seen + 0.5) / (seen + 0.5))
                tf = doc[term]
                score += idf * tf * 2.5 / (tf + 1.5 * (0.25 + 0.75 * sum(doc.values()) / average))
        scores.append((score, title, text))
    best = [s for s in sorted(scores, reverse=True)[:3] if s[0] > 0]
    return {"passages": [{"title": t, "text": x} for _, t, x in best], "source": "docs/metodologia.md"}


def _schema(properties: dict) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


_CODE = {"type": "string", "description": "Institution code returned by search_institutions."}
_INDICATOR = {
    "type": "string",
    "enum": list(COLUMNS),
    "description": "; ".join(f"{k}: {INDICATORS[k]['nome']}" for k in COLUMNS),
}
_DATE = {"type": "string", "description": "Reference date as YYYYMM (quarter end), or 'latest'."}

FUNCTIONS = {
    "search_institutions": (search_institutions, _schema({"name": {"type": "string", "description": "Part of the name, e.g. 'itau'."}})),
    "get_indicator": (get_indicator, _schema({"code": _CODE, "indicator": _INDICATOR, "date": _DATE})),
    "get_history": (get_history, _schema({"code": _CODE, "indicator": _INDICATOR})),
    "list_by_indicator": (
        list_by_indicator,
        _schema(
            {
                "indicator": _INDICATOR,
                "segment": {"type": "string", "enum": ["all", *SEGMENTS], "description": "Prudential segment."},
                "order": {"type": "string", "enum": ["highest", "lowest"]},
                "limit": {"type": "integer", "description": "From 1 to 20."},
                "date": _DATE,
            }
        ),
    ),
    "search_methodology": (search_methodology, _schema({"question": {"type": "string"}})),
}

TOOLS = [
    {"name": name, "description": function.__doc__, "strict": True, "input_schema": schema}
    for name, (function, schema) in FUNCTIONS.items()
]


def run(name: str, arguments: dict) -> dict:
    if name not in FUNCTIONS:
        raise ToolError(f"Unknown tool {name!r}")
    function, schema = FUNCTIONS[name]
    if set(arguments) != set(schema["required"]):
        raise ToolError(f"{name} needs exactly these arguments: {schema['required']}")
    return function(**arguments)
