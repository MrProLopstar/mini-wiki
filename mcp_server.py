import sys
import os
import json
import re
import duckdb
from mcp.server.mcpserver import MCPServer

# Пути к данным
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")
PROPERTIES_PATH = os.path.join(DATA_DIR, "properties.parquet").replace("\\", "/")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet").replace("\\", "/")
BENCHMARKS_PATH = os.path.join(DATA_DIR, "benchmarks.parquet").replace("\\", "/")
PROCESS_STEPS_PATH = os.path.join(DATA_DIR, "process_steps.parquet").replace("\\", "/")
SCHEMATICS_PATH = os.path.join(DATA_DIR, "schematics.parquet").replace("\\", "/")
REL_TYPES_PATH = os.path.join(DATA_DIR, "relation_types.parquet").replace("\\", "/")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet").replace("\\", "/")
TIMELINE_PATH = os.path.join(DATA_DIR, "timeline.parquet").replace("\\", "/")

# Создаем MCP-сервер
server = MCPServer("mini-wiki")

def get_con():
    return duckdb.connect()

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

def stem_ru(word: str) -> str:
    """Отрезает типичные русские падежные окончания для устойчивого неточного поиска"""
    w = word.lower().strip()
    w = re.sub(r'[^\w\s]', '', w)
    if len(w) <= 3:
        return w
    for suffix in ('ами', 'ями', 'ого', 'его', 'ому', 'ему', 'ыми', 'ими', 'ах', 'ях', 'ом', 'ем', 'ой', 'ей', 'ую', 'юю', 'ые', 'ие', 'ов', 'ев', 'ей', 'а', 'е', 'и', 'ы', 'у', 'я', 'о'):
        if w.endswith(suffix) and len(w) - len(suffix) >= 3:
            return w[:-len(suffix)]
    return w

ACRONYMS = {
    "двс": "двигатель внутреннего сгорания",
    "сша": "соединённые штаты америки",
    "ссср": "союз советских социалистических республик",
    "вов": "великая отечественная война",
    "ии": "искусственный интеллект",
    "днк": "дезоксирибонуклеиновая кислота",
    "рнк": "рибонуклеиновая кислота",
    "аэс": "атомная электростанция",
    "мкс": "международная космическая станция",
    "эвм": "электронная вычислительная машина",
    "кпсс": "коммунистическая партия",
    "рф": "российская федерация",
    "оон": "организация объединенных наций",
    "нато": "североатлантический альянс",
    "вмф": "военно-морской флот",
    "ввс": "военно-воздушные силы",
    "фсб": "федеральная служба безопасности",
    "кгб": "комитет государственной безопасности",
    "мвд": "министерство внутренних дел",
    "цру": "центральное разведывательное управление",
    "фбр": "федеральное бюро расследований",
    "наса": "национальное управление по аэронавтике",
    "nasa": "национальное управление по аэронавтике",
    "мгу": "московский государственный университет",
    "спб": "санкт-петербург",
    "мма": "смешанные боевые искусства",
    "ак47": "ак-47",
    "ак-47": "автомат калашникова",
    "т34": "т-34",
    "т-34": "танк т-34",
    "бпла": "беспилотный летательный аппарат"
}

