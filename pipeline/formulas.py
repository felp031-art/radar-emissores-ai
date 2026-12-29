"""Contas derivadas. Funções puras, testadas sem rede."""

from __future__ import annotations


def previous_quarter(ano_mes: int) -> int:
    year, month = divmod(int(ano_mes), 100)
    if month == 3:
        return (year - 1) * 100 + 12
    if month in (6, 9, 12):
        return year * 100 + (month - 3)
    raise ValueError(f"data-base fora do calendário trimestral: {ano_mes}")


def quarterly_profit(
    ano_mes: int,
    lucro_publicado: float | None,
    lucro_trimestre_anterior: float | None,
) -> float | None:
    """Isola o trimestre a partir da convenção semestral do IF.data.

    Março e setembro já são um trimestre. Junho e dezembro são semestres,
    então subtraímos a data-base anterior (março ou setembro).
    """
    if lucro_publicado is None:
        return None
    month = int(ano_mes) % 100
    if month in (3, 9):
        return float(lucro_publicado)
    if month in (6, 12):
        if lucro_trimestre_anterior is None:
            return None
        return float(lucro_publicado) - float(lucro_trimestre_anterior)
    raise ValueError(f"data-base fora do calendário trimestral: {ano_mes}")


def _ratio(numer: float | None, denom: float | None) -> float | None:
    if numer is None or denom is None or denom <= 0:
        return None
    return float(numer) / float(denom)


def liquidity_proxy(
    disponibilidades: float | None,
    aplicacoes: float | None,
    depositos: float | None,
) -> float | None:
    if disponibilidades is None or aplicacoes is None:
        return None
    return _ratio(disponibilidades + aplicacoes, depositos)


def return_on_equity(lucro_trimestre: float | None, patrimonio_liquido: float | None) -> float | None:
    return _ratio(lucro_trimestre, patrimonio_liquido)


def deposit_growth(atual: float | None, anterior: float | None) -> float | None:
    if atual is None or anterior is None or anterior <= 0:
        return None
    return float(atual) / float(anterior) - 1.0


def deposit_weight(depositos: float | None, ativo_total: float | None) -> float | None:
    return _ratio(depositos, ativo_total)


def percentile_leq(value: float | None, population: list[float]) -> tuple[float | None, int]:
    """Percentil empírico: 100 × (quantos valores são ≤ este) / n.

    A própria observação entra na população. Não é uma nota.
    """
    n = len(population)
    if value is None or n == 0:
        return None, n
    below_or_equal = sum(1 for item in population if item <= value)
    return 100.0 * below_or_equal / n, n
