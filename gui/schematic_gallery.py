# -*- coding: utf-8 -*-
"""
Builds a single offline HTML gallery with every schematic in the database.

Usage:
  python gui/schematic_gallery.py
  python gui/schematic_gallery.py --open
"""

import argparse
import html
import os
import sys
import webbrowser
from collections import Counter
from pathlib import Path

import duckdb

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
OUT = DATA_DIR / "schematic_gallery.html"


def esc(text):
    return html.escape(str(text or ""), quote=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()

    con = duckdb.connect()
    rows = con.sql(
        """
        SELECT s.entity_id, coalesce(e.name, '#' || s.entity_id), s.title,
               coalesce(s.mechanism_type, ''), s.svg_vector,
               coalesce(s.vector_dsl, '')
        FROM 'data/schematics.parquet' s
        LEFT JOIN 'data/entities.parquet' e ON e.id = s.entity_id
        ORDER BY s.mechanism_type, s.title
        """
    ).fetchall()

    cards = []
    group_counts = Counter()
    for eid, name, title, mtype, svg, dsl in rows:
        dsl = (dsl or "").strip()
        group = mtype.split("/")[0].strip() or "Прочее"
        group_counts[group] += 1
        cards.append(
            f"""
<article class="card" data-group="{esc(group)}" data-text="{esc(name + ' ' + title + ' ' + mtype).lower()}">
  <div class="visual">{svg}</div>
  <div class="meta">
    <div class="type">{esc(mtype)}</div>
    <h2>{esc(title)}</h2>
    <div class="article">{esc(name)} <span>#{eid}</span></div>
    <details>
      <summary>vector DSL · {len(dsl.encode('utf-8'))} Б</summary>
      <pre>{esc(dsl) if dsl else 'DSL отсутствует'}</pre>
    </details>
  </div>
</article>"""
        )

    group_options = [
        f'<option value="{esc(group)}">{esc(group)} ({count})</option>'
        for group, count in sorted(group_counts.items(), key=lambda item: (-item[1], item[0]))
    ]

    page = f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Атлас схем mini-wiki — {len(rows)}</title>
<style>
:root{{--bg:#090d13;--surface:#141a23;--border:#242c38;--text:#e6edf3;--muted:#8b949e;--accent:#58a6ff;--soft:rgba(88,166,255,.12)}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:var(--bg);color:var(--text);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;padding:28px 20px}}
header{{max-width:1600px;margin:0 auto 22px;display:flex;flex-wrap:wrap;gap:14px;align-items:end;justify-content:space-between}}
h1{{font-size:clamp(24px,3vw,36px);letter-spacing:-.5px}}
.sub{{color:var(--muted);font-size:13px;margin-top:6px}}
input{{background:var(--surface);border:1px solid var(--border);color:var(--text);border-radius:8px;padding:10px 14px;min-width:280px;outline:none}}
input:focus,select:focus{{border-color:var(--accent);box-shadow:0 0 0 3px var(--soft)}}
select{{background:var(--surface);border:1px solid var(--border);color:var(--text);border-radius:8px;padding:10px 12px;outline:none;max-width:260px}}
.filters{{display:flex;flex-wrap:wrap;gap:10px}}
.grid{{max-width:1600px;margin:0 auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(380px,1fr));gap:18px}}
.card{{background:var(--surface);border:1px solid var(--border);border-radius:10px;overflow:hidden;display:flex;flex-direction:column}}
.visual{{background:#0d1117;padding:8px;border-bottom:1px solid var(--border);min-height:180px;display:flex;align-items:center}}
.visual svg{{width:100%;height:auto;display:block}}
.meta{{padding:14px 16px 16px;display:flex;flex-direction:column;gap:6px}}
.type{{color:var(--accent);font-size:11px;font-weight:700;letter-spacing:.6px;text-transform:uppercase}}
h2{{font-size:16px;line-height:1.3}}
.article{{color:var(--muted);font-size:13px}}
.article span{{opacity:.6}}
details{{margin-top:6px}}
summary{{cursor:pointer;color:var(--accent);font-size:12px}}
pre{{margin-top:8px;background:#040810;border:1px solid var(--border);border-radius:6px;padding:10px;font-size:10px;line-height:1.4;overflow-x:auto;color:#7ee787;white-space:pre-wrap}}
footer{{max-width:1600px;margin:28px auto 0;color:var(--muted);font-size:12px;text-align:center}}
@media(max-width:520px){{.grid{{grid-template-columns:1fr}}input{{min-width:0;width:100%}}}}
</style>
</head>
<body>
<header>
  <div>
    <h1>Атлас схем mini-wiki</h1>
    <div class="sub">{len(rows)} схем · {sum(1 for r in rows if (r[5] or '').strip())} с vector DSL · офлайн-галерея</div>
  </div>
  <div class="filters">
    <input id="q" type="search" placeholder="Фильтр: название, статья, тип…" autocomplete="off">
    <select id="g">
      <option value="">Все группы ({len(rows)})</option>
      {''.join(group_options)}
    </select>
  </div>
</header>
<main class="grid" id="grid">
{''.join(cards)}
</main>
<footer>mini-wiki · схемы компилируются из компактного vector DSL в ANSI-арт и SVG</footer>
<script>
const q=document.getElementById('q'), g=document.getElementById('g'), cards=[...document.querySelectorAll('.card')];
function applyFilter(){{
  const v=q.value.trim().toLowerCase(), grp=g.value;
  for(const c of cards){{
    const okText=!v||c.dataset.text.includes(v);
    const okGroup=!grp||c.dataset.group===grp;
    c.style.display=okText&&okGroup?'':'none';
  }}
}}
q.addEventListener('input',applyFilter);
g.addEventListener('change',applyFilter);
</script>
</body>
</html>"""

    OUT.write_text(page, encoding="utf-8")
    print(f"Галерея: {OUT} ({os.path.getsize(OUT)/1024:.0f} КБ)")
    if args.open:
        webbrowser.open(OUT.resolve().as_uri())


if __name__ == "__main__":
    main()