def find_entities_mcp(con, query: str, limit: int = 5):
    q = query.strip()
    if not q:
        return []

    q_low = q.lower()
    raw_tokens = [w for w in re.split(r'[\s,:\-]+', q_low) if w]
    if not raw_tokens:
        return []

    # 1. Точное совпадение
    exact = con.sql(f"SELECT id, name, category, summary_ru FROM '{ENTITIES_PATH}' WHERE LOWER(name) = LOWER('{q}') LIMIT 1").fetchall()
    if exact:
        return exact

    # 2. Акронимы / Аббревиатуры
    acronym_hits = []
    for t in raw_tokens:
        if t in ACRONYMS:
            exp = ACRONYMS[t]
            hits = con.sql(f"""
                SELECT id, name, category, summary_ru 
                FROM '{ENTITIES_PATH}' 
                WHERE LOWER(name) LIKE '%{exp}%' 
                ORDER BY LENGTH(name) ASC 
                LIMIT 4;
            """).fetchall()
            acronym_hits.extend(hits)
    if acronym_hits:
        return [(r[0], r[1], r[2], r[3]) for r in acronym_hits[:limit]]

    # 3. Полная подстрока в названии
    sub = con.sql(f"""
        SELECT id, name, category, summary_ru,
               CASE WHEN LOWER(name) LIKE '{q_low}%' THEN 1 ELSE 2 END as rank,
               LENGTH(name) as len
        FROM '{ENTITIES_PATH}'
        WHERE LOWER(name) LIKE '%{q_low}%'
        ORDER BY rank, len ASC
        LIMIT {limit};
    """).fetchall()
    if sub:
        return [(r[0], r[1], r[2], r[3]) for r in sub]

    # 4. Префиксный поиск незаконченных слов ('битва при ка')
    if len(raw_tokens) > 1:
        prefix_word = raw_tokens[-1]
        prior_stems = [stem_ru(w) for w in raw_tokens[:-1] if len(stem_ru(w)) >= 2]
        conds = [f"LOWER(name) LIKE '%{s}%'" for s in prior_stems]
        conds.append(f"(LOWER(name) LIKE '% {prefix_word}%' OR LOWER(name) LIKE '{prefix_word}%')")
        where_sql = " AND ".join(conds)
        pref_matches = con.sql(f"""
            SELECT id, name, category, summary_ru 
            FROM '{ENTITIES_PATH}' 
            WHERE {where_sql}
            ORDER BY LENGTH(name) ASC 
            LIMIT {limit};
        """).fetchall()
        if pref_matches:
            return [(r[0], r[1], r[2], r[3]) for r in pref_matches]

    # 5. Все слова (стеммы) в названии
    stems = [stem_ru(w) for w in raw_tokens if len(stem_ru(w)) >= 2]
    if stems:
        conds_stem = " AND ".join([f"LOWER(name) LIKE '%{s}%'" for s in stems])
        stem_matches = con.sql(f"""
            SELECT id, name, category, summary_ru, LENGTH(name) as len
            FROM '{ENTITIES_PATH}'
            WHERE {conds_stem}
            ORDER BY len ASC
            LIMIT {limit};
        """).fetchall()
        if stem_matches:
            return [(r[0], r[1], r[2], r[3]) for r in stem_matches]

    # 6. Взвешенный скоринг
    expanded_tokens = []
    for t in raw_tokens:
        if t in ACRONYMS:
            expanded_tokens.extend(ACRONYMS[t].split())
        else:
            expanded_tokens.append(t)

    all_stems = [stem_ru(w) for w in expanded_tokens if len(stem_ru(w)) >= 2]
    if all_stems:
        or_conds = " OR ".join([f"LOWER(name) LIKE '%{s}%'" for s in all_stems])
        ranked = con.sql(f"""
            SELECT id, name, category, summary_ru,
                   ({' + '.join([f"(CASE WHEN LOWER(name) LIKE '%{s}%' THEN 50 ELSE 0 END)" for s in all_stems])} +
                    {' + '.join([f"(CASE WHEN summary_ru ILIKE '%{s}%' THEN 10 ELSE 0 END)" for s in all_stems])} -
                    LENGTH(name) * 0.1) as score
            FROM '{ENTITIES_PATH}'
            WHERE {or_conds}
            ORDER BY score DESC
            LIMIT {limit};
        """).fetchall()
        if ranked:
            return [(r[0], r[1], r[2], r[3]) for r in ranked]

    return []

@server.tool()
def search(query: str, limit: int = 5) -> str:
    """Поиск статей и сущностей в локальном энциклопедическом графе (452 000+ статей).
    
    Args:
        query: Название статьи, тема или персона для поиска (например: 'сталь', 'двс', 'канны', 'наруто хроники')
        limit: Максимальное количество результатов (по умолчанию 5)
    """
    con = get_con()
    matches = find_entities_mcp(con, query, limit=limit)

    if not matches:
        return f"По запросу '{query}' ничего не найдено в локальной базе."

    res = [f"Результаты поиска для '{query}':"]
    for mid, mname, mcat, msum in matches[:limit]:
        short_desc = msum.split('.')[0].strip() if msum else mcat
        res.append(f"• [#{mid}] {mname} ({mcat}) — {short_desc}.")
    return "\n".join(res)

