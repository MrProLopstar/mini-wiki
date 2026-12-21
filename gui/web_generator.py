import sys
import os
import json
import duckdb
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from graphics.phased_library import PHASED_SCHEMATICS

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")
PROPERTIES_PATH = os.path.join(DATA_DIR, "properties.parquet").replace("\\", "/")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet").replace("\\", "/")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet").replace("\\", "/")
REL_TYPES_PATH = os.path.join(DATA_DIR, "relation_types.parquet").replace("\\", "/")
PROCESS_STEPS_PATH = os.path.join(DATA_DIR, "process_steps.parquet").replace("\\", "/")
SCHEMATICS_PATH = os.path.join(DATA_DIR, "schematics.parquet").replace("\\", "/")
TIMELINE_PATH = os.path.join(DATA_DIR, "timeline.parquet").replace("\\", "/")
HTML_OUTPUT_PATH = os.path.join(DATA_DIR, "graph_preview.html")

def format_fact_value(num_val, str_val):
    """Форматирует значение факта: целые числа без .0, с пробелами между тысячами"""
    if str_val is not None and str_val.strip():
        return str_val.strip()
    if num_val is not None:
        if num_val == int(num_val):
            return f"{int(num_val):,}".replace(",", " ")
        else:
            return f"{num_val:.3f}".rstrip("0").rstrip(".")
    return ""

