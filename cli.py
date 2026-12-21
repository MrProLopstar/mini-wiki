import duckdb
import os
import sys
import random
import re

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

# Активация поддержки ANSI-цветов в Windows cmd/powershell
if os.name == 'nt':
    os.system('')

import urllib.request
import urllib.parse
import json

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
from pipeline.universal_fetcher import ingest_entity
from gui.web_generator import open_graph_in_browser
from graphics.phased_library import PHASED_SCHEMATICS

ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")
PROPERTIES_PATH = os.path.join(DATA_DIR, "properties.parquet").replace("\\", "/")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet").replace("\\", "/")
BENCHMARKS_PATH = os.path.join(DATA_DIR, "benchmarks.parquet").replace("\\", "/")
PROCESS_STEPS_PATH = os.path.join(DATA_DIR, "process_steps.parquet").replace("\\", "/")
SCHEMATICS_PATH = os.path.join(DATA_DIR, "schematics.parquet").replace("\\", "/")
REL_TYPES_PATH = os.path.join(DATA_DIR, "relation_types.parquet").replace("\\", "/")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet").replace("\\", "/")
TIMELINE_PATH = os.path.join(DATA_DIR, "timeline.parquet").replace("\\", "/")

# Цветовая палитра (ANSI)
class C:
    R = "\033[0m"         # Reset
    BOLD = "\033[1m"      # Жирный
    DIM = "\033[2m"       # Приглушенный
    REV = "\033[7m"       # Инверсия (для активных кнопок)
    RED = "\033[91m"      # Красный / Ошибки и акценты
    CYAN = "\033[96m"     # Бирюзовый / Заголовки
    YELLOW = "\033[93m"   # Желтый / Номера ссылок
    GREEN = "\033[92m"    # Зеленый / Параметры
    BLUE = "\033[94m"     # Синий / Категории
    MAGENTA = "\033[95m"  # Пурпурный / Связи
    GRAY = "\033[90m"     # Серый / Рамки и даты
    WHITE = "\033[97m"    # Яркий белый
    BLACK = "\033[30m"    # Черный

CURRENT_ENTITY_ID = None
HISTORY_STACK = []
NAV_MAP = {}        # {1: entity_id, 2: entity_id, ...}
NAV_MAP_NAMES = {}  # {1: "Title", 2: "Title", ...}

def get_key() -> str:
    """Считывает одно нажатие клавиши, включая стрелки Windows/Unix.
    Возвращает: 'UP', 'DOWN', 'LEFT', 'RIGHT', 'ENTER', 'ESC', 'TAB', 'BACKSPACE', 'SPACE'
    или символ строки (включая русские буквы)."""
    if not sys.stdin.isatty():
        line = sys.stdin.readline()
        if not line:
            return 'ESC'
        return line.strip()

    if os.name == 'nt':
        import msvcrt
        ch = msvcrt.getch()
        if ch in (b'\x00', b'\xe0'):
            ch2 = msvcrt.getch()
            mapping = {
                b'H': 'UP',
                b'P': 'DOWN',
                b'K': 'LEFT',
                b'M': 'RIGHT',
                b'G': 'HOME',
                b'O': 'END',
            }
            return mapping.get(ch2, '')
        if ch == b'\r':
            return 'ENTER'
        if ch == b'\x1b':
            return 'ESC'
        if ch == b'\t':
            return 'TAB'
        if ch == b'\x08':
            return 'BACKSPACE'
        if ch == b' ':
            return 'SPACE'
        try:
            first_byte = ch[0]
            if first_byte >= 0xC0:
                ch2 = msvcrt.getch()
                return (ch + ch2).decode('utf-8', errors='ignore')
            return ch.decode('utf-8', errors='ignore')
        except Exception:
            return ''
    else:
        import termios, tty, select
        fd = sys.stdin.fileno()
        old_settings = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            ch = sys.stdin.read(1)
            if ch == '\x1b':
                r, _, _ = select.select([sys.stdin], [], [], 0.05)
                if r:
                    ch2 = sys.stdin.read(1)
                    if ch2 == '[':
                        ch3 = sys.stdin.read(1)
                        if ch3 == 'A': return 'UP'
                        if ch3 == 'B': return 'DOWN'
                        if ch3 == 'C': return 'RIGHT'
                        if ch3 == 'D': return 'LEFT'
                return 'ESC'
            if ch in ('\r', '\n'): return 'ENTER'
            if ch == '\t': return 'TAB'
            if ch in ('\x7f', '\x08'): return 'BACKSPACE'
            if ch == ' ': return 'SPACE'
            return ch
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)

def get_buttons(con):
    """Формирует компактный список доступных действий-кнопок для текущего состояния"""
    btns = []
    if CURRENT_ENTITY_ID:
        if HISTORY_STACK:
            btns.append(("b", "◄ Назад"))
        is_phased = CURRENT_ENTITY_ID in PHASED_SCHEMATICS
        has_schema = False
        try:
            has_schema = con.sql(f"SELECT COUNT(*) FROM '{SCHEMATICS_PATH}' WHERE entity_id = {CURRENT_ENTITY_ID}").fetchall()[0][0] > 0
        except Exception:
            pass
        if is_phased:
            btns.append(("s", "Фазы"))
        elif has_schema:
            btns.append(("s", "Схема"))
        
        try:
            t_row = con.sql(f"SELECT year FROM '{TIMELINE_PATH}' WHERE entity_id = {CURRENT_ENTITY_ID}").fetchall()
            if t_row and t_row[0][0] is not None:
                btns.append(("t", "Хроно"))
        except Exception:
            pass
        btns.append(("w", "Веб"))
        btns.append(("r", "Ранд"))
        btns.append(("/", "Поиск"))
        btns.append(("q", "Выход"))
    else:
        btns.append(("r", "Рандом"))
        btns.append(("w", "Веб"))
        btns.append(("/", "Поиск"))
        btns.append(("q", "Выход"))
    return btns

def format_button_bar(buttons, active_idx):
    """Форматирует компактную строку кнопок с гарантированной фиксированной шириной"""
    parts = []
    for idx, (code, label) in enumerate(buttons):
        if idx == active_idx:
            parts.append(f"{C.REV}{C.BOLD}{C.CYAN}[{label}]{C.R}")
        else:
            parts.append(f"{C.GRAY}[{C.WHITE}{label}{C.GRAY}]{C.R}")
    return " ".join(parts)

