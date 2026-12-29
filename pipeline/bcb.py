"""Cliente das APIs públicas do Banco Central para o IF.data.

O portal de dados abertos aponta o serviço OData
``olinda.bcb.gov.br/olinda/servico/IFDATA``. Em outubro de 2026,
``ListaDeRelatorio`` responde, mas ``IfDataCadastro`` e ``IfDataValores``
devolvem HTTP 500. Os números vêm da API que o próprio site IF.data usa
(``www3.bcb.gov.br/ifdata/rest``), o mesmo conjunto público.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from pipeline.definitions import FONTE_ODATA, REST_2000, REST_2025, REST_ARQUIVOS

USER_AGENT = "RadarEmissores/0.1 (estudo pessoal; dados publicos IF.data)"
CATALOGS = (REST_2000, REST_2025)


class BcbError(RuntimeError):
    pass


def _request(url: str, timeout: int, max_bytes: int | None) -> tuple[int, bytes]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json, text/plain, */*"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            status = getattr(response, "status", 200)
            if max_bytes is None:
                return status, response.read()
            return status, response.read(max_bytes)
    except urllib.error.HTTPError as exc:
        body = exc.read(4000)
        raise BcbError(f"HTTP {exc.code} em {url}: {body[:300]!r}") from exc


def fetch_bytes(url: str, cache: Path | None, timeout: int = 180, refresh: bool = False) -> bytes:
    if cache is not None and cache.exists() and not refresh:
        return cache.read_bytes()
    last_error: Exception | None = None
    for attempt in range(4):
        try:
            _status, payload = _request(url, timeout=timeout, max_bytes=None)
            if cache is not None:
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_bytes(payload)
            return payload
        except (BcbError, urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            time.sleep(1.5 * (attempt + 1))
    raise BcbError(f"falha ao baixar {url}: {last_error}")


def load_json(url: str, cache: Path | None, refresh: bool = False) -> object:
    raw = fetch_bytes(url, cache, refresh=refresh)
    try:
        return json.loads(raw.decode("utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise BcbError(f"JSON inválido em {url}: {exc}") from exc


def arquivo_url(nome_arquivo: str) -> str:
    return REST_ARQUIVOS + "?nomeArquivo=" + urllib.parse.quote(nome_arquivo, safe="")


def cache_name(nome_arquivo: str) -> str:
    return nome_arquivo.replace("/", "__")


def probe_odata(ano_mes: int, timeout: int = 40) -> dict:
    """Registra o que o serviço OData responde. Não baixa a base inteira."""
    checks = []

    def one(name: str, url: str) -> None:
        try:
            status, payload = _request(url, timeout=timeout, max_bytes=200_000)
            snippet = payload[:180].decode("utf-8", errors="replace")
            checks.append({"nome": name, "url": url, "http": status, "amostra": snippet})
        except BcbError as exc:
            message = str(exc)
            http = None
            if "HTTP " in message:
                try:
                    http = int(message.split("HTTP ", 1)[1].split(" ", 1)[0])
                except ValueError:
                    http = None
            checks.append({"nome": name, "url": url, "http": http, "erro": message[:400]})

    one("ListaDeRelatorio", f"{FONTE_ODATA}ListaDeRelatorio()?$format=json")
    one(
        "IfDataCadastro",
        f"{FONTE_ODATA}IfDataCadastro(AnoMes={int(ano_mes)})?$top=1&$format=json",
    )
    one(
        "IfDataValores",
        (
            f"{FONTE_ODATA}IfDataValores(AnoMes={int(ano_mes)},TipoInstituicao=1,Relatorio='1')"
            "?$top=1&$format=json"
        ),
    )
    valores_ok = any(item["nome"] == "IfDataValores" and item.get("http") == 200 for item in checks)
    return {
        "ano_mes_testado": int(ano_mes),
        "valores_disponiveis": valores_ok,
        "checks": checks,
    }


def load_catalogs(cache_dir: Path, refresh: bool = False) -> list[dict]:
    merged: dict[int, dict] = {}
    for url in CATALOGS:
        cache = cache_dir / (cache_name(url) + ".json")
        payload = load_json(url, cache, refresh=refresh)
        if not isinstance(payload, list):
            raise BcbError(f"catálogo inesperado em {url}")
        for item in payload:
            merged[int(item["dt"])] = item
    return [merged[key] for key in sorted(merged)]