@server.tool()
def search_text(query: str, limit: int = 10) -> str:
    """Полнотекстовый поиск по описаниям статей.

    Args:
        query: Слово или фраза из описания (например: 'квантовая запутанность', 'индийский крикетист')
        limit: Максимальное количество результатов (1–50)
    """
    limit = max(1, min(50, int(limit)))
    terms = [term for term in str(query or "").lower().split() if term]
    if not terms:
        return "Пустой запрос."
    con = get_con()
    conditions = []
    for term in terms[:5]:
        escaped = term.replace("'", "''")
        conditions.append(
            f"(lower(coalesce(name,'')) LIKE '%{escaped}%' "
            f"OR lower(coalesce(summary_ru,'')) LIKE '%{escaped}%')"
        )
    where = " AND ".join(conditions)
    rows = con.sql(
        f"""SELECT id, name, category, summary_ru
            FROM '{ENTITIES_PATH}'
            WHERE {where}
            ORDER BY length(name)
            LIMIT {limit};"""
    ).fetchall()
    if not rows:
        return f"По запросу '{query}' описаний не найдено."

    out = [f"Найдено статей: {len(rows)}"]
    for eid, name, category, summary in rows:
        text = str(summary or "")
        low = text.lower()
        positions = [low.find(term) for term in terms if low.find(term) >= 0]
        pos = min(positions) if positions else 0
        start = max(0, pos - 45)
        snippet = text[start : start + 130].replace("\n", " ").strip()
        if start:
            snippet = "…" + snippet
        out.append(f"• [#{eid}] {name} ({category}) — {snippet}")
    return "\n".join(out)

@server.tool()
def get_entity(identifier: str) -> str:
    """Получить подробную статью и параметры объекта по его ID или точному имени.
    
    Args:
        identifier: Числовой ID (например '22037' или '26783') или название статьи (например 'сталь')
    """
    con = get_con()
    ent = None
    id_str = str(identifier).strip()
    if id_str.isdigit():
        eid = int(id_str)
        ent = con.sql(f"SELECT id, name, category, summary_ru FROM '{ENTITIES_PATH}' WHERE id = {eid}").fetchall()
    else:
        ent = con.sql(f"SELECT id, name, category, summary_ru FROM '{ENTITIES_PATH}' WHERE LOWER(name) = LOWER('{id_str}') LIMIT 1").fetchall()

    if not ent:
        return f"Сущность '{identifier}' не найдена в базе."

    e_id, name, cat, summary = ent[0]

    # Датировка
    t_row = con.sql(f"SELECT year, display_date FROM '{TIMELINE_PATH}' WHERE entity_id = {e_id}").fetchall()
    y_str = ""
    if t_row and t_row[0][0] is not None:
        y_val = t_row[0][0]
        y_str = f" | Дата: {y_val} г." if y_val > 0 else f" | Дата: {abs(y_val)} г. до н.э."

    out = [f"=== [#{e_id}] {name.upper()} ({cat}{y_str}) ==="]
    if summary:
        out.append(f"\n{summary.strip()}\n")

    # Факты и параметры
    facts = con.sql(f"""
        SELECT p.id, p.name, f.num_val, f.str_val, COALESCE(p.unit, '')
        FROM '{FACTS_PATH}' f
        JOIN '{PROPERTIES_PATH}' p ON f.property_id = p.id
        WHERE f.subject_id = {e_id}
        ORDER BY 
            CASE 
                WHEN p.id IN (12, 13) THEN 1
                WHEN p.id IN (24, 14) THEN 2
                WHEN p.id IN (22, 25, 18) THEN 3
                WHEN p.id IN (1, 20, 21) THEN 4
                ELSE 5
            END, p.id;
    """).fetchall()

    if facts:
        out.append("Параметры:")
        for pid, prop, num_val, str_val, unit in facts:
            val = format_fact_value(num_val, str_val)
            u_str = f" {unit}" if unit else ""
            out.append(f"  • {prop}: {val}{u_str}")

    # Схема / техпроцесс
    has_sch = con.sql(f"SELECT COUNT(*) FROM '{SCHEMATICS_PATH}' WHERE entity_id = {e_id}").fetchall()[0][0] > 0
    has_stp = con.sql(f"SELECT COUNT(*) FROM '{PROCESS_STEPS_PATH}' WHERE process_id = {e_id}").fetchall()[0][0] > 0
    if has_sch:
        out.append("  (Доступен чертёж/карта через инструмент get_schematic)")
    if has_stp:
        out.append("  (Доступен пошаговый техпроцесс через инструмент get_schematic)")

    return "\n".join(out)