def redraw_line(text: str):
    """Безопасно перерисовывает строку меню на одном месте без переноса строк и лесенки"""
    try:
        import shutil
        cols = shutil.get_terminal_size((80, 24)).columns
    except Exception:
        cols = 80

    plain = re.sub(r'\033\[[0-9;]*m', '', text)
    if len(plain) >= cols:
        max_len = max(10, cols - 2)
        cur_vis = 0
        cut_idx = len(text)
        in_esc = False
        for i, ch in enumerate(text):
            if ch == '\033':
                in_esc = True
            elif in_esc:
                if ch == 'm':
                    in_esc = False
            else:
                cur_vis += 1
                if cur_vis >= max_len:
                    cut_idx = i + 1
                    break
        text = text[:cut_idx] + C.R

    sys.stdout.write(f"\r{text}\033[K")
    sys.stdout.flush()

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

def get_con():
    return duckdb.connect()

def show_home(con):
    """Лаконичная стартовая страница с цветной группировкой"""
    global CURRENT_ENTITY_ID, NAV_MAP, NAV_MAP_NAMES
    CURRENT_ENTITY_ID = None
    NAV_MAP.clear()
    NAV_MAP_NAMES.clear()

    e_cnt = con.sql(f"SELECT COUNT(*) FROM '{ENTITIES_PATH}'").fetchall()[0][0]
    l_cnt = con.sql(f"SELECT COUNT(*) FROM '{LINKS_PATH}'").fetchall()[0][0]
    sz_mb = (os.path.getsize(ENTITIES_PATH) + os.path.getsize(LINKS_PATH) + os.path.getsize(FACTS_PATH)) / (1024 * 1024)

    quick_items = [
        (22037, "Сталь", "материалы"),
        (36745, "Двигатель (ДВС)", "машиностроение"),
        (21679, "Транзистор", "электроника"),
        (26783, "Битва при Каннах", "история"),
        (28852, "Бородинское сражение", "история"),
        (7069,  "Аспирин", "химия / фармакология")
    ]

    print(f"\n{C.BOLD}{C.CYAN}mini-wiki{C.R} {C.GRAY}— локальная база знаний{C.R}")
    print(f"{C.GRAY}Статей:{C.R} {C.WHITE}{e_cnt:,}{C.R} {C.GRAY}| Связей:{C.R} {C.WHITE}{l_cnt:,}{C.R} {C.GRAY}| Размер:{C.R} {C.GREEN}{sz_mb:.1f} МБ{C.R} {C.DIM}(100% офлайн){C.R}")
    print(f"{C.GRAY}{'─' * 65}{C.R}")

    print(f"{C.BOLD}Быстрый переход:{C.R}")
    idx = 1
    for eid, name, cat in quick_items:
        NAV_MAP[idx] = eid
        NAV_MAP_NAMES[idx] = name
        print(f"  {C.YELLOW}[{idx}]{C.R} {C.WHITE}{name:<24}{C.R} {C.GRAY}({cat}){C.R}")
        idx += 1

    # Гарантированный выбор случайной статьи
    max_id = con.sql(f"SELECT MAX(id) FROM '{ENTITIES_PATH}'").fetchall()[0][0]
    start_r = random.randint(100, max(101, max_id - 500))
    rand_row = con.sql(f"""
        SELECT id, name, category, summary_ru 
        FROM '{ENTITIES_PATH}' 
        WHERE id >= {start_r} AND summary_ru IS NOT NULL AND LENGTH(summary_ru) > 50
        ORDER BY id ASC LIMIT 1;
    """).fetchall()

    if rand_row:
        rid, rname, rcat, rsum = rand_row[0]
        NAV_MAP[idx] = rid
        NAV_MAP_NAMES[idx] = rname
        short_desc = rsum.split('.')[0].strip() if rsum else rcat
        print(f"\n{C.BOLD}Случайная статья:{C.R}")
        print(f"  {C.YELLOW}[{idx}]{C.R} {C.CYAN}{rname}{C.R} {C.GRAY}({rcat}){C.R}")
        print(f"      {C.DIM}{short_desc}.{C.R}")
        idx += 1

    print(f"{C.GRAY}{'─' * 65}{C.R}")
    print(f"{C.DIM}[←/→] кнопки  │  [↑/↓] ссылки  │  [Enter] выбор  │  [/] поиск{C.R}")

def show_stats(con):
    """Строгая сводка структуры базы"""
    e_cnt = con.sql(f"SELECT COUNT(*) FROM '{ENTITIES_PATH}'").fetchall()[0][0]
    f_cnt = con.sql(f"SELECT COUNT(*) FROM '{FACTS_PATH}'").fetchall()[0][0]
    l_cnt = con.sql(f"SELECT COUNT(*) FROM '{LINKS_PATH}'").fetchall()[0][0]
    sz_mb = (os.path.getsize(ENTITIES_PATH) + os.path.getsize(LINKS_PATH) + os.path.getsize(FACTS_PATH)) / (1024 * 1024)

    print(f"\n{C.BOLD}{C.CYAN}--- Статистика базы данных ---{C.R}")
    print(f"{C.GRAY}Статей в графе    :{C.R} {C.WHITE}{e_cnt:,}{C.R}")
    print(f"{C.GRAY}Фактов/параметров :{C.R} {C.WHITE}{f_cnt:,}{C.R}")
    print(f"{C.GRAY}Связей в графе    :{C.R} {C.WHITE}{l_cnt:,}{C.R}")
    print(f"{C.GRAY}Общий вес на диске:{C.R} {C.GREEN}{sz_mb:.2f} МБ{C.R}")
    print(f"\n{C.BOLD}Распределение связей по доменам:{C.R}")

    dist = con.sql(f"""
        SELECT r.domain_group, COUNT(*) as cnt
        FROM '{LINKS_PATH}' l
        JOIN '{REL_TYPES_PATH}' r ON l.relation_id = r.id
        GROUP BY r.domain_group
        ORDER BY cnt DESC;
    """).fetchall()

    for grp, cnt in dist:
        pct = (cnt / l_cnt) * 100
        print(f"  {C.WHITE}{grp:<24}{C.R} : {C.CYAN}{cnt:>7,}{C.R} {C.GRAY}({pct:>4.1f}%){C.R}")
    print(f"{C.GRAY}{'─' * 40}{C.R}")

