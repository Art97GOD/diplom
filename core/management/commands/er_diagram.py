"""Генерация ER-диаграммы базы данных по моделям приложения core.

Создаёт:
  docs/ER_DIAGRAM.md   - описание в формате Mermaid (для GitHub/документации);
  docs/er_diagram.html - автономная SVG-схема (открывается офлайн, для отчёта).
"""
from html import escape
from pathlib import Path

from django.apps import apps
from django.core.management.base import BaseCommand
from django.db import models


def _field_type(field):
    if isinstance(field, models.ForeignKey):
        return "FK"
    return field.get_internal_type().replace("Field", "")


def _mermaid_type(field):
    name = _field_type(field)
    mapping = {
        "Char": "string", "Text": "text", "Date": "date", "DateTime": "datetime",
        "Boolean": "bool", "PositiveSmallInteger": "int", "BigAuto": "bigint",
        "Auto": "int", "File": "string", "URL": "string", "FK": "int",
    }
    return mapping.get(name, name.lower())


class Command(BaseCommand):
    help = "Формирует ER-диаграмму моделей (Mermaid + автономный HTML/SVG)"

    def add_arguments(self, parser):
        parser.add_argument("--output", default="", help="Папка для файлов (по умолчанию docs в корне проекта)")

    def handle(self, *args, **options):
        from django.conf import settings

        out_dir = Path(options["output"]) if options["output"] else Path(settings.BASE_DIR) / "docs"
        out_dir.mkdir(parents=True, exist_ok=True)
        app = apps.get_app_config("core")
        model_list = sorted(app.get_models(), key=lambda m: m._meta.model_name)

        # ---- Mermaid ----
        lines = ["# ER-диаграмма базы данных (приложение core)", "", "```mermaid", "erDiagram"]
        for model in model_list:
            table = model._meta.db_table
            lines.append(f"    {table} {{")
            for field in model._meta.fields:
                if isinstance(field, models.ForeignKey):
                    continue
                key = "PK" if field.primary_key else ("UK" if field.unique else "")
                lines.append(f"        {_mermaid_type(field)} {field.name} {key}")
            lines.append("    }")
        for model in model_list:
            for field in model._meta.fields:
                if isinstance(field, models.ForeignKey):
                    target = field.remote_field.model._meta.db_table
                    lines.append(f"    {target} ||--o{{ {model._meta.db_table} : {field.name}")
        lines += ["```", ""]
        md_path = out_dir / "ER_DIAGRAM.md"
        md_path.write_text("\n".join(lines), encoding="utf-8")

        # ---- Автономная HTML/SVG-схема ----
        col_count = 3
        box_w, box_h, col_gap, row_gap = 340, 250, 60, 40
        x0, y0 = 30, 30
        positions = {}
        for idx, model in enumerate(model_list):
            col = idx % col_count
            row = idx // col_count
            positions[model._meta.model_name] = (x0 + col * (box_w + col_gap), y0 + row * (box_h + row_gap))
        width = x0 * 2 + col_count * box_w + (col_count - 1) * col_gap
        height = y0 * 2 + ((len(model_list) + col_count - 1) // col_count) * (box_h + row_gap)

        svg = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" style="background:#f6f8fb">',
            '<defs><marker id="arr" markerWidth="9" markerHeight="9" refX="8" refY="4.5" orient="auto">'
            '<path d="M0,0 L9,4.5 L0,9 z" fill="#4a76a8"/></marker></defs>',
        ]
        # связи сначала (под карточками)
        for model in model_list:
            for field in model._meta.fields:
                if not isinstance(field, models.ForeignKey):
                    continue
                target = field.remote_field.model._meta.model_name
                src = model._meta.model_name
                if src not in positions or target not in positions or src == target:
                    continue
                sx, sy = positions[src]
                tx, ty = positions[target]
                p1 = (sx + box_w / 2, sy + box_h)
                p2 = (tx + box_w / 2, ty)
                mid_y = (p1[1] + p2[1]) / 2
                svg.append(
                    f'<path d="M {p1[0]:.1f},{p1[1]:.1f} L {p1[0]:.1f},{mid_y:.1f} '
                    f'L {p2[0]:.1f},{mid_y:.1f} L {p2[0]:.1f},{p2[1]:.1f}" '
                    f'fill="none" stroke="#4a76a8" stroke-width="1.4" marker-end="url(#arr)" opacity="0.75"/>'
                )
        # карточки моделей
        for model in model_list:
            x, y = positions[model._meta.model_name]
            title = f"{model._meta.verbose_name} ({model._meta.db_table})"
            svg.append(
                f'<rect x="{x}" y="{y}" width="{box_w}" height="{box_h}" rx="6" '
                f'fill="#fff" stroke="#c8d5e5" stroke-width="1.2"/>'
            )
            svg.append(
                f'<rect x="{x}" y="{y}" width="{box_w}" height="30" rx="6" fill="#1f3a5f"/>'
            )
            svg.append(
                f'<text x="{x + 10}" y="{y + 20}" font-size="12.5" font-weight="bold" '
                f'font-family="DejaVu Sans, Arial" fill="#fff">{escape(title[:46])}</text>'
            )
            fy = y + 46
            for field in model._meta.fields[:11]:
                if isinstance(field, models.ForeignKey):
                    text = f"FK {field.name} -> {field.remote_field.model._meta.model_name}"
                    color = "#2d6cb5"
                else:
                    text = f"{_field_type(field):<20} {field.name}"
                    color = "#334155"
                svg.append(
                    f'<text x="{x + 10}" y="{fy}" font-size="10.5" '
                    f'font-family="DejaVu Sans Mono, monospace" fill="{color}">{escape(text[:48])}</text>'
                )
                fy += 17
            extra = len(model._meta.fields) - 11
            if extra > 0:
                svg.append(
                    f'<text x="{x + 10}" y="{fy}" font-size="10" font-family="DejaVu Sans, Arial" '
                    f'fill="#64748b">... и ещё {extra} полей</text>'
                )
        svg.append("</svg>")
        html = (
            '<!doctype html><html lang="ru"><head><meta charset="utf-8">'
            '<title>ER-диаграмма ВКР Трекер</title>'
            '<style>body{margin:0;padding:16px;background:#f6f8fb;font-family:"DejaVu Sans",Arial,sans-serif}'
            'h3{margin:0 0 12px;color:#1f3a5f}</style></head><body>'
            f'<h3>ER-диаграмма базы данных ({len(model_list)} таблиц, стрелки = ForeignKey)</h3>'
            + "".join(svg)
            + "</body></html>"
        )
        html_path = out_dir / "er_diagram.html"
        html_path.write_text(html, encoding="utf-8")
        self.stdout.write(self.style.SUCCESS(f"ER-диаграмма создана: {md_path}, {html_path}"))
