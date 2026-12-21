# -*- coding: utf-8 -*-
"""Rebuilds SCHEMATICS.md, the HTML gallery and content_summary.json.

Run:
  python pipeline/rebuild_catalog.py
"""

import collections
import subprocess
import sys
from pathlib import Path

import duckdb

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
CATALOG = BASE / "SCHEMATICS.md"


def build_catalog(rows):
    groups = collections.OrderedDict()
    for name, title, mtype, dsl_len, eid in rows:
        group = (mtype.split("/")[0].strip() or "Прочее")
        groups.setdefault(group, []).append((name or f"#{eid}", title, mtype, dsl_len))

    lines = [
        "# Каталог схем mini-wiki",
        "",
        f"Всего схем: **{len(rows)}**; из них с vector DSL: **{sum(1 for r in rows if r[3] > 0)}**.",
        "",
        "Схемы хранятся в `data/schematics.parquet`: DSL в `vector_dsl`, из него компилируются ANSI-арт и SVG.",
        "",
        "Визуальная галерея: `data/schematic_gallery.html` "
        "(генерируется `python gui\\schematic_gallery.py --open`).",
        "",
    ]
    for group, items in groups.items():
        lines += [f"## {group} ({len(items)})", "", "| Статья | Схема | Тип | DSL |", "|---|---|---|---:|"]
        for name, title, mtype, dsl_len in items:
            safe = lambda value: str(value).replace("|", "\\|")  # noqa: E731
            dsl = f"{dsl_len} Б" if dsl_len else "—"
            lines.append(f"| {safe(name)} | {safe(title)} | {safe(mtype)} | {dsl} |")
        lines.append("")
    return "\n".join(lines)


def main():
    con = duckdb.connect()
    rows = con.sql(
        f"""
        SELECT e.name, s.title, coalesce(s.mechanism_type, ''),
               length(coalesce(s.vector_dsl, '')), s.entity_id
        FROM '{DATA / 'schematics.parquet'}' s
        LEFT JOIN '{DATA / 'entities.parquet'}' e ON e.id = s.entity_id
        ORDER BY s.mechanism_type, s.title
        """
    ).fetchall()
    con.close()

    CATALOG.write_text(build_catalog(rows), encoding="utf-8")
    print(f"Каталог: {CATALOG} ({len(rows)} схем)")

    for script in ("gui/schematic_gallery.py", "pipeline/update_content_summary.py"):
        subprocess.run([sys.executable, str(BASE / script)], check=True)


if __name__ == "__main__":
    main()
