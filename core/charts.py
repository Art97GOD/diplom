"""Простые SVG-диаграммы без внешних JS-библиотек (работают офлайн и в PDF)."""
from html import escape


def horizontal_bars(items, color="#2d6cb5", label_width=250, row_height=30, empty_text="Данных нет"):
    """Горизонтальная столбчатая диаграмма.

    items: список кортежей (подпись, значение) или словарей
           {"label": ..., "value": ..., "color": ...}.
    """
    rows = []
    for item in items:
        if isinstance(item, dict):
            label = str(item.get("label", ""))
            value = float(item.get("value", 0) or 0)
            bar_color = item.get("color", color)
        else:
            label, value = str(item[0]), float(item[1] or 0)
            bar_color = color
        rows.append((label, value, bar_color))
    if not rows:
        return f'<div class="text-muted small">{escape(empty_text)}</div>'

    max_value = max(v for _, v, _ in rows) or 1
    chart_width = 420
    width = label_width + chart_width + 80
    height = len(rows) * row_height + 12
    parts = [
        f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" '
        f'role="img" aria-label="Диаграмма" xmlns="http://www.w3.org/2000/svg">'
    ]
    for i, (label, value, bar_color) in enumerate(rows):
        y = i * row_height + 8
        bar_len = round(chart_width * value / max_value)
        short = label[:38] + ("..." if len(label) > 38 else "")
        parts.append(
            f'<text x="6" y="{y + 14}" font-size="12" font-family="DejaVu Sans, Arial" fill="#334155">'
            f'{escape(short)}</text>'
        )
        parts.append(
            f'<rect x="{label_width}" y="{y + 2}" width="{chart_width}" height="16" rx="3" fill="#e9eef5"/>'
        )
        if bar_len > 0:
            parts.append(
                f'<rect x="{label_width}" y="{y + 2}" width="{bar_len}" height="16" rx="3" fill="{escape(bar_color)}"/>'
            )
        parts.append(
            f'<text x="{label_width + chart_width + 8}" y="{y + 14}" font-size="12" '
            f'font-family="DejaVu Sans, Arial" font-weight="bold" fill="#1f3a5f">{value:g}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def donut_chart(segments, size=150, empty_text="Данных нет"):
    """Кольцевая диаграмма с легендой.

    segments: список словарей {"label": ..., "value": ..., "color": ...}.
    """
    total = sum(float(s.get("value", 0) or 0) for s in segments)
    if total <= 0:
        return f'<div class="text-muted small">{escape(empty_text)}</div>'
    radius = 56
    circumference = 2 * 3.141592653589793 * radius
    parts = [
        f'<div class="d-flex align-items-center flex-wrap gap-4">'
        f'<svg width="{size}" height="{size}" viewBox="0 0 150 150" role="img" aria-label="Диаграмма статусов">'
        f'<circle cx="75" cy="75" r="{radius}" fill="none" stroke="#e9eef5" stroke-width="22"/>'
    ]
    offset = 0.0
    for seg in segments:
        value = float(seg.get("value", 0) or 0)
        if value <= 0:
            continue
        length = circumference * value / total
        dash = f"{length:.2f} {circumference - length:.2f}"
        parts.append(
            f'<circle cx="75" cy="75" r="{radius}" fill="none" stroke="{escape(seg.get("color", "#2d6cb5"))}" '
            f'stroke-width="22" stroke-dasharray="{dash}" stroke-dashoffset="{-offset:.2f}" '
            f'transform="rotate(-90 75 75)"/>'
        )
        offset += length
    parts.append(
        f'<text x="75" y="72" text-anchor="middle" font-size="22" font-weight="bold" '
        f'font-family="DejaVu Sans, Arial" fill="#1f3a5f">{total:g}</text>'
        f'<text x="75" y="90" text-anchor="middle" font-size="10" font-family="DejaVu Sans, Arial" '
        f'fill="#64748b">всего</text></svg>'
    )
    parts.append('<div class="small">')
    for seg in segments:
        parts.append(
            f'<div class="d-flex align-items-center gap-2 mb-1">'
            f'<span style="display:inline-block;width:12px;height:12px;border-radius:2px;'
            f'background:{escape(seg.get("color", "#2d6cb5"))}"></span>'
            f'<span>{escape(str(seg.get("label", "")))}: <strong>{float(seg.get("value", 0) or 0):g}</strong></span>'
            f'</div>'
        )
    parts.append("</div></div>")
    return "".join(parts)