@server.tool()
def get_relations(entity_id: int, domain_group: str = "") -> str:
    """Получить семантические связи объекта в графе знаний (исходящие и входящие).
    
    Args:
        entity_id: Числовой ID статьи (например 2257 для Наруто, 36745 для ДВС)
        domain_group: Необязательный фильтр по домену (например 'Культура и медиа', 'Инженерия и материалы', 'История и власть')
    """
    con = get_con()
    filter_sql = f"AND r.domain_group = '{domain_group}'" if domain_group else ""

    out_links = con.sql(f"""
        SELECT r.domain_group, r.name, target.id, target.name, target.category,
               (SELECT COUNT(*) FROM '{LINKS_PATH}' WHERE source_id = target.id OR target_id = target.id) as deg
        FROM '{LINKS_PATH}' l
        JOIN '{REL_TYPES_PATH}' r ON l.relation_id = r.id
        JOIN '{ENTITIES_PATH}' target ON l.target_id = target.id
        WHERE l.source_id = {entity_id} {filter_sql}
        ORDER BY r.domain_group, deg DESC, target.name
        LIMIT 35;
    """).fetchall()

    in_links = con.sql(f"""
        SELECT r.domain_group, r.reverse_name, src.id, src.name, src.category,
               (SELECT COUNT(*) FROM '{LINKS_PATH}' WHERE source_id = src.id OR target_id = src.id) as deg
        FROM '{LINKS_PATH}' l
        JOIN '{REL_TYPES_PATH}' r ON l.relation_id = r.id
        JOIN '{ENTITIES_PATH}' src ON l.source_id = src.id
        WHERE l.target_id = {entity_id} {filter_sql}
        ORDER BY r.domain_group, deg DESC, src.name
        LIMIT 25;
    """).fetchall()

    if not out_links and not in_links:
        return f"Для сущности #{entity_id} связей не найдено."

    res = [f"Связи сущности #{entity_id}:"]
    current_grp = None
    for grp, rel, tid, tname, tcat, deg in out_links:
        if grp != current_grp:
            res.append(f"\n[{grp}]:")
            current_grp = grp
        res.append(f"  • {rel} ──► [#{tid}] {tname} ({tcat})")

    if in_links:
        res.append("\n[Входящие связи (кто ссылается)]:")
        for grp, rev_rel, sid, sname, scat, deg in in_links:
            res.append(f"  • {rev_rel} ──► [#{sid}] {sname} ({scat})")

    return "\n".join(res)

