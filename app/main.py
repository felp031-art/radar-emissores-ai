"""Radar de Emissores: leitura do SQLite gerado pelo pipeline."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup

from app.charts import line_chart, sparkline
from app.formatting import (
    format_brl,
    format_date,
    format_int,
    format_num,
    format_pct,
    format_percentil,
    frase_percentil,
    label_anomes,
)
from pipeline.definitions import (
    DISCLAIMER,
    FONTE_DADOS_ABERTOS,
    FONTE_IFDATA,
    FONTE_METODOLOGIA,
    FONTE_ODATA,
    INDICADORES,
    TCB_LABEL,
)
from pipeline.names import fold

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "radar.sqlite"
TEMPLATES = Jinja2Templates(directory=str(ROOT / "app" / "templates"))

TCB_CURTO = {
    "b1": "Banco comercial ou caixa",
    "b2": "Banco de investimento ou câmbio",
    "b3S": "Cooperativa de crédito",
}

CORES = ("#1d3f66", "#8a4b2f", "#3f5c4e", "#6e6248")

COLUNA = {
    "basileia": "indice_basileia_pct",
    "imobilizacao": "indice_imobilizacao_pct",
    "liquidez": "liquidez_pct",
    "lucro": "lucro_trimestre",
    "roe": "roe_pct",
    "crescimento_depositos": "crescimento_depositos_pct",
    "ativo": "ativo_total",
    "peso_depositos": "peso_depositos_pct",
}

app = FastAPI(title="Radar de Emissores", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=str(ROOT / "app" / "static")), name="static")


def db_path() -> Path:
    return Path(os.environ.get("RADAR_DB", DEFAULT_DB))


def connect() -> sqlite3.Connection | None:
    path = db_path()
    if not path.exists():
        return None
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def _meta(conn: sqlite3.Connection) -> dict[str, str]:
    return {row["chave"]: row["valor"] for row in conn.execute("SELECT chave, valor FROM meta")}


def _bases(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return list(conn.execute("SELECT * FROM datas_base ORDER BY ano_mes"))


def _format_valor(indicador: dict, value: float | None) -> str:
    if indicador["unidade"] == "brl":
        return format_brl(value)
    return format_pct(value)


def _common(conn: sqlite3.Connection) -> dict:
    bases = _bases(conn)
    latest = bases[-1] if bases else None
    meta = _meta(conn)
    odata = json.loads(meta.get("odata") or "{}")
    return {
        "disclaimer": DISCLAIMER,
        "fonte_ifdata": FONTE_IFDATA,
        "fonte_dados_abertos": FONTE_DADOS_ABERTOS,
        "fonte_metodologia": FONTE_METODOLOGIA,
        "fonte_odata": FONTE_ODATA,
        "bases": bases,
        "latest": latest,
        "latest_label": label_anomes(latest["ano_mes"]) if latest else "—",
        "meta": meta,
        "odata": odata,
        "tcb_label": TCB_LABEL,
        "tcb_curto": TCB_CURTO,
        "label_anomes": label_anomes,
        "format_brl": format_brl,
        "format_pct": format_pct,
        "format_date": format_date,
        "format_int": format_int,
        "format_num": format_num,
    }


def _cards(obs: sqlite3.Row | None, data_label: str) -> list[dict]:
    cards = []
    for indicador in INDICADORES:
        key = indicador["id"]
        column = COLUNA[key]
        value = None if obs is None else obs[column]
        percentil = None if obs is None else obs[f"p_{key}"]
        amostra = None if obs is None else obs[f"n_{key}"]
        segmento = "" if obs is None else (obs["sr"] or "")
        points = []
        cards.append(
            {
                "id": key,
                "nome": indicador["nome"],
                "curta": indicador["curta"],
                "unidade": indicador["unidade"],
                "valor": _format_valor(indicador, value),
                "valor_num": value,
                "percentil": format_percentil(percentil),
                "percentil_num": percentil,
                "amostra": amostra or 0,
                "frase": frase_percentil(indicador["nome"], percentil, amostra, segmento, data_label),
                "historico": points,
            }
        )
    return cards


def _attach_history(cards: list[dict], history: list[sqlite3.Row]) -> None:
    by_id = {card["id"]: card for card in cards}
    for indicador in INDICADORES:
        card = by_id[indicador["id"]]
        column = COLUNA[indicador["id"]]
        card["historico"] = [
            {
                "ano_mes": row["ano_mes"],
                "rotulo": label_anomes(row["ano_mes"]),
                "valor": row[column],
                "texto": _format_valor(indicador, row[column]),
                "percentil": format_percentil(row[f"p_{indicador['id']}"]),
            }
            for row in history
        ]
        card["spark"] = Markup(sparkline([point["valor"] for point in card["historico"]]))
        card["chart"] = Markup(
            line_chart(
                [{"nome": "", "cor": CORES[0], "pontos": card["historico"]}],
                card["unidade"],
            )
        )


@app.get("/health")
def health() -> dict:
    conn = connect()
    if conn is None:
        return {"ok": False}
    try:
        count = conn.execute("SELECT COUNT(*) AS n FROM instituicoes").fetchone()["n"]
    finally:
        conn.close()
    return {"ok": count > 0, "instituicoes": count}


@app.get("/", response_class=HTMLResponse)
@app.get("/bancos", response_class=HTMLResponse)
def index(request: Request):
    conn = connect()
    if conn is None:
        return TEMPLATES.TemplateResponse(
            request,
            "sem_base.html",
            {"request": request, "disclaimer": DISCLAIMER},
        )
    try:
        common = _common(conn)
        latest = common["latest"]["ano_mes"]
        rows = conn.execute(
            """
            SELECT i.cod_inst, i.nome, i.tcb, i.uf, i.municipio, i.sr AS sr_atual,
                   o.sr, o.ativo_total, o.indice_basileia_pct, o.indice_imobilizacao_pct,
                   o.liquidez_pct, o.peso_depositos_pct, o.ano_mes
            FROM instituicoes i
            LEFT JOIN observacoes o
              ON o.cod_inst = i.cod_inst AND o.ano_mes = ?
            ORDER BY o.ativo_total IS NULL, o.ativo_total DESC, i.nome
            """,
            (latest,),
        ).fetchall()
        instituicoes = []
        for row in rows:
            search = fold(" ".join(filter(None, [row["nome"], row["cod_inst"], row["municipio"], row["uf"], row["tcb"]])))
            instituicoes.append(
                {
                    "cod_inst": row["cod_inst"],
                    "nome": row["nome"],
                    "tcb": row["tcb"],
                    "tipo": TCB_CURTO.get(row["tcb"], row["tcb"]),
                    "uf": row["uf"],
                    "municipio": row["municipio"],
                    "sr": row["sr"] or row["sr_atual"] or "",
                    "ativo": format_brl(row["ativo_total"]),
                    "ativo_num": row["ativo_total"] if row["ativo_total"] is not None else "",
                    "basileia": format_pct(row["indice_basileia_pct"]),
                    "basileia_num": row["indice_basileia_pct"] if row["indice_basileia_pct"] is not None else "",
                    "imobilizacao": format_pct(row["indice_imobilizacao_pct"]),
                    "imobilizacao_num": row["indice_imobilizacao_pct"] if row["indice_imobilizacao_pct"] is not None else "",
                    "liquidez": format_pct(row["liquidez_pct"]),
                    "liquidez_num": row["liquidez_pct"] if row["liquidez_pct"] is not None else "",
                    "busca": search,
                }
            )
        context = {
            **common,
            "instituicoes": instituicoes,
            "n": len(instituicoes),
        }
    finally:
        conn.close()
    return TEMPLATES.TemplateResponse(request, "index.html", context)


@app.get("/instituicao/{cod_inst}", response_class=HTMLResponse)
def instituicao(request: Request, cod_inst: str):
    if not cod_inst.replace("_", "").isalnum():
        raise HTTPException(status_code=404)
    conn = connect()
    if conn is None:
        raise HTTPException(status_code=503, detail="Base não construída")
    try:
        common = _common(conn)
        inst = conn.execute("SELECT * FROM instituicoes WHERE cod_inst = ?", (cod_inst,)).fetchone()
        if inst is None:
            raise HTTPException(status_code=404)
        history = list(
            conn.execute(
                "SELECT * FROM observacoes WHERE cod_inst = ? ORDER BY ano_mes",
                (cod_inst,),
            )
        )
        current = history[-1] if history else None
        data_label = label_anomes(current["ano_mes"]) if current else common["latest_label"]
        entrega = None
        if current is not None:
            base = conn.execute(
                "SELECT * FROM datas_base WHERE ano_mes = ?",
                (current["ano_mes"],),
            ).fetchone()
            entrega = base["entrega_ate"] if base else None
        cards = _cards(current, data_label)
        _attach_history(cards, history)
        campos = []
        if current is not None:
            campos = list(
                conn.execute(
                    "SELECT * FROM campos WHERE ano_mes = ? ORDER BY campo",
                    (current["ano_mes"],),
                )
            )
        context = {
            **common,
            "inst": inst,
            "tipo": TCB_CURTO.get(inst["tcb"], inst["tcb"]),
            "current": current,
            "data_label": data_label,
            "entrega": entrega,
            "cards": cards,
            "campos": campos,
        }
    finally:
        conn.close()
    return TEMPLATES.TemplateResponse(request, "instituicao.html", context)


@app.get("/comparar", response_class=HTMLResponse)
def comparar(request: Request, c: list[str] = Query(default=[])):
    codes = []
    for code in c:
        if code.replace("_", "").isalnum() and code not in codes:
            codes.append(code)
        if len(codes) == 3:
            break
    conn = connect()
    if conn is None:
        raise HTTPException(status_code=503, detail="Base não construída")
    try:
        common = _common(conn)
        options = conn.execute(
            "SELECT cod_inst, nome, tcb, sr FROM instituicoes ORDER BY nome"
        ).fetchall()
        selected = []
        missing = []
        for code in codes:
            inst = conn.execute("SELECT * FROM instituicoes WHERE cod_inst = ?", (code,)).fetchone()
            if inst is None:
                missing.append(code)
                continue
            history = list(
                conn.execute(
                    "SELECT * FROM observacoes WHERE cod_inst = ? ORDER BY ano_mes",
                    (code,),
                )
            )
            current = history[-1] if history else None
            data_label = label_anomes(current["ano_mes"]) if current else "—"
            cards = _cards(current, data_label)
            _attach_history(cards, history)
            selected.append(
                {
                    "inst": inst,
                    "tipo": TCB_CURTO.get(inst["tcb"], inst["tcb"]),
                    "cards": {card["id"]: card for card in cards},
                    "data_label": data_label,
                    "cor": CORES[len(selected)],
                }
            )
        charts = {}
        if selected:
            for indicador in INDICADORES:
                charts[indicador["id"]] = Markup(
                    line_chart(
                        [
                            {
                                "nome": item["inst"]["nome"],
                                "cor": item["cor"],
                                "pontos": item["cards"][indicador["id"]]["historico"],
                            }
                            for item in selected
                        ],
                        indicador["unidade"],
                    )
                )
        context = {
            **common,
            "options": options,
            "selected": selected,
            "missing": missing,
            "codes": codes,
            "indicadores": INDICADORES,
            "charts": charts,
        }
    finally:
        conn.close()
    return TEMPLATES.TemplateResponse(request, "comparar.html", context)


@app.get("/metodologia", response_class=HTMLResponse)
def metodologia(request: Request):
    conn = connect()
    if conn is None:
        return TEMPLATES.TemplateResponse(
            request,
            "sem_base.html",
            {"request": request, "disclaimer": DISCLAIMER},
        )
    try:
        common = _common(conn)
        latest = common["latest"]["ano_mes"]
        campos = list(conn.execute("SELECT * FROM campos WHERE ano_mes = ? ORDER BY campo", (latest,)))
        por_tcb = list(
            conn.execute(
                """
                SELECT tcb, COUNT(*) AS n
                FROM instituicoes
                GROUP BY tcb
                ORDER BY n DESC
                """
            )
        )
        por_sr = list(
            conn.execute(
                """
                SELECT COALESCE(NULLIF(sr, ''), 'sem segmento') AS sr, COUNT(*) AS n
                FROM observacoes
                WHERE ano_mes = ?
                GROUP BY 1
                ORDER BY 1
                """,
                (latest,),
            )
        )
        context = {
            **common,
            "indicadores": INDICADORES,
            "campos": campos,
            "por_tcb": por_tcb,
            "por_sr": por_sr,
            "n_instituicoes": conn.execute("SELECT COUNT(*) AS n FROM instituicoes").fetchone()["n"],
        }
    finally:
        conn.close()
    return TEMPLATES.TemplateResponse(request, "metodologia.html", context)


from app.auth import install_auth

install_auth(app)