def show_benchmarks(con):
    """Каталог физических ориентиров"""
    print(f"\n{C.BOLD}{C.CYAN}--- Физические ориентиры и калибровки ---{C.R}")
    print(f"{C.BOLD}Температурные цвета свечения стали:{C.R}")
    temps = con.sql(f"SELECT val_numeric, sensory_cue, test_method FROM '{BENCHMARKS_PATH}' WHERE dimension = 'TEMP_C' AND val_numeric >= 500 ORDER BY val_numeric").fetchall()
    for val, cue, method in temps:
        print(f"  {C.YELLOW}{val:>5.0f} °C{C.R} {C.GRAY}│{C.R} {C.WHITE}{cue:<26}{C.R} {C.GRAY}│ {method}{C.R}")

    print(f"\n{C.BOLD}Твердость по Роквеллу (HRC):{C.R}")
    hardness = con.sql(f"SELECT val_numeric, sensory_cue, test_method FROM '{BENCHMARKS_PATH}' WHERE dimension = 'HARDNESS_HRC' ORDER BY val_numeric").fetchall()
    for val, cue, method in hardness:
        print(f"  {C.YELLOW}{val:>5.0f} HRC{C.R}{C.GRAY}│{C.R} {C.WHITE}{cue:<26}{C.R} {C.GRAY}│ {method}{C.R}")
    print(f"{C.GRAY}{'─' * 50}{C.R}")

