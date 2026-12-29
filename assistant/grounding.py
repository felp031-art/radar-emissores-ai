"""Checks that every figure in an answer came from a tool.

A figure passes when a value returned by a tool, rounded to the precision the answer
used, gives the same number: 15.3516 supports "15,35%" and "15,4%", but not "15,5%".
"""

from __future__ import annotations

import re
from collections.abc import Iterable

_SCALE = {
    "mil": 1e3, "thousand": 1e3,
    "mi": 1e6, "milhao": 1e6, "milhão": 1e6, "milhoes": 1e6, "milhões": 1e6, "million": 1e6,
    "bi": 1e9, "bilhao": 1e9, "bilhão": 1e9, "bilhoes": 1e9, "bilhões": 1e9, "billion": 1e9,
    "tri": 1e12, "trilhao": 1e12, "trilhão": 1e12, "trilhoes": 1e12, "trilhões": 1e12, "trillion": 1e12,
}
_FIGURE = re.compile(
    r"(?<![\w/.,])(?P<money>R\$\s*)?(?P<sign>[-−])?(?P<number>\d+(?:[.,]\d+)*)"
    r"(?:\s*(?P<scale>" + "|".join(sorted(_SCALE, key=len, reverse=True)) + r")\b)?\s*(?P<percent>%)?",
    re.I,
)


def _parse(text: str) -> tuple[float, int]:
    """Value and decimal places. Accepts 1.234,5 and 1,234.5."""
    last = max(text.rfind(","), text.rfind("."))
    if last < 0:
        return float(text), 0
    separator, decimals = text[last], len(text) - last - 1
    other = "." if separator == "," else ","
    if text.count(separator) > 1 or (decimals == 3 and other not in text and text[:last].lstrip("0")):
        return float(re.sub(r"[.,]", "", text)), 0
    return float(text[:last].replace(other, "").replace(separator, "") + "." + text[last + 1 :]), decimals


def figures(answer: str) -> list[tuple[str, float, float]]:
    """(text, value, tolerance) for each percentage, amount in reais or scaled number."""
    found = []
    for match in _FIGURE.finditer(answer):
        if not (match["money"] or match["percent"] or match["scale"]):
            continue
        value, decimals = _parse(match["number"])
        scale = _SCALE[match["scale"].lower()] if match["scale"] else 1.0
        sign = -1 if match["sign"] else 1
        found.append((match.group().strip(), sign * value * scale, 0.5 * 10**-decimals * scale))
    return found


def numbers(payload: object) -> Iterable[float]:
    if isinstance(payload, bool) or payload is None:
        return
    if isinstance(payload, (int, float)):
        yield float(payload)
    elif isinstance(payload, dict):
        for value in payload.values():
            yield from numbers(value)
    elif isinstance(payload, list):
        for value in payload:
            yield from numbers(value)
    elif isinstance(payload, str):
        for _, value, _ in figures(payload):
            yield value


def unsupported(answer: str, tool_results: list[dict]) -> list[str]:
    known = [abs(n) for result in tool_results for n in numbers(result)]
    return [
        text
        for text, value, tolerance in figures(answer)
        if not any(abs(abs(value) - n) <= tolerance * 1.0001 for n in known)
    ]
