import pytest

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


def test_previous_quarter_crosses_year():
    assert previous_quarter(202503) == 202412
    assert previous_quarter(202506) == 202503
    assert previous_quarter(202509) == 202506
    assert previous_quarter(202512) == 202509


def test_quarterly_profit_follows_ifdata_semester():
    assert quarterly_profit(202503, 4, None) == 4
    assert quarterly_profit(202509, 5, 99) == 5
    assert quarterly_profit(202506, 10, 4) == 6
    assert quarterly_profit(202512, 9, 5) == 4
    assert quarterly_profit(202506, 10, None) is None
    assert quarterly_profit(202503, None, 4) is None


def test_ratios_blank_when_denominator_is_not_positive():
    assert liquidity_proxy(10, 20, 100) == 0.3
    assert liquidity_proxy(10, 20, 0) is None
    assert liquidity_proxy(None, 20, 100) is None
    assert return_on_equity(5, 100) == 0.05
    assert return_on_equity(5, 0) is None
    assert return_on_equity(None, 100) is None
    assert deposit_growth(110, 100) == pytest.approx(0.1)
    assert deposit_growth(110, 0) is None
    assert deposit_weight(25, 100) == 0.25
    assert deposit_weight(25, None) is None


def test_percentile_is_share_less_or_equal():
    percent, sample = percentile_leq(3, [1, 2, 3, 4])
    assert sample == 4
    assert percent == 75
    assert percentile_leq(None, [1, 2]) == (None, 2)
    assert percentile_leq(1, []) == (None, 0)


def test_column_labels_drop_formula_suffix():
    assert clean_label("Índice de Basileia \n(n) = (e) / (j)") == "indice de basileia"
    assert clean_label("Depósitos \n(a)") == "depositos"
    assert clean_label("Depósitos à Vista \n(a1)") == "depositos a vista"
    assert clean_label("Ativo Total \n(k) = (a) + (b)") == "ativo total"
    assert clean_report("Demonstração de Resultado") == "demonstracao de resultado"