def show_entity(con, entity_id: int, push_history: bool = True):
    """Просмотр сущности с мягкой цветной подсветкой и ссылками"""
    global CURRENT_ENTITY_ID, NAV_MAP, NAV_MAP_NAMES, HISTORY_STACK

    ent = con.sql(f"SELECT id, name, category, summary_ru FROM '{ENTITIES_PATH}' WHERE id = {entity_id}").fetchall()
    if not ent:
        print(f"{C.RED}Статья #{entity_id} не найдена.{C.R}")
        return

    e_id, name, cat, summary = ent[0]
    
    if push_history and CURRENT_ENTITY_ID and CURRENT_ENTITY_ID != e_id:
        HISTORY_STACK.append(CURRENT_ENTITY_ID)
    CURRENT_ENTITY_ID = e_id
    NAV_MAP.clear()
    NAV_MAP_NAMES.clear()

    # Датировка
    t_row = con.sql(f"SELECT year, display_date FROM '{TIMELINE_PATH}' WHERE entity_id = {e_id}").fetchall()
    year_str = ""
    if t_row and t_row[0][0] is not None:
        y_val = t_row[0][0]
        year_str = f", {y_val} г." if y_val > 0 else f", {abs(y_val)} г. до н.э."

    print("\n" + f"{C.CYAN}{'═' * 65}{C.R}")
    print(f"{C.BOLD}{C.WHITE}{name.upper()}{C.R} {C.GRAY}({cat}{year_str}){C.R} {C.DIM}[#{e_id}]{C.R}")
    print(f"{C.CYAN}{'═' * 65}{C.R}")

    # Описание с адаптивным переносом по словам (без разрыва слов)
    if summary and summary.strip():
        import textwrap
        try:
            import shutil
            term_cols = shutil.get_terminal_size((80, 24)).columns
        except Exception:
            term_cols = 80
        wrap_w = max(40, min(term_cols - 2, 72))
        paragraphs = summary.strip().split("\n")
        wrapped_paras = [textwrap.fill(p.strip(), width=wrap_w) for p in paragraphs if p.strip()]
        print("\n" + "\n\n".join(f"{C.WHITE}{wp}{C.R}" for wp in wrapped_paras) + "\n")

    # Характеристики / параметры
    facts_raw = con.sql(f"""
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

    if facts_raw:
        print(f"{C.BOLD}Параметры:{C.R}")
        is_chem = any(w in cat.lower() for w in ('хим', 'фарм', 'лекарств', 'веществ', 'кислот', 'нпвп', 'соединени', 'молекул'))
        for pid, prop, num_val, str_val, unit in facts_raw:
            val_str = format_fact_value(num_val, str_val)
            if pid == 15 and is_chem:
                prop = "Молярная масса"
                unit = "г/моль"
            u_str = f" {C.GREEN}{unit}{C.R}" if unit and not str_val else ""
            print(f"  {C.GRAY}{prop:<26}:{C.R} {C.WHITE}{val_str}{C.R}{u_str}")

    # Проверка схемы/процесса
    has_schema = con.sql(f"SELECT COUNT(*) FROM '{SCHEMATICS_PATH}' WHERE entity_id = {e_id}").fetchall()[0][0] > 0
    has_steps = con.sql(f"SELECT COUNT(*) FROM '{PROCESS_STEPS_PATH}' WHERE process_id = {e_id}").fetchall()[0][0] > 0
    is_phased = e_id in PHASED_SCHEMATICS

    if has_schema or has_steps or is_phased:
        badges = []
        if is_phased:
            badges.append(f"{C.YELLOW}[s]{C.R} {C.CYAN}интерактивная схема ({len(PHASED_SCHEMATICS[e_id]['phases'])} фаз){C.R}")
        elif has_schema:
            badges.append(f"{C.YELLOW}[s]{C.R} {C.CYAN}показать схему/карту{C.R}")
        if has_steps:
            badges.append(f"{C.YELLOW}[steps]{C.R} {C.CYAN}техпроцесс{C.R}")
        print("\n  " + " | ".join(badges))

    # Преемственность
    preds = con.sql(f"""
        SELECT target.id, target.name, t.year
        FROM '{LINKS_PATH}' l
        JOIN '{ENTITIES_PATH}' target ON l.target_id = target.id
        LEFT JOIN '{TIMELINE_PATH}' t ON target.id = t.entity_id
        WHERE l.source_id = {e_id} AND l.relation_id IN (21, 27)
        LIMIT 1;
    """).fetchall()

    succs = con.sql(f"""
        SELECT target.id, target.name, t.year
        FROM '{LINKS_PATH}' l
        JOIN '{ENTITIES_PATH}' target ON l.target_id = target.id
        LEFT JOIN '{TIMELINE_PATH}' t ON target.id = t.entity_id
        WHERE l.source_id = {e_id} AND l.relation_id IN (22, 28)
        LIMIT 1;
    """).fetchall()

    if preds or succs:
        nav_idx = len(NAV_MAP) + 1
        print(f"\n{C.BOLD}Эволюция:{C.R}")
        if preds:
            pid, pname, py = preds[0]
            NAV_MAP[nav_idx] = pid
            NAV_MAP_NAMES[nav_idx] = pname
            ystr = f" ({py} г.)" if py else ""
            print(f"  {C.GRAY}◄── Предшественник:{C.R} {C.YELLOW}[{nav_idx}]{C.R} {C.CYAN}{pname}{C.R}{C.DIM}{ystr}{C.R}")
            nav_idx += 1
        if succs:
            sid, sname, sy = succs[0]
            NAV_MAP[nav_idx] = sid
            NAV_MAP_NAMES[nav_idx] = sname
            ystr = f" ({sy} г.)" if sy else ""
            print(f"  {C.GRAY}──► Преемник      :{C.R} {C.YELLOW}[{nav_idx}]{C.R} {C.CYAN}{sname}{C.R}{C.DIM}{ystr}{C.R}")
            nav_idx += 1

    # Связи: смысловая группировка и сортировка по значимости
    all_links_q = f"""
    WITH raw_links AS (
        SELECT 
            'out' as direction,
            r.id as rel_id,
            r.name as rel_name,
            target.id as target_id,
            target.name as target_name,
            target.category as target_cat,
            (SELECT COUNT(*) FROM '{LINKS_PATH}' WHERE source_id = target.id OR target_id = target.id) as deg
        FROM '{LINKS_PATH}' l
        JOIN '{REL_TYPES_PATH}' r ON l.relation_id = r.id
        JOIN '{ENTITIES_PATH}' target ON l.target_id = target.id
        WHERE l.source_id = {e_id}
        
        UNION ALL
        
        SELECT 
            'in' as direction,
            r.id as rel_id,
            r.reverse_name as rel_name,
            src.id as target_id,
            src.name as target_name,
            src.category as target_cat,
            (SELECT COUNT(*) FROM '{LINKS_PATH}' WHERE source_id = src.id OR target_id = src.id) as deg
        FROM '{LINKS_PATH}' l
        JOIN '{REL_TYPES_PATH}' r ON l.relation_id = r.id
        JOIN '{ENTITIES_PATH}' src ON l.source_id = src.id
        WHERE l.target_id = {e_id}
    )
    SELECT DISTINCT ON (target_id) *
    FROM raw_links
    ORDER BY target_id, deg DESC;
    """
    all_links = con.sql(all_links_q).fetchall()

    if all_links:
        medical = []
        creators = []
        characters = []
        factions = []
        media = []
        taxonomy = []
        other = []

        group_keywords = ('организаци', 'групп', 'объединен', 'формирован', 'клан', 'орден', 'команд', 'партия', 'дивизи', 'отряд', 'государств', 'компани', 'лейбл', 'студия')

        for l in all_links:
            direction, rel_id, rel_name, tid, tname, tcat, deg = l
            if tid in NAV_MAP.values():
                continue
                
            rel_lower = (rel_name or '').lower()
            cat_lower = (tcat or '').lower()
            
            # 1. Медицина, фармакология и показания
            if any(w in rel_lower for w in ('лекарств', 'симптом', 'терапи', 'применяет', 'болезн', 'заболеван', 'диагноз', 'анатоми')) or rel_id in (11, 12, 13, 14, 15):
                medical.append((rel_name, tid, tname, tcat, deg))
            # 2. Авторы и создатели
            elif any(w in rel_lower for w in ('автор', 'создател', 'изобретател', 'режиссёр', 'композитор', 'издател', 'разработчик')) or rel_id in (31, 32, 33, 34, 35, 36, 67, 68):
                creators.append((rel_name, tid, tname, tcat, deg))
            # 3. Персонажи vs Фракции
            elif any(w in rel_lower for w in ('персонаж', 'появляется')):
                if any(gw in cat_lower for gw in group_keywords):
                    factions.append((rel_name, tid, tname, tcat, deg))
                else:
                    characters.append((rel_name, tid, tname, tcat, deg))
            # 4. Фракции и организации
            elif any(gw in cat_lower for gw in group_keywords) or rel_id in (5, 26, 40, 49):
                factions.append((rel_name, tid, tname, tcat, deg))
            # 5. Адаптации, произведения цикла и медиа
            elif any(w in rel_lower for w in ('адаптаци', 'основано', 'франшиз', 'сезон', 'сериал', 'фильм', 'произведения автор')) or rel_id in (69, 70):
                media.append((rel_name, tid, tname, tcat, deg))
            # 6. Классификация и атрибуты (жанр, страна, тип)
            elif any(w in rel_lower for w in ('является', 'подкласс', 'жанр', 'страна', 'локализаци', 'гражданств')) or rel_id in (1, 2, 66, 73, 76, 77):
                taxonomy.append((rel_name, tid, tname, tcat, deg))
            else:
                other.append((rel_name, tid, tname, tcat, deg))

        # Сортировка каждой группы: ключевые (наибольшая связность в графе) выше
        medical.sort(key=lambda x: (x[4], -x[1]), reverse=True)
        creators.sort(key=lambda x: (x[4], -x[1]), reverse=True)
        characters.sort(key=lambda x: (x[4], -x[1]), reverse=True)
        factions.sort(key=lambda x: (x[4], -x[1]), reverse=True)
        media.sort(key=lambda x: (x[4], -x[1]), reverse=True)
        taxonomy.sort(key=lambda x: (x[4], -x[1]), reverse=True)
        other.sort(key=lambda x: (x[4], -x[1]), reverse=True)

        sections = [
            ("Медицина и применение", medical, C.GREEN),
            ("Авторы и создатели", creators, C.CYAN),
            ("Организации и производство", factions, C.BLUE),
            ("Классификация и атрибуты", taxonomy, C.WHITE),
            ("Главные персонажи", characters, C.BLUE),
            ("Адаптации и медиа", media, C.MAGENTA),
            ("Связанные статьи", other, C.WHITE)
        ]

        try:
            import shutil
            cols = shutil.get_terminal_size((80, 24)).columns
        except Exception:
            cols = 80

        start_idx = len(NAV_MAP) + 1
        for sec_title, sec_items, color in sections:
            if not sec_items:
                continue
            print(f"\n{C.BOLD}{sec_title}:{C.R}")
            for rel_name, tid, tname, tcat, deg in sec_items[:12]:
                NAV_MAP[start_idx] = tid
                NAV_MAP_NAMES[start_idx] = tname
                # Очистка названия связи от emoji и спецсимволов для точного вычисления ширины
                clean_rel = re.sub(r'[^\w\s/–-]', '', rel_name).strip()
                if '/' in clean_rel:
                    clean_rel = clean_rel.split('/')[0].strip()

                line_limit = max(40, min(cols - 2, 70))
                plain_len = 7 + len(tname) + len(clean_rel) + 3

                if plain_len > line_limit - 4:
                    max_tname = max(12, line_limit - len(clean_rel) - 13)
                    tname_disp = tname[:max_tname] + "…" if len(tname) > max_tname else tname
                    base_str = f"  {C.YELLOW}[{start_idx:>2}]{C.R} {C.WHITE}{tname_disp}{C.R} {color}({clean_rel.lower()}){C.R}"
                    plain_len = 7 + len(tname_disp) + len(clean_rel) + 3
                else:
                    base_str = f"  {C.YELLOW}[{start_idx:>2}]{C.R} {C.WHITE}{tname}{C.R} {color}({clean_rel.lower()}){C.R}"

                avail_cat = line_limit - plain_len - 5
                if tcat and tcat not in ("Общие знания", "Энциклопедическая статья", "Связанная сущность", "Понятие", "Термин") and avail_cat >= 8:
                    cat_disp = tcat if len(tcat) <= avail_cat else tcat[:avail_cat - 1] + "…"
                    print(f"{base_str} {C.GRAY}— {cat_disp}{C.R}")
                else:
                    print(base_str)
                start_idx += 1

    print("\n" + f"{C.GRAY}{'─' * 65}{C.R}")
    print(f"{C.DIM}[←/→] кнопки  │  [↑/↓] ссылки  │  [Enter] выбор  │  [/] поиск{C.R}")

def show_phased_schematic(entity_id: int):
    """Интерактивный пошаговый просмотр фаз битв и тактов механизмов с поддержкой стрелок"""
    data = PHASED_SCHEMATICS[entity_id]
    phases = data["phases"]
    cur_idx = 0

    while True:
        p = phases[cur_idx]
        print("\n" + f"{C.CYAN}{'═' * 65}{C.R}")
        print(f"{C.BOLD}{C.WHITE}{data['title']}{C.R} {C.GRAY}({data['type']}){C.R}")
        print(f"{C.CYAN}{'═' * 65}{C.R}")

        nav_p = []
        for i, ph in enumerate(phases):
            p_num = f"[{i+1}]"
            short_n = ph['name'].split(':')[0]
            if i == cur_idx:
                nav_p.append(f"{C.BOLD}{C.YELLOW}{p_num} {short_n}{C.R}")
            else:
                nav_p.append(f"{C.GRAY}{p_num} {short_n}{C.R}")
        print("  " + "  │  ".join(nav_p))
        print(f"{C.GRAY}{'─' * 65}{C.R}")

        print(f"{C.CYAN}{p['art'].strip()}{C.R}\n")
        print(f"{C.GRAY}Тактическое пояснение:{C.R} {C.WHITE}{p['desc']}{C.R}")

        print("\n" + f"{C.GRAY}{'─' * 65}{C.R}")
        buttons = [
            ("LEFT", "◄ Фаза (←)"),
            ("RIGHT", "Фаза (→) ►"),
            ("w", "Веб [w]"),
            ("ESC", "Назад [Esc]")
        ]
        btn_bar = "  ".join([f"{C.YELLOW}[ {b[1]} ]{C.R}" for b in buttons])
        print("  " + btn_bar)

        if not sys.stdin.isatty():
            break

        k = get_key()
        if k in ('RIGHT', 'n', 'SPACE', 'DOWN', 'd', 'в', 'NEXT'):
            cur_idx = (cur_idx + 1) % len(phases)
        elif k in ('LEFT', 'p', 'UP', 'BACKSPACE', 'a', 'ф', 'PREV'):
            cur_idx = (cur_idx - 1) % len(phases)
        elif k in ('w', 'W', 'web', 'ц'):
            open_graph_in_browser(entity_id)
        elif k in ('ESC', 'q', 'Q', 'ENTER', 'й', 'b', 'и'):
            break
        elif k.isdigit():
            val = int(k)
            if 1 <= val <= len(phases):
                cur_idx = val - 1

def show_schematic(con, entity_id: int):
    """Показ схемы механизма или карты сражения с интерактивными кнопками"""
    if entity_id in PHASED_SCHEMATICS:
        show_phased_schematic(entity_id)
        return

    row = con.sql(f"""
        SELECT title, mechanism_type, ascii_art, description, vector_dsl
        FROM '{SCHEMATICS_PATH}'
        WHERE entity_id = {entity_id}
        LIMIT 1;
    """).fetchall()

    if not row:
        print(f"{C.RED}Для этой статьи схема пока не добавлена.{C.R}")
        return

    title, m_type, art, desc, dsl = row[0]
    print("\n" + f"{C.CYAN}{'═' * 65}{C.R}")
    print(f"{C.BOLD}{C.WHITE}{title}{C.R} {C.GRAY}({m_type}){C.R}")
    print(f"{C.CYAN}{'═' * 65}{C.R}")
    if "\033[" in art:
        print(art)
    else:
        print(f"{C.GREEN}{art}{C.R}")
    print(f"\n{C.GRAY}Пояснение:{C.R} {C.WHITE}{desc}{C.R}")

    buttons = [("w", "Веб [w]")]
    if dsl:
        buttons.append(("d", "DSL [d]"))
    buttons.append(("q", "Назад [Esc]"))

    btn_bar = "  ".join([f"{C.YELLOW}[ {b[1]} ]{C.R}" for b in buttons])
    print("\n" + f"{C.GRAY}{'─' * 65}{C.R}")
    print("  " + btn_bar)

    if not sys.stdin.isatty():
        return

    while True:
        k = get_key()
        if k in ('w', 'W', 'web', 'ц'):
            open_graph_in_browser(entity_id)
            print(f"{C.GREEN}✓ Открыто в браузере!{C.R}")
        elif k in ('d', 'dsl', 'D', 'в'):
            if dsl:
                print(f"\n{C.CYAN}--- Компактный векторный DSL ({len(dsl.strip())} байт) ---{C.R}")
                print(f"{C.YELLOW}{dsl.strip()}{C.R}\n")
        elif k in ('ESC', 'ENTER', 'q', 'Q', 'b', 'й', 'и', 'SPACE'):
            break

def show_timeline(con, entity_id: int):
    """Показ аккуратного таймлайна"""
    t_row = con.sql(f"SELECT year, display_date FROM '{TIMELINE_PATH}' WHERE entity_id = {entity_id}").fetchall()
    if not t_row or t_row[0][0] is None:
        print(f"{C.RED}Для этой статьи нет точной датировки.{C.R}")
        return

    cur_year, d_date = t_row[0]
    y_lbl = f"{cur_year} г." if cur_year > 0 else f"{abs(cur_year)} до н.э."

    delta = 30 if abs(cur_year) > 1800 else 60
    events = con.sql(f"""
        WITH before_ev AS (
            SELECT e.id, e.name, e.category, t.year
            FROM '{TIMELINE_PATH}' t
            JOIN '{ENTITIES_PATH}' e ON t.entity_id = e.id
            WHERE t.year BETWEEN {cur_year - delta} AND {cur_year - 1}
              AND t.entity_id != {entity_id}
            ORDER BY t.year DESC
            LIMIT 5
        ),
        after_ev AS (
            SELECT e.id, e.name, e.category, t.year
            FROM '{TIMELINE_PATH}' t
            JOIN '{ENTITIES_PATH}' e ON t.entity_id = e.id
            WHERE t.year BETWEEN {cur_year + 1} AND {cur_year + delta}
              AND t.entity_id != {entity_id}
            ORDER BY t.year ASC
            LIMIT 5
        )
        SELECT * FROM before_ev
        UNION ALL
        SELECT * FROM after_ev
        ORDER BY year ASC;
    """).fetchall()

    print("\n" + f"{C.CYAN}{'═' * 65}{C.R}")
    print(f"{C.BOLD}ХРОНОЛОГИЯ ЭПОХИ ({cur_year - delta} — {cur_year + delta} гг.){C.R}")
    print(f"{C.CYAN}{'═' * 65}{C.R}")

    inserted = False
    for eid, ename, ecat, eyear in events:
        if not inserted and eyear >= cur_year:
            print(f"  {C.YELLOW}──► {y_lbl:>12} : [ ТЕКУЩАЯ СТАТЬЯ ]{C.R}")
            inserted = True
        ey_str = f"{eyear} г." if eyear > 0 else f"{abs(eyear)} до н.э."
        print(f"      {C.CYAN}{ey_str:>12}{C.R} : {C.WHITE}{ename}{C.R} {C.GRAY}({ecat}){C.R}")

    if not inserted:
        print(f"  {C.YELLOW}──► {y_lbl:>12} : [ ТЕКУЩАЯ СТАТЬЯ ]{C.R}")
    print(f"{C.GRAY}{'─' * 65}{C.R}")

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

def find_entities(con, query: str, limit: int = 8):
    """Интеллектуальный многоуровневый поиск: точный -> акронимы -> префиксы -> стемминг -> взвешенный скоринг"""
    q = query.strip()
    if not q:
        return []

    q_low = q.lower()
    raw_tokens = [w for w in re.split(r'[\s,:\-]+', q_low) if w]
    if not raw_tokens:
        return []

    # 1. Точное совпадение
    exact = con.sql(f"SELECT id, name, category FROM '{ENTITIES_PATH}' WHERE LOWER(name) = LOWER('{q}') LIMIT 1").fetchall()
    if exact:
        return exact

    # 2. Акронимы / Аббревиатуры (например: ДВС, США, СССР, ИИ, Т-34)
    acronym_hits = []
    for t in raw_tokens:
        if t in ACRONYMS:
            exp = ACRONYMS[t]
            hits = con.sql(f"""
                SELECT id, name, category 
                FROM '{ENTITIES_PATH}' 
                WHERE LOWER(name) LIKE '%{exp}%' 
                ORDER BY LENGTH(name) ASC 
                LIMIT 4;
            """).fetchall()
            acronym_hits.extend(hits)
    if acronym_hits:
        return [(r[0], r[1], r[2]) for r in acronym_hits[:limit]]

    # 3. Полная подстрока в названии
    sub = con.sql(f"""
        SELECT id, name, category, 
               CASE 
                   WHEN LOWER(name) = '{q_low}' THEN 0
                   WHEN LOWER(name) LIKE '{q_low} (%' THEN 1
                   WHEN LOWER(name) LIKE '{q_low}%' THEN 2 
                   ELSE 3 
               END as rank,
               LENGTH(name) as len
        FROM '{ENTITIES_PATH}'
        WHERE LOWER(name) LIKE '%{q_low}%'
        ORDER BY rank, len ASC
        LIMIT {limit};
    """).fetchall()
    if sub:
        return [(r[0], r[1], r[2]) for r in sub]

    # 4. Префиксный поиск для незаконченного ввода (например: 'битва при ка')
    if len(raw_tokens) > 1:
        prefix_word = raw_tokens[-1]
        prior_stems = [stem_ru(w) for w in raw_tokens[:-1] if len(stem_ru(w)) >= 2]
        conds = [f"LOWER(name) LIKE '%{s}%'" for s in prior_stems]
        conds.append(f"(LOWER(name) LIKE '% {prefix_word}%' OR LOWER(name) LIKE '{prefix_word}%')")
        where_sql = " AND ".join(conds)
        pref_matches = con.sql(f"""
            SELECT id, name, category 
            FROM '{ENTITIES_PATH}' 
            WHERE {where_sql}
            ORDER BY LENGTH(name) ASC 
            LIMIT {limit};
        """).fetchall()
        if pref_matches:
            return [(r[0], r[1], r[2]) for r in pref_matches]

    # 5. Все слова (стеммы) в названии
    stems = [stem_ru(w) for w in raw_tokens if len(stem_ru(w)) >= 2]
    if stems:
        conds_stem = " AND ".join([f"LOWER(name) LIKE '%{s}%'" for s in stems])
        stem_matches = con.sql(f"""
            SELECT id, name, category, LENGTH(name) as len
            FROM '{ENTITIES_PATH}'
            WHERE {conds_stem}
            ORDER BY len ASC
            LIMIT {limit};
        """).fetchall()
        if stem_matches:
            return [(r[0], r[1], r[2]) for r in stem_matches]

    # 6. Взвешенный поиск (если строгий AND не совпал)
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
            SELECT id, name, category,
                   ({' + '.join([f"(CASE WHEN LOWER(name) LIKE '%{s}%' THEN 50 ELSE 0 END)" for s in all_stems])} +
                    {' + '.join([f"(CASE WHEN summary_ru ILIKE '%{s}%' THEN 10 ELSE 0 END)" for s in all_stems])} -
                    LENGTH(name) * 0.1) as score
            FROM '{ENTITIES_PATH}'
            WHERE {or_conds}
            ORDER BY score DESC
            LIMIT {limit};
        """).fetchall()
        if ranked:
            return [(r[0], r[1], r[2]) for r in ranked]

    return []