@server.tool()
def get_timeline(entity_id: int, window_years: int = 30) -> str:
    """Получить хронологический контекст, цепочку преемственности и синхронные события эпохи.
    
    Args:
        entity_id: Числовой ID статьи (например 28852 для Бородино, 26783 для Канн)
        window_years: Окно охвата в годах до и после события (по умолчанию 30 лет)
    """
    con = get_con()
    ent = con.sql(f"SELECT name FROM '{ENTITIES_PATH}' WHERE id = {entity_id}").fetchall()
    if not ent:
        return f"Сущность #{entity_id} не найдена."
    name = ent[0][0]

    t_row = con.sql(f"SELECT year, display_date FROM '{TIMELINE_PATH}' WHERE entity_id = {entity_id}").fetchall()
    if not t_row or t_row[0][0] is None:
        return f"Для статьи '{name}' (#{entity_id}) точная хронологическая дата не установлена."

    cur_year, d_date = t_row[0]
    y_lbl = f"{cur_year} г." if cur_year > 0 else f"{abs(cur_year)} г. до н.э."

    # Преемственность
    preds = con.sql(f"""
        SELECT target.id, target.name, t.year
        FROM '{LINKS_PATH}' l
        JOIN '{ENTITIES_PATH}' target ON l.target_id = target.id
        LEFT JOIN '{TIMELINE_PATH}' t ON target.id = t.entity_id
        WHERE l.source_id = {entity_id} AND l.relation_id IN (21, 27)
    """).fetchall()

    succs = con.sql(f"""
        SELECT target.id, target.name, t.year
        FROM '{LINKS_PATH}' l
        JOIN '{ENTITIES_PATH}' target ON l.target_id = target.id
        LEFT JOIN '{TIMELINE_PATH}' t ON target.id = t.entity_id
        WHERE l.source_id = {entity_id} AND l.relation_id IN (22, 28)
    """).fetchall()

    res = [f"Хронологическая шкала для: {name} (Дата: {d_date or y_lbl})"]

    if preds or succs:
        res.append("\nЦепочка эволюции:")
        for pid, pname, py in preds:
            res.append(f"  ◄── Предшественник: [#{pid}] {pname} ({py} г.)")
        res.append(f"  ●── [ТЕКУЩИЙ ОБЪЕКТ]: {name} ({y_lbl})")
        for sid, sname, sy in succs:
            res.append(f"  ──► Преемник:      [#{sid}] {sname} ({sy} г.)")

    events = con.sql(f"""
        WITH before_ev AS (
            SELECT e.id, e.name, e.category, t.year
            FROM '{TIMELINE_PATH}' t
            JOIN '{ENTITIES_PATH}' e ON t.entity_id = e.id
            WHERE t.year BETWEEN {cur_year - window_years} AND {cur_year - 1}
              AND t.entity_id != {entity_id}
            ORDER BY t.year DESC LIMIT 6
        ),
        after_ev AS (
            SELECT e.id, e.name, e.category, t.year
            FROM '{TIMELINE_PATH}' t
            JOIN '{ENTITIES_PATH}' e ON t.entity_id = e.id
            WHERE t.year BETWEEN {cur_year + 1} AND {cur_year + window_years}
              AND t.entity_id != {entity_id}
            ORDER BY t.year ASC LIMIT 6
        )
        SELECT * FROM before_ev UNION ALL SELECT * FROM after_ev ORDER BY year ASC;
    """).fetchall()

    if events:
        res.append(f"\nСинхронные события эпохи ({cur_year - window_years} — {cur_year + window_years} гг.):")
        inserted = False
        for eid, ename, ecat, eyear in events:
            if not inserted and eyear >= cur_year:
                res.append(f"  ● {y_lbl:>12} ──► [{name.upper()}] (ТЕКУЩАЯ СТАТЬЯ)")
                inserted = True
            ey_str = f"{eyear} г." if eyear > 0 else f"{abs(eyear)} до н.э."
            res.append(f"  • {ey_str:>12} ──► [#{eid}] {ename} ({ecat})")
        if not inserted:
            res.append(f"  ● {y_lbl:>12} ──► [{name.upper()}] (ТЕКУЩАЯ СТАТЬЯ)")

    return "\n".join(res)

@server.tool()
def list_schematics(query: str = "", limit: int = 20) -> str:
    """Найти схемы по названию статьи, заголовку или типу.

    Args:
        query: подстрока для поиска (пустая строка — последние/все схемы)
        limit: максимум результатов (1–100)
    """
    limit = max(1, min(100, int(limit)))
    q = (query or "").strip().lower().replace("'", "''")
    con = get_con()
    where = ""
    if q:
        where = (
            f"WHERE lower(coalesce(e.name,'')) LIKE '%{q}%' "
            f"OR lower(coalesce(s.title,'')) LIKE '%{q}%' "
            f"OR lower(coalesce(s.mechanism_type,'')) LIKE '%{q}%'"
        )
    rows = con.sql(f"""
        SELECT s.entity_id, coalesce(e.name, '#' || s.entity_id), s.title,
               coalesce(s.mechanism_type, ''), length(coalesce(s.vector_dsl, ''))
        FROM '{SCHEMATICS_PATH}' s
        LEFT JOIN '{ENTITIES_PATH}' e ON e.id = s.entity_id
        {where}
        ORDER BY s.entity_id
        LIMIT {limit};
    """).fetchall()
    if not rows:
        return f"Схемы по запросу «{query}» не найдены."
    out = [f"Найдено схем: {len(rows)}"]
    for eid, name, title, mtype, dsl_len in rows:
        out.append(f"#{eid} · {name} — {title} [{mtype}] · DSL {dsl_len} Б")
    return "\n".join(out)


