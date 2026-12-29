"""Formatação pt-BR. Não classifica o número."""

from __future__ import annotations

MONTHS = {3: "mar", 6: "jun", 9: "set", 12: "dez"}


def label_anomes(ano_mes: int | None) -> str:
    if ano_mes is None:
        return "—"
    year, month = divmod(int(ano_mes), 100)
    return f"{MONTHS.get(month, f'{month:02d}')}/{year}"


def _pt(number: float, digits: int) -> str:
    text = f"{number:,.{digits}f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".")


def format_brl(value: float | None) -> str:
    if value is None:
        return "—"
    sign = "−" if value < 0 else ""
    magnitude = abs(value)
    if magnitude >= 1e12:
        return f"{sign}R$ {_pt(magnitude / 1e12, 2)} tri"
    if magnitude >= 1e9:
        return f"{sign}R$ {_pt(magnitude / 1e9, 2)} bi"
    if magnitude >= 1e6:
        return f"{sign}R$ {_pt(magnitude / 1e6, 1)} mi"
    return f"{sign}R$ {_pt(magnitude, 0)}"


def format_pct(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "—"
    sign = "−" if value < 0 else ""
    return f"{sign}{_pt(abs(value), digits)}%"


def format_date(value: object) -> str:
    if value is None or value == "":
        return "—"
    text = str(value).strip()
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        return f"{text[8:10]}/{text[5:7]}/{text[0:4]}"
    return text


def format_num(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "—"
    sign = "−" if value < 0 else ""
    return f"{sign}{_pt(abs(float(value)), digits)}"


def format_int(value: float | None) -> str:
    if value is None:
        return "—"
    return _pt(float(value), 0)


def format_percentil(value: float | None) -> str | None:
    if value is None:
        return None
    return f"{value:.0f}"


def frase_percentil(nome: str, percentil: float | None, amostra: int | None, segmento: str, data_base: str) -> str | None:
    if percentil is None or not segmento:
        return None
    return (
        f"{percentil:.0f}% das instituições do segmento {segmento} na data-base {data_base} "
        f"têm {nome} menor ou igual a este. Amostra: {amostra or 0} instituições."
    )
