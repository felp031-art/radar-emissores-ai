"""Monta o SQLite do Radar de Emissores a partir do IF.data."""

from __future__ import annotations

import argparse
import json
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pipeline.bcb import arquivo_url, cache_name, load_catalogs, load_json, probe_odata
from pipeline.definitions import CAMPOS_BRUTOS, TCB_INCLUIDOS, TIPO_PRUDENCIAL
from pipeline.formulas import (
    deposit_growth,
    deposit_weight,
    liquidity_proxy,
    percentile_leq,
    previous_quarter,
    quarterly_profit,
    return_on_equity,
)
from pipeline.names import clean_label, clean_report

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "radar.sqlite"
DEFAULT_CACHE = ROOT / "data" / "cache"

INDICADOR_DE_CAMPO = {
    "basileia": "indice_basileia_pct",
    "imobilizacao": "indice_imobilizacao_pct",
    "liquidez": "liquidez_pct",
    "lucro": "lucro_trimestre",
    "roe": "roe_pct",
    "crescimento_depositos": "crescimento_depositos_pct",
    "ativo": "ativo_total",
    "peso_depositos": "peso_depositos_pct",
}


def _leaves(nodes: list) -> list[dict]:
    found: list[dict] = []
    for node in nodes:
        children = node.get("sc") or []
        if children:
            found.extend(_leaves(children))
        else:
            found.append(node)
    return found


def prudential_reports(files: list[dict]) -> dict[str, dict]:
    reports: dict[str, dict] = {}
    for item in files:
        report = item.get("trel")
        if not report:
            continue
        scopes = report.get("s") or []
        if not any(scope.get("id") == TIPO_PRUDENCIAL for scope in scopes):
            continue
        reports[clean_report(report.get("n") or "")] = report
    return reports


def resolve_fields(reports: dict[str, dict], info_rows: list[dict]) -> dict[str, dict]:
    info_by_id = {row["id"]: row for row in info_rows}
    resolved: dict[str, dict] = {}
    for field, spec in CAMPOS_BRUTOS.items():
        match = None
        for report_key in spec["relatorios"]:
            report = reports.get(report_key)
            if not report:
                continue
            for leaf in _leaves(report.get("c") or []):
                info = info_by_id.get(leaf.get("ifd"))
                if not info or info.get("td") != 3:
                    continue
                lid = info.get("lid")
                if lid is None or int(lid) < 0:
                    continue
                aliases = spec.get("aliases") or (spec["nome"],)
                if clean_label(info.get("n") or "") not in aliases:
                    continue
                match = {
                    "campo": field,
                    "relatorio": report.get("n"),
                    "relatorio_id": report.get("id"),
                    "nome_coluna": info.get("n"),
                    "lid": int(lid),
                    "area": int(info.get("a")),
                    "ifd": info.get("id"),
                    "ge": report.get("ge"),
                }
                break
            if match:
                break
        if match is None:
            raise RuntimeError(f"coluna não encontrada no IF.data: {field} ({spec['nome']})")
        resolved[field] = match
    return resolved


def _find_file(files: list[dict], suffix: str) -> str:
    for item in files:
        if str(item.get("f", "")).endswith(suffix):
            return item["f"]
    raise RuntimeError(f"arquivo não listado no catálogo: {suffix}")


def identity_index(reports: dict[str, dict], info_rows: list[dict], label: str) -> int | None:
    """Índice cN do cadastro para uma coluna de identificação (SR, por exemplo)."""
    info_by_id = {row["id"]: row for row in info_rows}
    for report_key in ("resumo", "ativo", "passivo"):
        report = reports.get(report_key)
        if not report:
            continue
        for leaf in _leaves(report.get("c") or []):
            info = info_by_id.get(leaf.get("ifd"))
            if not info or info.get("td") == 3:
                continue
            if clean_label(info.get("n") or "") != label:
                continue
            lid = info.get("lid")
            if lid is None or int(lid) < 0:
                continue
            return int(lid)
    return None