def search_or_show(query: str):
    global CURRENT_ENTITY_ID, NAV_MAP, HISTORY_STACK
    con = get_con()
    cmd = query.strip()
    if not cmd:
        return

    cmd_low = cmd.lower()

    # 1. Возврат назад [b]
    if cmd_low in ('b', 'back', 'назад'):
        if HISTORY_STACK:
            prev_id = HISTORY_STACK.pop()
            show_entity(con, prev_id, push_history=False)
        else:
            show_home(con)
        return

    # 2. Главная
    if cmd_low in ('h', 'home', 'главная', 'меню'):
        show_home(con)
        return

    # 3. Схема [s] и Код [dsl]
    if cmd_low in ('s', 'schema', 'схема', 'карта'):
        if CURRENT_ENTITY_ID:
            show_schematic(con, CURRENT_ENTITY_ID)
        else:
            print("Сначала откройте статью.")
        return

    if cmd_low in ('dsl', 'код'):
        if CURRENT_ENTITY_ID:
            row = con.sql(f"SELECT title, vector_dsl FROM '{SCHEMATICS_PATH}' WHERE entity_id = {CURRENT_ENTITY_ID}").fetchall()
            if row and row[0][1]:
                print(f"\n{C.CYAN}--- Компактный векторный DSL-код для «{row[0][0]}» ({len(row[0][1].strip())} байт) ---{C.R}")
                print(f"{C.YELLOW}{row[0][1].strip()}{C.R}")
                print(f"\n{C.DIM}Этот код компилируется движком в терминальный ANSI-арт и браузерный SVG.{C.R}")
            else:
                print(f"{C.RED}Для этой статьи нет векторного DSL кода.{C.R}")
        else:
            print("Сначала откройте статью.")
        return

    # 4. Таймлайн [t]
    if cmd_low in ('t', 'time', 'таймлайн'):
        if CURRENT_ENTITY_ID:
            show_timeline(con, CURRENT_ENTITY_ID)
        else:
            print("Сначала откройте статью.")
        return

    # 5. Веб [w]
    if cmd_low in ('w', 'web', 'браузер') or cmd_low.startswith('web ') or cmd_low.startswith(':web '):
        parts = cmd.split()
        target = CURRENT_ENTITY_ID
        if len(parts) > 1 and parts[1].isdigit():
            target = int(parts[1])
        if target:
            print(f"{C.CYAN}Открытие в браузере статьи #{target}...{C.R}")
            open_graph_in_browser(target)
            p = os.path.abspath(os.path.join(DATA_DIR, "graph_preview.html"))
            print(f"{C.GRAY}Файл: file:///{p.replace('\\', '/')}{C.R}")
        else:
            print(f"{C.RED}Сначала откройте статью или укажите ID.{C.R}")
        return

    # 6. Статистика / калибровки / рандом (100% надежный rand)
    if cmd_low in ('stats', 'статистика'):
        show_stats(con)
        return
    if cmd_low in ('bench', 'ориентиры'):
        show_benchmarks(con)
        return
    if cmd_low in ('rand', 'random', 'случайная'):
        max_id = con.sql(f"SELECT MAX(id) FROM '{ENTITIES_PATH}'").fetchall()[0][0]
        start_r = random.randint(1, max_id)
        row = con.sql(f"""
            SELECT id FROM '{ENTITIES_PATH}' 
            WHERE id >= {start_r} AND summary_ru IS NOT NULL AND LENGTH(summary_ru) > 40 
            ORDER BY id ASC LIMIT 1;
        """).fetchall()
        if not row:
            row = con.sql(f"""
                SELECT id FROM '{ENTITIES_PATH}' 
                WHERE summary_ru IS NOT NULL AND LENGTH(summary_ru) > 40 
                ORDER BY id ASC LIMIT 1;
            """).fetchall()
        if row:
            show_entity(con, row[0][0])
        return

    # 7. Переход по локальному номеру ссылки [1..N]
    if cmd.isdigit():
        num = int(cmd)
        if num in NAV_MAP:
            show_entity(con, NAV_MAP[num])
            return
        if con.sql(f"SELECT 1 FROM '{ENTITIES_PATH}' WHERE id = {num}").fetchall():
            show_entity(con, num)
            return

    # 8. Умный поиск по имени и содержимому статьи
    matches = find_entities(con, cmd, limit=8)

    if matches:
        if len(matches) == 1:
            show_entity(con, matches[0][0])
            return
        print(f"\n{C.BOLD}Результаты поиска по запросу '{cmd}':{C.R}")
        NAV_MAP.clear()
        NAV_MAP_NAMES.clear()
        for idx, (mid, mname, mcat) in enumerate(matches, 1):
            NAV_MAP[idx] = mid
            NAV_MAP_NAMES[idx] = mname
            print(f"  {C.YELLOW}[{idx}]{C.R} {C.WHITE}{mname:<32}{C.R} {C.GRAY}({mcat}){C.R}")
        print(f"\n{C.DIM}Навигация: [↑/↓] выбор статьи | [Enter] перейти | [1-{len(matches)}] номер{C.R}")
        return

    print(f"{C.CYAN}Поиск в глобальном графе знаний...{C.R}")
    new_id = ingest_entity(cmd)
    if new_id:
        show_entity(con, new_id)
    else:
        print(f"{C.RED}Статья '{cmd}' не найдена.{C.R}")

