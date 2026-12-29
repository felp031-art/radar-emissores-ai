"""Gráficos SVG sem dependência externa. A cor distingue a série, não a qualidade."""

from __future__ import annotations

from xml.sax.saxutils import escape

from app.formatting import format_brl, format_num, format_pct


def _format_axis(value: float, unidade: str) -> str:
    if unidade == "brl":
        return format_brl(value)
    if unidade == "indice":
        return format_num(value, 1)
    return format_pct(value, 1)


def _segments(points: list[tuple[float, float | None]]) -> list[list[tuple[float, float]]]:
    segments: list[list[tuple[float, float]]] = []
    current: list[tuple[float, float]] = []
    for x, y in points:
        if y is None:
            if current:
                segments.append(current)
                current = []
            continue
        current.append((x, y))
    if current:
        segments.append(current)
    return segments


def line_chart(
    series: list[dict],
    unidade: str,
    width: int = 720,
    height: int = 240,
) -> str:
    """series: [{nome, cor, pontos: [{rotulo, valor}]}] com o mesmo eixo x."""
    if not series or not series[0]["pontos"]:
        return ""
    labels = [point["rotulo"] for point in series[0]["pontos"]]
    values = [point["valor"] for item in series for point in item["pontos"] if point["valor"] is not None]
    pad_l, pad_r, pad_t, pad_b = 72, 16, 16, 36
    inner_w = width - pad_l - pad_r
    inner_h = height - pad_t - pad_b
    n = len(labels)
    if n == 1:
        xs = [pad_l + inner_w / 2]
    else:
        xs = [pad_l + inner_w * i / (n - 1) for i in range(n)]

    if not values:
        ymin, ymax = 0.0, 1.0
    else:
        ymin, ymax = min(values), max(values)
        if ymin == ymax:
            span = abs(ymin) * 0.05 or 1.0
            ymin -= span
            ymax += span
        else:
            pad = (ymax - ymin) * 0.12
            ymin -= pad
            ymax += pad

    def y_of(value: float) -> float:
        return pad_t + inner_h * (1 - (value - ymin) / (ymax - ymin))

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="chart" role="img">',
        f'<line x1="{pad_l}" y1="{pad_t + inner_h}" x2="{width - pad_r}" y2="{pad_t + inner_h}" class="chart-axis"/>',
    ]
    for tick, y in ((ymax, y_of(ymax)), (ymin, y_of(ymin))):
        parts.append(
            f'<text x="{pad_l - 8}" y="{y + 4}" text-anchor="end" class="chart-label">{escape(_format_axis(tick, unidade))}</text>'
        )
        parts.append(
            f'<line x1="{pad_l}" y1="{y}" x2="{width - pad_r}" y2="{y}" class="chart-grid"/>'
        )
    for x, label in zip(xs, labels):
        parts.append(
            f'<text x="{x}" y="{height - 12}" text-anchor="middle" class="chart-label">{escape(label)}</text>'
        )
    for item in series:
        coords = [(xs[i], point["valor"]) for i, point in enumerate(item["pontos"]) if i < len(xs)]
        color = item["cor"]
        for segment in _segments(coords):
            path = " ".join(f"{x:.1f},{y_of(y):.1f}" for x, y in segment)
            parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="2" points="{path}"/>')
            for x, y in segment:
                parts.append(f'<circle cx="{x:.1f}" cy="{y_of(y):.1f}" r="3.2" fill="{color}"/>')
    parts.append("</svg>")
    return "".join(parts)


def sparkline(points: list[float | None], width: int = 220, height: int = 42) -> str:
    usable = [value for value in points if value is not None]
    if len(usable) < 2:
        return ""
    ymin, ymax = min(usable), max(usable)
    if ymin == ymax:
        ymin -= 1
        ymax += 1
    pad = 4
    n = len(points)

    def x_of(index: int) -> float:
        if n == 1:
            return width / 2
        return pad + (width - 2 * pad) * index / (n - 1)

    def y_of(value: float) -> float:
        return pad + (height - 2 * pad) * (1 - (value - ymin) / (ymax - ymin))

    coords = [(x_of(i), value) for i, value in enumerate(points)]
    parts = [f'<svg viewBox="0 0 {width} {height}" class="spark" aria-hidden="true">']
    for segment in _segments(coords):
        path = " ".join(f"{x:.1f},{y_of(y):.1f}" for x, y in segment)
        parts.append(f'<polyline fill="none" stroke="currentColor" stroke-width="1.6" points="{path}"/>')
    parts.append("</svg>")
    return "".join(parts)