def generate_interactive_graph_html(entity_id: int) -> str:
    con = duckdb.connect()
    
    ent = con.execute(f"SELECT id, name, category, summary_ru FROM '{ENTITIES_PATH}' WHERE id = {entity_id}").fetchall()
    if not ent:
        return ""
    e_id, name, cat, summary = ent[0]
    
    # Датировка
    t_row = con.execute(f"SELECT year, display_date FROM '{TIMELINE_PATH}' WHERE entity_id = {entity_id}").fetchall()
    year_str = ""
    if t_row and t_row[0][0] is not None:
        y_val = t_row[0][0]
        year_str = f"{y_val} г." if y_val > 0 else f"{abs(y_val)} г. до н.э."
    
    # Факты/параметры
    facts_raw = con.execute(f"""
        SELECT p.id, p.name, f.num_val, f.str_val, COALESCE(p.unit, '')
        FROM '{FACTS_PATH}' f
        JOIN '{PROPERTIES_PATH}' p ON f.property_id = p.id
        WHERE f.subject_id = {entity_id}
        ORDER BY 
            CASE 
                WHEN p.id IN (12, 13) THEN 1
                WHEN p.id IN (24, 14) THEN 2
                WHEN p.id IN (22, 25, 18) THEN 3
                WHEN p.id IN (1, 20, 21) THEN 4
                ELSE 5
            END, p.id;
    """).fetchall()
    
    facts = [(f[1], format_fact_value(f[2], f[3]), f[4]) for f in facts_raw]
    
    # Схемы (чертежи, карты, формулы)
    schematics = con.execute(f"""
        SELECT title, mechanism_type, ascii_art, description, svg_vector
        FROM '{SCHEMATICS_PATH}'
        WHERE entity_id = {entity_id}
        LIMIT 1;
    """).fetchall()
    
    # Техпроцессы
    steps = con.execute(f"""
        SELECT step_seq, action, input_name, output_name, tool_name, temp_c, key_instruction
        FROM '{PROCESS_STEPS_PATH}'
        WHERE process_id = {entity_id}
        ORDER BY step_seq;
    """).fetchall()
    
    # Связи по группам
    out_links = con.execute(f"""
        SELECT r.domain_group, r.name, target.id, target.name, target.category
        FROM '{LINKS_PATH}' l
        JOIN '{REL_TYPES_PATH}' r ON l.relation_id = r.id
        JOIN '{ENTITIES_PATH}' target ON l.target_id = target.id
        WHERE l.source_id = {entity_id}
        ORDER BY r.domain_group, target.name;
    """).fetchall()

    in_links = con.execute(f"""
        SELECT r.domain_group, r.reverse_name, src.id, src.name, src.category
        FROM '{LINKS_PATH}' l
        JOIN '{REL_TYPES_PATH}' r ON l.relation_id = r.id
        JOIN '{ENTITIES_PATH}' src ON l.source_id = src.id
        WHERE l.target_id = {entity_id}
        ORDER BY r.domain_group, src.name
        LIMIT 20;
    """).fetchall()

    # Хронологические соседи
    timeline_events = []
    if t_row and t_row[0][0] is not None:
        c_year = t_row[0][0]
        delta = 35 if abs(c_year) > 1800 else 70
        timeline_events = con.execute(f"""
            WITH before_ev AS (
                SELECT e.id, e.name, e.category, t.year
                FROM '{TIMELINE_PATH}' t
                JOIN '{ENTITIES_PATH}' e ON t.entity_id = e.id
                WHERE t.year BETWEEN {c_year - delta} AND {c_year - 1}
                  AND t.entity_id != {entity_id}
                ORDER BY t.year DESC LIMIT 4
            ),
            after_ev AS (
                SELECT e.id, e.name, e.category, t.year
                FROM '{TIMELINE_PATH}' t
                JOIN '{ENTITIES_PATH}' e ON t.entity_id = e.id
                WHERE t.year BETWEEN {c_year + 1} AND {c_year + delta}
                  AND t.entity_id != {entity_id}
                ORDER BY t.year ASC LIMIT 4
            )
            SELECT * FROM before_ev UNION ALL SELECT * FROM after_ev ORDER BY year ASC;
        """).fetchall()

    # Формируем блоки HTML
    facts_rows = "".join([f"<tr><td>{f[0]}</td><td class='val'>{f[1]} {f[2]}</td></tr>" for f in facts])
    
    schema_block = ""
    if entity_id in PHASED_SCHEMATICS:
        p_data = PHASED_SCHEMATICS[entity_id]
        p_tabs = "".join([f"<button class='tab-btn {'active' if i==0 else ''}' onclick='showPhase({i})'>{ph['name'].split(':')[0]}</button>" for i, ph in enumerate(p_data["phases"])])
        p_contents = "".join([f"""
            <div id='phase-{i}' class='phase-card' style='display: {'block' if i==0 else 'none'}'>
                <div class='phase-title'>{ph['name']}</div>
                <pre class='ascii-box'>{ph['art'].strip()}</pre>
                <div class='caption'>{ph['desc']}</div>
            </div>
        """ for i, ph in enumerate(p_data["phases"])])

        schema_block = f"""
        <div class="section-box">
            <div class="section-header">{p_data['title']} <span class="badge-sub">{p_data['type']}</span></div>
            <div class="tabs-nav">{p_tabs}</div>
            <div class="phases-container">{p_contents}</div>
        </div>
        """
    elif schematics:
        title, m_type, art, desc, svg_vec = schematics[0]
        svg_part = f"<div class='visual-box'>{svg_vec}</div>" if svg_vec else f"<pre class='ascii-box'>{art}</pre>"
        schema_block = f"""
        <div class="section-box">
            <div class="section-header">{title} <span class="badge-sub">{m_type}</span></div>
            {svg_part}
            <div class="caption">{desc}</div>
        </div>
        """

    steps_block = ""
    if steps:
        steps_items = "".join([f"""
            <div class="step-card">
                <div class="step-num">{s[0]}</div>
                <div class="step-content">
                    <div class="step-title">{s[1]} {'<span class="temp">(' + str(int(s[5])) + ' °C)</span>' if s[5] else ''}</div>
                    <div class="step-meta"><b>Вход:</b> {s[2]} ──► <b>Выход:</b> {s[3]} | <b>Оборудование:</b> {s[4]}</div>
                    <div class="step-rule">{s[6]}</div>
                </div>
            </div>
        """ for s in steps])
        steps_block = f"""
        <div class="section-box">
            <div class="section-header">Пошаговый технологический процесс</div>
            <div class="steps-flow">{steps_items}</div>
        </div>
        """

    # Группировка связей
    grouped_links = {}
    for grp, rel, tid, tname, tcat in out_links:
        grouped_links.setdefault(grp, []).append((rel, tid, tname, tcat))

    links_block = ""
    if grouped_links or in_links:
        cards = []
        for grp, items in grouped_links.items():
            items_str = "".join([f"<a class='link-chip' href='#'>{rel}: <b>{tname}</b></a> " for rel, tid, tname, tcat in items[:12]])
            cards.append(f"<div class='link-group'><div class='group-title'>{grp}</div><div class='chips-wrap'>{items_str}</div></div>")
        
        if in_links:
            in_chips = "".join([f"<a class='link-chip in-chip' href='#'>{rev_rel}: <b>{sname}</b></a> " for grp, rev_rel, sid, sname, scat in in_links[:10]])
            cards.append(f"<div class='link-group'><div class='group-title'>Входящие связи (кто ссылается)</div><div class='chips-wrap'>{in_chips}</div></div>")

        links_block = f"""
        <div class="section-box">
            <div class="section-header">Связанные объекты графа</div>
            <div class="links-container">{''.join(cards)}</div>
        </div>
        """

    # Таймлайн блок
    timeline_block = ""
    if timeline_events:
        t_items = []
        for eid, ename, ecat, eyear in timeline_events:
            y_str = f"{eyear} г." if eyear > 0 else f"{abs(eyear)} до н.э."
            t_items.append(f"<div class='t-item'><span class='t-year'>{y_str}</span> <span class='t-name'>{ename}</span> <span class='t-cat'>({ecat})</span></div>")
        
        cur_y_str = year_str or "Текущее событие"
        t_current = f"<div class='t-item current'><span class='t-year current'>{cur_y_str}</span> <span class='t-name current'>📌 {name}</span></div>"
        
        timeline_block = f"""
        <div class="section-box">
            <div class="section-header">Хронологический контекст эпохи</div>
            <div class="timeline-list">{''.join(t_items[:3]) + t_current + ''.join(t_items[3:])}</div>
        </div>
        """

    html = f"""<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <title>{name} — mini-wiki</title>
    <style>
        :root {{
            --bg: #090d13;
            --surface: #141a23;
            --surface-border: #242c38;
            --text-main: #e6edf3;
            --text-muted: #8b949e;
            --accent: #388bfd;
            --accent-soft: rgba(56, 139, 253, 0.12);
            --font: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            --font-mono: "Cascadia Code", "Fira Code", monospace;
        }}
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{
            background: var(--bg);
            color: var(--text-main);
            font-family: var(--font);
            line-height: 1.6;
            padding: 32px 24px;
            display: flex;
            justify-content: center;
        }}
        .container {{
            max-width: 900px;
            width: 100%;
            display: flex;
            flex-direction: column;
            gap: 24px;
        }}
        /* Шапка статьи */
        .article-header {{
            border-bottom: 1px solid var(--surface-border);
            padding-bottom: 18px;
        }}
        .badge-row {{
            display: flex;
            align-items: center;
            gap: 10px;
            margin-bottom: 8px;
        }}
        .badge {{
            background: var(--accent-soft);
            color: var(--accent);
            font-size: 12px;
            font-weight: 600;
            padding: 3px 10px;
            border-radius: 4px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}
        .badge-sub {{
            background: #21262d;
            color: var(--text-muted);
            font-size: 11px;
            font-weight: normal;
            padding: 2px 8px;
            border-radius: 4px;
        }}
        h1 {{
            font-size: 32px;
            font-weight: 700;
            color: #ffffff;
            letter-spacing: -0.5px;
        }}
        .article-text {{
            font-size: 16px;
            color: #c9d1d9;
            line-height: 1.7;
            background: var(--surface);
            padding: 20px;
            border-radius: 8px;
            border: 1px solid var(--surface-border);
        }}
        /* Блоки */
        .section-box {{
            background: var(--surface);
            border: 1px solid var(--surface-border);
            border-radius: 8px;
            padding: 20px;
        }}
        .section-header {{
            font-size: 14px;
            font-weight: 600;
            color: var(--accent);
            text-transform: uppercase;
            letter-spacing: 0.5px;
            margin-bottom: 14px;
            display: flex;
            align-items: center;
            gap: 8px;
        }}
        /* Таблица параметров */
        table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 14px;
        }}
        td {{
            padding: 8px 0;
            border-bottom: 1px solid #1c232d;
            color: var(--text-muted);
        }}
        td.val {{
            text-align: right;
            font-weight: 600;
            color: var(--text-main);
        }}
        /* Векторная графика */
        .visual-box {{
            width: 100%;
            border-radius: 6px;
            overflow: hidden;
            border: 1px solid var(--surface-border);
            background: #0d1117;
            margin-bottom: 8px;
        }}
        .visual-box svg {{
            width: 100%;
            height: auto;
            display: block;
        }}
        .caption {{
            font-size: 13px;
            color: var(--text-muted);
            margin-top: 8px;
            font-style: italic;
        }}
        .ascii-box {{
            font-family: var(--font-mono);
            font-size: 11px;
            background: #040810;
            color: #39d353;
            padding: 12px;
            border-radius: 6px;
            overflow-x: auto;
            border: 1px solid var(--surface-border);
        }}
        /* Техпроцесс */
        .steps-flow {{
            display: flex;
            flex-direction: column;
            gap: 12px;
        }}
        .step-card {{
            display: flex;
            gap: 14px;
            padding: 12px;
            background: #0d1117;
            border-radius: 6px;
            border-left: 3px solid var(--accent);
        }}
        .step-num {{
            font-size: 18px;
            font-weight: bold;
            color: var(--accent);
            min-width: 24px;
        }}
        .step-title {{
            font-size: 14px;
            font-weight: 600;
            color: #ffffff;
        }}
        .step-title .temp {{ color: #f0883e; }}
        .step-meta {{ font-size: 12px; color: var(--text-muted); margin: 4px 0; }}
        .step-rule {{ font-size: 12px; color: #7ee787; }}
        /* Чипсы связей */
        .links-container {{
            display: flex;
            flex-direction: column;
            gap: 14px;
        }}
        .link-group {{
            display: flex;
            flex-direction: column;
            gap: 8px;
        }}
        .group-title {{
            font-size: 12px;
            font-weight: 600;
            color: var(--text-muted);
            text-transform: uppercase;
        }}
        .chips-wrap {{
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
        }}
        .link-chip {{
            display: inline-block;
            background: #1c2430;
            color: #c9d1d9;
            text-decoration: none;
            font-size: 12px;
            padding: 4px 10px;
            border-radius: 4px;
            border: 1px solid #2a3647;
            transition: all 0.15s ease;
        }}
        .link-chip:hover {{
            background: var(--accent);
            color: #ffffff;
            border-color: var(--accent);
        }}
        .link-chip b {{ color: #ffffff; }}
        .in-chip {{ border-left: 2px solid #a371f7; }}
        /* Таймлайн */
        .timeline-list {{
            display: flex;
            flex-direction: column;
            gap: 8px;
        }}
        .t-item {{
            display: flex;
            align-items: center;
            gap: 12px;
            font-size: 13px;
            padding: 6px 10px;
            border-radius: 4px;
            background: #0d1117;
            border-left: 2px solid var(--surface-border);
        }}
        .t-item.current {{
            background: var(--accent-soft);
            border-left: 3px solid var(--accent);
            font-weight: 600;
        }}
        .t-year {{
            font-family: var(--font-mono);
            font-size: 12px;
            color: var(--accent);
            min-width: 80px;
        }}
        .t-year.current {{ color: #ffffff; font-weight: bold; }}
        .t-name {{ color: var(--text-main); }}
        .t-cat {{ color: var(--text-muted); font-size: 12px; }}
        /* Вкладки многофазных схем */
        .tabs-nav {{
            display: flex;
            gap: 8px;
            margin-bottom: 14px;
            border-bottom: 1px solid var(--surface-border);
            padding-bottom: 10px;
            overflow-x: auto;
        }}
        .tab-btn {{
            background: #161b22;
            color: var(--text-muted);
            border: 1px solid var(--surface-border);
            padding: 6px 14px;
            border-radius: 6px;
            cursor: pointer;
            font-size: 13px;
            font-weight: 500;
            transition: all 0.2s ease;
            white-space: nowrap;
        }}
        .tab-btn:hover {{
            color: var(--text-main);
            border-color: var(--accent);
        }}
        .tab-btn.active {{
            background: var(--accent);
            color: #ffffff;
            border-color: var(--accent);
            font-weight: 600;
        }}
        .phase-title {{
            font-size: 15px;
            font-weight: bold;
            color: var(--accent);
            margin-bottom: 10px;
        }}
        .footer {{
            text-align: center;
            font-size: 12px;
            color: var(--text-muted);
            padding: 20px 0;
            border-top: 1px solid var(--surface-border);
        }}
    </style>
</head>
<body>
    <div class="container">
        <header class="article-header">
            <div class="badge-row">
                <span class="badge">{cat}</span>
                {f'<span class="badge-sub">{year_str}</span>' if year_str else ''}
                <span class="badge-sub">#{e_id}</span>
            </div>
            <h1>{name}</h1>
        </header>

        <article class="article-text">
            {summary or "Описание статьи отсутствует в энциклопедии."}
        </article>

        {f'<div class="section-box"><div class="section-header">Параметры и характеристики</div><table>{facts_rows}</table></div>' if facts else ''}

        {schema_block}

        {steps_block}

        {timeline_block}

        {links_block}

        <footer class="footer">
            mini-wiki • офлайн база знаний • DuckDB &amp; Parquet ZSTD
        </footer>
    </div>
    <script>
        function showPhase(idx) {{
            document.querySelectorAll('.phase-card').forEach((el, i) => {{
                el.style.display = (i === idx) ? 'block' : 'none';
            }});
            document.querySelectorAll('.tab-btn').forEach((el, i) => {{
                if (i === idx) {{
                    el.classList.add('active');
                }} else {{
                    el.classList.remove('active');
                }}
            }});
        }}
    </script>
</body>
</html>
"""
    with open(HTML_OUTPUT_PATH, "w", encoding="utf-8") as f:
        f.write(html)
    
    return HTML_OUTPUT_PATH

def open_graph_in_browser(entity_id: int):
    path = generate_interactive_graph_html(entity_id)
    if not path or not os.path.exists(path):
        return False
    abs_p = os.path.abspath(path)
    
    if hasattr(os, "startfile"):
        try:
            os.startfile(abs_p)
            return True
        except Exception:
            pass
            
    try:
        os.system(f'start "" "{abs_p}"')
        return True
    except Exception:
        pass
        
    try:
        webbrowser.open(f"file:///{abs_p.replace('\\', '/')}")
        return True
    except Exception:
        pass
        
    return False

if __name__ == "__main__":
    eid = int(sys.argv[1]) if len(sys.argv) > 1 else 22037
    print(f"Генерация страницы для #{eid}...")
    p = generate_interactive_graph_html(eid)
    print(f"Сохранено: {p}")