def interactive_mode():
    con = get_con()
    show_home(con)

    if not sys.stdin.isatty():
        # Режим неинтерактивного запуска (пайпы, CI, скрипты)
        while True:
            try:
                line = sys.stdin.readline()
                if not line:
                    break
                cmd = line.strip()
                if not cmd:
                    continue
                if cmd.lower() in ('q', 'exit', 'quit', 'выход'):
                    break
                search_or_show(cmd)
            except (KeyboardInterrupt, EOFError):
                break
        return

    active_btn = 0
    selected_link = None
    num_buffer = ""
    buttons = get_buttons(con)
    print("\n" + format_button_bar(buttons, active_btn), end="", flush=True)

    while True:
        try:
            k = get_key()
            if not k:
                continue

            # 1. Стрелки ВЛЕВО / ВПРАВО / TAB - выбор кнопки
            if k in ('LEFT', 'TAB'):
                num_buffer = ""
                buttons = get_buttons(con)
                step = 1 if k == 'TAB' else -1
                active_btn = (active_btn + step) % len(buttons)
                selected_link = None
                redraw_line(format_button_bar(buttons, active_btn))

            elif k == 'RIGHT':
                num_buffer = ""
                buttons = get_buttons(con)
                active_btn = (active_btn + 1) % len(buttons)
                selected_link = None
                redraw_line(format_button_bar(buttons, active_btn))

            # 2. Стрелки ВВЕРХ / ВНИЗ - выбор ссылки из статьи
            elif k == 'UP':
                num_buffer = ""
                if NAV_MAP:
                    buttons = get_buttons(con)
                    if selected_link is None:
                        selected_link = len(NAV_MAP)
                    else:
                        selected_link = selected_link - 1 if selected_link > 1 else len(NAV_MAP)
                    tname = NAV_MAP_NAMES.get(selected_link, f"Статья #{NAV_MAP[selected_link]}")
                    short_tname = tname[:22] + "…" if len(tname) > 22 else tname
                    redraw_line(f"  {C.YELLOW}──► [{selected_link}] {C.BOLD}{short_tname}{C.R} {C.GRAY}(Enter: открыть | ←/→: кнопки){C.R}")

            elif k == 'DOWN':
                num_buffer = ""
                if NAV_MAP:
                    buttons = get_buttons(con)
                    if selected_link is None:
                        selected_link = 1
                    else:
                        selected_link = selected_link + 1 if selected_link < len(NAV_MAP) else 1
                    tname = NAV_MAP_NAMES.get(selected_link, f"Статья #{NAV_MAP[selected_link]}")
                    short_tname = tname[:22] + "…" if len(tname) > 22 else tname
                    redraw_line(f"  {C.YELLOW}──► [{selected_link}] {C.BOLD}{short_tname}{C.R} {C.GRAY}(Enter: открыть | ←/→: кнопки){C.R}")

            # 3. ENTER - выполнение выбранного действия или открытие выбранной ссылки
            elif k == 'ENTER':
                if num_buffer:
                    cand_num = int(num_buffer)
                    num_buffer = ""
                    if cand_num in NAV_MAP:
                        target_id = NAV_MAP[cand_num]
                        selected_link = None
                        print()
                        show_entity(con, target_id)
                        buttons = get_buttons(con)
                        active_btn = 0
                        print("\n" + format_button_bar(buttons, active_btn), end="", flush=True)
                        continue
                    else:
                        selected_link = None
                        buttons = get_buttons(con)
                        redraw_line(format_button_bar(buttons, active_btn))
                        continue

                if selected_link is not None and selected_link in NAV_MAP:
                    target_id = NAV_MAP[selected_link]
                    selected_link = None
                    print()
                    show_entity(con, target_id)
                    buttons = get_buttons(con)
                    active_btn = 0
                    print("\n" + format_button_bar(buttons, active_btn), end="", flush=True)
                else:
                    buttons = get_buttons(con)
                    if 0 <= active_btn < len(buttons):
                        code = buttons[active_btn][0]
                        if code == 'q':
                            print(f"\n{C.GRAY}Выход.{C.R}")
                            break
                        elif code == '/':
                            print()
                            try:
                                q = input(f"{C.BOLD}{C.CYAN}🔍 Поиск:{C.R} ").strip()
                                if q:
                                    search_or_show(q)
                            except (KeyboardInterrupt, EOFError):
                                pass
                        else:
                            print()
                            search_or_show(code)
                        buttons = get_buttons(con)
                        active_btn = 0
                        selected_link = None
                        print("\n" + format_button_bar(buttons, active_btn), end="", flush=True)

            # 4. Горячие клавиши (схема, таймлайн, браузер, назад, рандом, выход)
            elif k in ('s', 'S', 'ы', 'Ы'):
                num_buffer = ""
                print()
                search_or_show("s")
                buttons = get_buttons(con)
                active_btn = 0
                selected_link = None
                print("\n" + format_button_bar(buttons, active_btn), end="", flush=True)

            elif k in ('t', 'T', 'е', 'Е'):
                num_buffer = ""
                print()
                search_or_show("t")
                buttons = get_buttons(con)
                active_btn = 0
                selected_link = None
                print("\n" + format_button_bar(buttons, active_btn), end="", flush=True)

            elif k in ('w', 'W', 'ц', 'Ц'):
                num_buffer = ""
                print()
                search_or_show("w")
                buttons = get_buttons(con)
                active_btn = 0
                selected_link = None
                print("\n" + format_button_bar(buttons, active_btn), end="", flush=True)

            elif k in ('b', 'B', 'и', 'И', 'BACKSPACE'):
                if num_buffer:
                    num_buffer = num_buffer[:-1]
                    if num_buffer:
                        cand_num = int(num_buffer)
                        if cand_num in NAV_MAP:
                            selected_link = cand_num
                            tname = NAV_MAP_NAMES.get(selected_link, f"Статья #{NAV_MAP[selected_link]}")
                            short_tname = tname[:20] + "…" if len(tname) > 20 else tname
                            redraw_line(f"  {C.YELLOW}──► [{num_buffer}] {C.BOLD}{short_tname}{C.R} {C.GRAY}(Enter: перейти | Backspace: стереть){C.R}")
                        else:
                            redraw_line(f"  {C.YELLOW}──► [{num_buffer}] {C.RED}(нет такой ссылки){C.R} {C.GRAY}(Backspace: стереть){C.R}")
                    else:
                        selected_link = None
                        buttons = get_buttons(con)
                        redraw_line(format_button_bar(buttons, active_btn))
                    continue
                num_buffer = ""
                print()
                search_or_show("b")
                buttons = get_buttons(con)
                active_btn = 0
                selected_link = None
                print("\n" + format_button_bar(buttons, active_btn), end="", flush=True)

            elif k in ('r', 'R', 'к', 'К'):
                num_buffer = ""
                print()
                search_or_show("rand")
                buttons = get_buttons(con)
                active_btn = 0
                selected_link = None
                print("\n" + format_button_bar(buttons, active_btn), end="", flush=True)

            elif k in ('q', 'Q', 'й', 'Й', 'ESC'):
                if num_buffer:
                    num_buffer = ""
                    selected_link = None
                    buttons = get_buttons(con)
                    redraw_line(format_button_bar(buttons, active_btn))
                    continue
                print(f"\n{C.GRAY}Выход.{C.R}")
                break

            # 5. Переход по цифрам (поддержка 1-, 2- и более значных номеров)
            elif k.isdigit():
                num_buffer += k
                cand_num = int(num_buffer)
                if cand_num in NAV_MAP:
                    selected_link = cand_num
                    tname = NAV_MAP_NAMES.get(selected_link, f"Статья #{NAV_MAP[selected_link]}")
                    short_tname = tname[:20] + "…" if len(tname) > 20 else tname
                    redraw_line(f"  {C.YELLOW}──► [{num_buffer}] {C.BOLD}{short_tname}{C.R} {C.GRAY}(Enter: перейти | цифры: дополнить | Backspace: стереть){C.R}")
                else:
                    redraw_line(f"  {C.YELLOW}──► [{num_buffer}] {C.RED}(нет ссылки #{cand_num}){C.R} {C.GRAY}(Backspace: стереть){C.R}")
                continue

            # 6. Ввод поискового запроса при нажатии любой буквы или символа
            elif k == '/' or (len(k) == 1 and k.isprintable() and not k.isspace()):
                prefix = "" if k == '/' else k
                print()
                try:
                    q_rest = input(f"{C.BOLD}{C.CYAN}🔍 Поиск:{C.R} {prefix}")
                    full_q = (prefix + q_rest).strip()
                    if full_q:
                        search_or_show(full_q)
                except (KeyboardInterrupt, EOFError):
                    pass
                buttons = get_buttons(con)
                active_btn = 0
                selected_link = None
                print("\n" + format_button_bar(buttons, active_btn), end="", flush=True)

        except (KeyboardInterrupt, EOFError):
            print(f"\n{C.GRAY}Выход.{C.R}")
            break

if __name__ == "__main__":
    if len(sys.argv) > 1:
        arg = " ".join(sys.argv[1:]).strip()
        search_or_show(arg)
    else:
        interactive_mode()