@server.tool()
def get_schematic(entity_id: int, include_svg: bool = False, include_dsl: bool = False) -> str:
    """Получить схему механизма, карту исторического сражения или химическую структуру.
    
    Args:
        entity_id: Числовой ID статьи (например 36745 для ДВС, 26783 для Канн, 36905 для TCP/IP)
        include_svg: Включать ли сырой SVG вектор в ответ (по умолчанию False)
        include_dsl: Включать ли компактный микро-векторный DSL код (по умолчанию False)
    """
    con = get_con()
    sch = con.sql(f"""
        SELECT title, mechanism_type, ascii_art, description, svg_vector, vector_dsl
        FROM '{SCHEMATICS_PATH}'
        WHERE entity_id = {entity_id}
        LIMIT 1;
    """).fetchall()

    stp = con.sql(f"""
        SELECT step_seq, action, input_name, output_name, tool_name, temp_c, key_instruction
        FROM '{PROCESS_STEPS_PATH}'
        WHERE process_id = {entity_id}
        ORDER BY step_seq;
    """).fetchall()

    if not sch and not stp:
        return f"Для сущности #{entity_id} специализированных схем или техпроцессов не найдено."

    out = []
    if sch:
        title, m_type, art, desc, svg_vec, dsl = sch[0]
        out.append(f"=== {title} ({m_type}) ===")
        out.append(art)
        out.append(f"\nПояснение: {desc}\n")
        if include_dsl and dsl:
            out.append(f"Компактный Vector DSL ({len(dsl.strip())} байт):\n{dsl.strip()}\n")
        if include_svg and svg_vec:
            out.append(f"SVG-вектор:\n{svg_vec}")

    if stp:
        out.append("=== Пошаговый технологический процесс ===")
        for s in stp:
            temp_str = f" [Т = {s[5]:.0f} °C]" if s[5] else ""
            out.append(f"{s[0]}. {s[1].upper()}{temp_str}")
            out.append(f"   Сырье: {s[2]} ──► Результат: {s[3]} | Оборудование: {s[4]}")
            out.append(f"   Правило: {s[6]}")

    return "\n".join(out)

@server.tool()
def get_stats() -> str:
    """Получить общую статистику локальной базы знаний Mini-Wiki."""
    con = get_con()
    e_cnt = con.sql(f"SELECT COUNT(*) FROM '{ENTITIES_PATH}'").fetchall()[0][0]
    f_cnt = con.sql(f"SELECT COUNT(*) FROM '{FACTS_PATH}'").fetchall()[0][0]
    l_cnt = con.sql(f"SELECT COUNT(*) FROM '{LINKS_PATH}'").fetchall()[0][0]
    t_cnt = con.sql(f"SELECT COUNT(*) FROM '{TIMELINE_PATH}'").fetchall()[0][0]
    s_cnt = con.sql(f"SELECT COUNT(*) FROM '{SCHEMATICS_PATH}'").fetchall()[0][0]
    d_cnt = con.sql(f"SELECT COUNT(*) FROM '{SCHEMATICS_PATH}' WHERE length(coalesce(vector_dsl,'')) > 0").fetchall()[0][0]
    sz_mb = (os.path.getsize(ENTITIES_PATH) + os.path.getsize(LINKS_PATH) + os.path.getsize(FACTS_PATH)) / (1024 * 1024)

    return (
        f"Статистика Mini-Wiki (100% локально, Parquet ZSTD):\n"
        f"• Статей в графе     : {e_cnt:,}\n"
        f"• Связей онтологии   : {l_cnt:,}\n"
        f"• Числовых фактов    : {f_cnt:,}\n"
        f"• Датированных вех   : {t_cnt:,}\n"
        f"• Схем и карт боев   : {s_cnt:,}\n"
        f"• Схем с vector DSL  : {d_cnt:,}\n"
        f"• Общий размер базы  : {sz_mb:.2f} МБ"
    )

if __name__ == "__main__":
    # Запуск MCP-сервера через стандартный ввод/вывод (stdio)
    server.run(transport="stdio")