def _as_float(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_ge(ge: str | None) -> str | None:
    """O site oficial mostra a data de entrega como ge menos 2 dias."""
    if not ge:
        return None
    try:
        parsed = datetime.strptime(ge.strip(), "%d/%m/%Y")
    except ValueError:
        return None
    shown = parsed - timedelta(days=2)
    return shown.strftime("%d/%m/%Y")


def load_quarter(entry: dict, cache_dir: Path, refresh: bool) -> tuple[list[dict], list[dict], dict]:
    ano_mes = int(entry["dt"])
    files = entry["files"]
    info_name = _find_file(files, f"info{ano_mes}.json")
    cad_name = _find_file(files, f"cadastro{ano_mes}_{TIPO_PRUDENCIAL}.json")
    info_rows = load_json(arquivo_url(info_name), cache_dir / cache_name(info_name), refresh)
    cadastro = load_json(arquivo_url(cad_name), cache_dir / cache_name(cad_name), refresh)
    if not isinstance(info_rows, list) or not isinstance(cadastro, list):
        raise RuntimeError(f"cadastro ou dicionário inesperado em {ano_mes}")

    reports = prudential_reports(files)
    spec = resolve_fields(reports, info_rows)
    sr_index = identity_index(reports, info_rows, "sr")
    if sr_index is None:
        raise RuntimeError(f"coluna SR não encontrada no cadastro de {ano_mes}")
    areas = sorted({item["area"] for item in spec.values()})
    indexes: dict[int, dict[str, dict[int, float]]] = {}
    for area in areas:
        dados_name = _find_file(files, f"dados{ano_mes}_{area}.json")
        print(f"  baixando área {area} de {ano_mes}", flush=True)
        payload = load_json(arquivo_url(dados_name), cache_dir / cache_name(dados_name), refresh)
        if int(payload.get("id")) != area:
            raise RuntimeError(f"área {payload.get('id')} no arquivo {dados_name}, esperava {area}")
        wanted = {item["lid"] for item in spec.values() if item["area"] == area}
        index: dict[str, dict[int, float]] = {}
        for row in payload.get("values") or []:
            cells: dict[int, float] = {}
            for cell in row.get("v") or []:
                lid = int(cell.get("i"))
                if lid in wanted:
                    number = _as_float(cell.get("v"))
                    if number is not None:
                        cells[lid] = number
            if cells:
                index[str(row.get("e"))] = cells
        indexes[area] = index

    capital = spec["indice_basileia"]
    meta = {
        "ano_mes": ano_mes,
        "ge": capital.get("ge"),
        "entrega_ate": _parse_ge(capital.get("ge")),
    }
    rows: list[dict] = []
    matched = 0
    for inst in cadastro:
        tcb = str(inst.get("c3") or "")
        if tcb not in TCB_INCLUIDOS:
            continue
        code = str(inst.get("c0"))
        record = {
            "cod_inst": code,
            "ano_mes": ano_mes,
            "nome": (inst.get("c2") or "").strip(),
            "tcb": tcb,
            "td": inst.get("c4") or "",
            "td_descricao": inst.get("c5") or "",
            "tc": str(inst.get("c6") or ""),
            "tc_descricao": inst.get("c7") or "",
            "uf": inst.get("c10") or "",
            "municipio": inst.get("c11") or "",
            "sr": str(inst.get(f"c{sr_index}") or "").strip(),
            "codigo_auxiliar": str(inst.get("c33") or ""),
        }
        found_any = False
        for field, source in spec.items():
            value = indexes.get(source["area"], {}).get(code, {}).get(source["lid"])
            record[field] = value
            found_any = found_any or value is not None
        if found_any:
            matched += 1
        rows.append(record)
    meta["n_cadastro_recorte"] = len(rows)
    meta["n_com_algum_valor"] = matched
    field_rows = [dict(item, ano_mes=ano_mes) for item in spec.values()]
    print(
        f"  {ano_mes}: {len(rows)} instituições no recorte, {matched} com algum valor",
        flush=True,
    )
    return rows, field_rows, meta


def _pct(ratio: float | None) -> float | None:
    if ratio is None:
        return None
    return ratio * 100.0


def derive(rows: list[dict]) -> list[dict]:
    by_key = {(row["cod_inst"], row["ano_mes"]): row for row in rows}
    derived: list[dict] = []
    for row in rows:
        prev = by_key.get((row["cod_inst"], previous_quarter(row["ano_mes"])))
        lucro_q = quarterly_profit(
            row["ano_mes"],
            row.get("lucro_liquido"),
            None if prev is None else prev.get("lucro_liquido"),
        )
        liquidez = liquidity_proxy(
            row.get("disponibilidades"),
            row.get("aplicacoes_interfinanceiras"),
            row.get("depositos"),
        )
        roe = return_on_equity(lucro_q, row.get("patrimonio_liquido"))
        crescimento = deposit_growth(
            row.get("depositos"),
            None if prev is None else prev.get("depositos"),
        )
        peso = deposit_weight(row.get("depositos"), row.get("ativo_total"))
        item = dict(row)
        item.update(
            {
                "lucro_trimestre": lucro_q,
                "indice_basileia_pct": _pct(row.get("indice_basileia")),
                "indice_imobilizacao_pct": _pct(row.get("indice_imobilizacao")),
                "liquidez_pct": _pct(liquidez),
                "roe_pct": _pct(roe),
                "crescimento_depositos_pct": _pct(crescimento),
                "peso_depositos_pct": _pct(peso),
            }
        )
        derived.append(item)
    return derived


def add_percentiles(rows: list[dict]) -> None:
    grouped: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        segment = row.get("sr") or ""
        if not segment:
            continue
        for indicator, column in INDICADOR_DE_CAMPO.items():
            if row.get(column) is not None:
                grouped[(row["ano_mes"], segment, indicator)].append(row)
    for (_ano, _segment, indicator), members in grouped.items():
        column = INDICADOR_DE_CAMPO[indicator]
        population = [member[column] for member in members]
        for member in members:
            percent, sample = percentile_leq(member[column], population)
            member[f"p_{indicator}"] = percent
            member[f"n_{indicator}"] = sample
    for row in rows:
        for indicator in INDICADOR_DE_CAMPO:
            row.setdefault(f"p_{indicator}", None)
            row.setdefault(f"n_{indicator}", 0)


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


def sanity_checks(rows: list[dict], quarters: list[int]) -> dict:
    latest = quarters[-1]
    latest_rows = [row for row in rows if row["ano_mes"] == latest]
    with_asset = [row["ativo_total"] for row in latest_rows if row.get("ativo_total")]
    with_basel = [
        row["indice_basileia_pct"]
        for row in latest_rows
        if row.get("indice_basileia_pct") is not None and row.get("tcb") == "b1"
    ]
    if not with_asset or max(with_asset) < 1e12:
        raise RuntimeError("ativo total máximo abaixo de R$ 1 tri: unidade monetária suspeita")
    if not with_basel or not any(8 <= value <= 40 for value in with_basel):
        raise RuntimeError("Índice de Basileia de bancos b1 fora da faixa esperada de 8% a 40%")

    def assets(ano_mes: int) -> dict[str, float]:
        return {
            row["cod_inst"]: row["ativo_total"]
            for row in rows
            if row["ano_mes"] == ano_mes and row.get("ativo_total")
        }

    ratio = None
    if 202412 in quarters and 202503 in quarters:
        old = assets(202412)
        new = assets(202503)
        ratios = [new[code] / old[code] for code in old.keys() & new.keys() if old[code] > 0]
        ratio = _median(ratios)
        if ratio is None or not (0.5 <= ratio <= 2.5):
            raise RuntimeError(
                f"quebra de escala entre 202412 e 202503: mediana da razão de ativo = {ratio}"
            )
    covered = sum(1 for row in latest_rows if row.get("ativo_total") is not None)
    if covered < 0.7 * max(len(latest_rows), 1):
        raise RuntimeError("menos de 70% do recorte tem ativo total na última data-base")
    return {
        "ativo_max_ultima_base": max(with_asset),
        "basileia_b1_mediana_ultima_base": _median(with_basel),
        "razao_mediana_ativo_202503_sobre_202412": ratio,
        "n_ultima_base": len(latest_rows),
        "n_com_ativo_ultima_base": covered,
        "n_com_basileia_b1_ultima_base": len(with_basel),
    }


def write_db(
    path: Path,
    rows: list[dict],
    fields: list[dict],
    quarters_meta: list[dict],
    probe: dict,
    checks: dict,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(path)
    try:
        conn.executescript(
            """
            CREATE TABLE instituicoes (
                cod_inst TEXT PRIMARY KEY,
                nome TEXT NOT NULL,
                tcb TEXT NOT NULL,
                td TEXT,
                td_descricao TEXT,
                tc TEXT,
                tc_descricao TEXT,
                uf TEXT,
                municipio TEXT,
                sr TEXT,
                codigo_auxiliar TEXT
            );
            CREATE TABLE observacoes (
                cod_inst TEXT NOT NULL,
                ano_mes INTEGER NOT NULL,
                sr TEXT,
                tcb TEXT,
                ativo_total REAL,
                disponibilidades REAL,
                aplicacoes_interfinanceiras REAL,
                depositos REAL,
                patrimonio_liquido REAL,
                lucro_liquido REAL,
                lucro_trimestre REAL,
                indice_basileia_pct REAL,
                indice_imobilizacao_pct REAL,
                liquidez_pct REAL,
                roe_pct REAL,
                crescimento_depositos_pct REAL,
                peso_depositos_pct REAL,
                p_basileia REAL,
                n_basileia INTEGER,
                p_imobilizacao REAL,
                n_imobilizacao INTEGER,
                p_liquidez REAL,
                n_liquidez INTEGER,
                p_lucro REAL,
                n_lucro INTEGER,
                p_roe REAL,
                n_roe INTEGER,
                p_crescimento_depositos REAL,
                n_crescimento_depositos INTEGER,
                p_ativo REAL,
                n_ativo INTEGER,
                p_peso_depositos REAL,
                n_peso_depositos INTEGER,
                PRIMARY KEY (cod_inst, ano_mes)
            );
            CREATE TABLE datas_base (
                ano_mes INTEGER PRIMARY KEY,
                ge TEXT,
                entrega_ate TEXT,
                n_cadastro_recorte INTEGER,
                n_com_algum_valor INTEGER
            );
            CREATE TABLE campos (
                ano_mes INTEGER NOT NULL,
                campo TEXT NOT NULL,
                relatorio TEXT,
                relatorio_id INTEGER,
                nome_coluna TEXT,
                lid INTEGER,
                area INTEGER,
                ifd INTEGER,
                ge TEXT,
                PRIMARY KEY (ano_mes, campo)
            );
            CREATE TABLE meta (
                chave TEXT PRIMARY KEY,
                valor TEXT NOT NULL
            );
            CREATE INDEX idx_obs_base ON observacoes (ano_mes);
            """
        )
        latest_name: dict[str, dict] = {}
        for row in sorted(rows, key=lambda item: item["ano_mes"]):
            latest_name[row["cod_inst"]] = row
        conn.executemany(
            """
            INSERT INTO instituicoes (
                cod_inst, nome, tcb, td, td_descricao, tc, tc_descricao,
                uf, municipio, sr, codigo_auxiliar
            ) VALUES (
                :cod_inst, :nome, :tcb, :td, :td_descricao, :tc, :tc_descricao,
                :uf, :municipio, :sr, :codigo_auxiliar
            )
            """,
            list(latest_name.values()),
        )
        obs_columns = [
            "cod_inst",
            "ano_mes",
            "sr",
            "tcb",
            "ativo_total",
            "disponibilidades",
            "aplicacoes_interfinanceiras",
            "depositos",
            "patrimonio_liquido",
            "lucro_liquido",
            "lucro_trimestre",
            "indice_basileia_pct",
            "indice_imobilizacao_pct",
            "liquidez_pct",
            "roe_pct",
            "crescimento_depositos_pct",
            "peso_depositos_pct",
            "p_basileia",
            "n_basileia",
            "p_imobilizacao",
            "n_imobilizacao",
            "p_liquidez",
            "n_liquidez",
            "p_lucro",
            "n_lucro",
            "p_roe",
            "n_roe",
            "p_crescimento_depositos",
            "n_crescimento_depositos",
            "p_ativo",
            "n_ativo",
            "p_peso_depositos",
            "n_peso_depositos",
        ]
        conn.executemany(
            f"INSERT INTO observacoes ({', '.join(obs_columns)}) VALUES ({', '.join(':' + c for c in obs_columns)})",
            rows,
        )
        conn.executemany(
            """
            INSERT INTO datas_base (ano_mes, ge, entrega_ate, n_cadastro_recorte, n_com_algum_valor)
            VALUES (:ano_mes, :ge, :entrega_ate, :n_cadastro_recorte, :n_com_algum_valor)
            """,
            quarters_meta,
        )
        conn.executemany(
            """
            INSERT INTO campos (ano_mes, campo, relatorio, relatorio_id, nome_coluna, lid, area, ifd, ge)
            VALUES (:ano_mes, :campo, :relatorio, :relatorio_id, :nome_coluna, :lid, :area, :ifd, :ge)
            """,
            fields,
        )
        built_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        meta = {
            "construido_em": built_at,
            "fonte": "IF.data / Banco Central do Brasil",
            "tipo_instituicao": str(TIPO_PRUDENCIAL),
            "tcb_incluidos": ",".join(TCB_INCLUIDOS),
            "odata": json.dumps(probe, ensure_ascii=False),
            "checagens": json.dumps(checks, ensure_ascii=False),
            "unidade_monetaria": "BRL (JSON do IF.data em reais; a tela oficial divide por 1000)",
            "unidade_indices": "percentual já multiplicado por 100",
        }
        conn.executemany("INSERT INTO meta (chave, valor) VALUES (?, ?)", list(meta.items()))
        conn.commit()
    finally:
        conn.close()


def coverage_summary(rows: list[dict], quarters: list[int]) -> dict:
    latest = [row for row in rows if row["ano_mes"] == quarters[-1]]

    def count_by(key: str) -> dict[str, int]:
        found: dict[str, int] = defaultdict(int)
        for row in latest:
            found[row.get(key) or ""] += 1
        return dict(sorted(found.items()))

    filled = {}
    for indicator, column in INDICADOR_DE_CAMPO.items():
        filled[indicator] = sum(1 for row in latest if row.get(column) is not None)
    return {
        "datas_base": quarters,
        "n_instituicoes": len({row["cod_inst"] for row in rows}),
        "n_observacoes": len(rows),
        "n_ultima_base": len(latest),
        "por_tcb_ultima_base": count_by("tcb"),
        "por_sr_ultima_base": count_by("sr"),
        "preenchidos_ultima_base": filled,
    }


def build(quarters: int, db_path: Path, cache_dir: Path, refresh: bool) -> dict:
    print("lendo catálogos do IF.data", flush=True)
    catalog = load_catalogs(cache_dir, refresh=refresh)
    selected = catalog[-quarters:]
    selected_ids = [int(item["dt"]) for item in selected]
    print(f"datas-base: {selected_ids}", flush=True)
    print("consultando OData (pode falhar; os valores vêm do REST do IF.data)", flush=True)
    probe = probe_odata(selected_ids[-1])
    for check in probe["checks"]:
        print(f"  OData {check['nome']}: HTTP {check.get('http')}", flush=True)

    all_rows: list[dict] = []
    all_fields: list[dict] = []
    metas: list[dict] = []
    for entry in selected:
        print(f"data-base {entry['dt']}", flush=True)
        rows, fields, meta = load_quarter(entry, cache_dir, refresh)
        all_rows.extend(rows)
        all_fields.extend(fields)
        metas.append(meta)

    print("calculando indicadores e percentis", flush=True)
    derived = derive(all_rows)
    add_percentiles(derived)
    checks = sanity_checks(derived, selected_ids)
    summary = coverage_summary(derived, selected_ids)
    summary["checagens"] = checks
    summary["odata_valores_disponiveis"] = probe["valores_disponiveis"]
    summary["odata_http"] = {item["nome"]: item.get("http") for item in probe["checks"]}
    write_db(db_path, derived, all_fields, metas, probe, checks)
    summary_path = db_path.parent / "build_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    print(f"sqlite: {db_path}", flush=True)
    return summary


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Baixa o IF.data e grava os indicadores em SQLite.")
    parser.add_argument("--quarters", type=int, default=8, help="Quantidade de datas-base, da mais recente para trás.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--refresh", action="store_true", help="Ignora o cache local e baixa de novo.")
    args = parser.parse_args(argv)
    if args.quarters < 4 or args.quarters > 12:
        parser.error("--quarters precisa ficar entre 4 e 12 neste protótipo")
    build(args.quarters, args.db, args.cache, args.refresh)


if __name__ == "__main__":
    main()
