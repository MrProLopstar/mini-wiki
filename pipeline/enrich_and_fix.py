import os
import sys
import re
import json
import time
import urllib.request
import urllib.parse
import duckdb

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet").replace("\\", "/")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet").replace("\\", "/")
TIMELINE_PATH = os.path.join(DATA_DIR, "timeline.parquet").replace("\\", "/")
PROPERTIES_PATH = os.path.join(DATA_DIR, "properties.parquet").replace("\\", "/")
REL_TYPES_PATH = os.path.join(DATA_DIR, "relation_types.parquet").replace("\\", "/")

def clean_wiki_paragraph(ext: str) -> str:
    if not ext:
        return ""
    text = ext.replace('\u0301', '')
    paras = [p.strip() for p in text.split('\n') if p.strip()]
    if not paras:
        return ""
    first_p = paras[0]

    life_match = re.search(r'\((?:[^)]*?)(\b\d{1,4}\s*(?:г\.|в\.|до н\.э\.)?\s*—\s*\d{1,4}\s*(?:г\.|в\.)?)(?:[^)]*?)\)', first_p)
    dates = f" ({life_match.group(1)})" if life_match else ""

    # Replace parenthesized language notes
    cleaned = re.sub(r'\s*\((?:[а-яА-Яa-zA-Z\.\s\-\—,;:]*(?:англ\.|яп\.|лат\.|исп\.|нем\.|фр\.|греч\.|араб\.|порт\.|кит\.|ивр\.|МФА:|произн\.|букв\.)[^)]*)\)', dates, first_p)
    cleaned = re.sub(r'\s*\(\s*\)', '', cleaned)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()

    if len(cleaned) < 30 or cleaned.endswith(('—', ':', ',', '(')):
        cleaned = first_p

    abbrevs = [
        'г.', 'в.', 'вв.', 'гг.', 'ок.', 'т.е.', 'т.д.', 'т.п.', 'руб.', 'коп.', 
        'им.', 'ул.', 'проф.', 'акад.', 'млн.', 'млрд.', 'тыс.', 'н.э.', 'до н.э.',
        'род.', 'англ.', 'яп.', 'лат.', 'исп.', 'нем.', 'фр.', 'греч.', 'араб.', 'порт.', 'кит.', 'разг.', 'нид.'
    ]
    protected = cleaned
    for a in abbrevs:
        protected = re.sub(r'\b' + re.escape(a), a.replace('.', '@DOT@'), protected)

    def mask_parens(m):
        return m.group(0).replace('.', '@DOT@')
    protected = re.sub(r'\([^)]*\)', mask_parens, protected)

    sentences = re.split(r'(?<=[.!?])\s+(?=[А-ЯЁA-Z«"\(])', protected)
    if sentences:
        res = sentences[0]
        if len(sentences) > 1 and len(res) < 180:
            res += " " + sentences[1]
        res = res.replace('@DOT@', '.')
        res = re.sub(r'\s+', ' ', res).strip()
        if not res.endswith(('.', '!', '?', '»')):
            res += '.'
        return res
    return first_p

def main():
    con = duckdb.connect()

    # 1. Сначала загружаем текущие таблицы
    print("1. Загрузка таблиц в память DuckDB...")
    con.execute(f"CREATE TABLE entities AS SELECT * FROM '{ENTITIES_PATH}';")
    con.execute(f"CREATE TABLE links AS SELECT * FROM '{LINKS_PATH}';")
    con.execute(f"CREATE TABLE facts AS SELECT * FROM '{FACTS_PATH}';")
    con.execute(f"CREATE TABLE timeline AS SELECT * FROM '{TIMELINE_PATH}';")

    # 2. Обогащаем Блич (#4378)
    print("2. Обогащение статьи 'Блич' (#4378)...")
    bleach_summary = (
        "«Блич» (Bleach) — популярная сёнэн-манга Тайто Кубо и её аниме-адаптации. "
        "Выходила в журнале Weekly Shōnen Jump с августа 2001 по август 2016 года (74 тома, 686 глав). "
        "Сюжет рассказывает о пятнадцатилетнем старшекласснике Ичиго Куросаки, который случайно получает "
        "сверхъестественные силы проводника душ (синигами) и берёт на себя обязанность защищать людей от злых духов "
        "(«пустых») и препровождать души умерших в загробный мир («Общество душ»)."
    )
    con.execute("UPDATE entities SET summary_ru = ?, category = 'Серия манги и аниме' WHERE id = 4378;", (bleach_summary,))

    # Факты Блича
    con.execute("DELETE FROM facts WHERE subject_id = 4378;")
    con.execute("INSERT INTO facts VALUES (4378, 12, NULL, NULL, '2001-08-07');") # Дата выхода
    con.execute("INSERT INTO facts VALUES (4378, 22, NULL, 74.0, NULL);")         # Количество томов

    # Таймлайн Блича
    con.execute("DELETE FROM timeline WHERE entity_id = 4378;")
    con.execute("INSERT INTO timeline VALUES (4378, 2001, 'выпуск', '2001-08-07');")

    # Связи Блича
    # Удаляем старые связи для чистоты
    con.execute("DELETE FROM links WHERE source_id = 4378 OR (target_id = 4378 AND relation_id IN (34, 71, 72));")

    bleach_out = [
        (4378, 72181, 34),   # Автор: Кубо, Тайто
        (4378, 183804, 31),  # Композитор: Сагису, Сиро
        (4378, 52352, 36),   # Издатель: Shueisha
        (4378, 29314, 3),    # Часть: Weekly Shonen Jump
        (4378, 80058, 68),   # Киностудия: Studio Pierrot
        (4378, 6798, 69),    # Адаптация: Блич: Тысячелетняя кровавая война
        (4378, 315, 73),     # Страна создания: Япония
        (4378, 11269, 66),   # Жанр: боевик
        (4378, 11265, 66),   # Жанр: приключения
        (4378, 16648, 66),   # Жанр: фэнтези
        # Фракции
        (4378, 52303, 4),    # Состоит из частей: Готэй 13
        (4378, 151784, 4),   # Состоит из частей: Арранкар
        (4378, 226595, 4),   # Состоит из частей: Вайзарды
    ]

    # Персонажи (входящие и исходящие)
    char_ids = [
        65028,   # Ичиго Куросаки (Главный герой)
        119692,  # Рукия Кучики
        80097,   # Соскэ Айдзэн
        89448,   # Орихимэ Иноуэ
        222171,  # Урю Исида
        251700,  # Ясутора Садо
        200172,  # Бякуя Кучики
        160678,  # Тосиро Хицугая
        233388,  # Рэндзи Абараи
        215889,  # Йоруичи Шихоин
    ]

    for cid in char_ids:
        bleach_out.append((4378, cid, 71)) # Персонажи
        con.execute("INSERT INTO links VALUES (?, 72, 4378);", (cid,)) # Появляется в произведении

    for src, tgt, rel in bleach_out:
        con.execute("INSERT INTO links VALUES (?, ?, ?);", (src, rel, tgt))

    print(f"   Связи Блича обновлены (добавлено {len(bleach_out)} исходящих и {len(char_ids)} входящих).")

    # 3. Батчевый ремонт обрезанных описаний
    print("3. Поиск обрезанных описаний для восстановления через Wikipedia API...")
    cut_entities = con.execute("""
        SELECT id, name
        FROM entities
        WHERE summary_ru LIKE '%англ.'
           OR summary_ru LIKE '%яп.'
           OR summary_ru LIKE '%лат.'
           OR summary_ru LIKE '%исп.'
           OR summary_ru LIKE '%араб.'
           OR summary_ru LIKE '%нем.'
           OR summary_ru LIKE '%фр.'
           OR summary_ru LIKE '%греч.'
           OR summary_ru LIKE '%порт.'
           OR summary_ru LIKE '%род.'
           OR summary_ru LIKE '%ок.'
           OR summary_ru LIKE '%разг.'
           OR summary_ru LIKE '%нид.'
           OR (summary_ru LIKE '%—' AND NOT summary_ru LIKE '%— %')
        ORDER BY id ASC;
    """).fetchall()

    print(f"Найдено обрезанных статей: {len(cut_entities)}")

    # Чиним первыми 1000 самых важных (по ID / популярности)
    to_fix = cut_entities[:1000]
    total_repaired = 0

    batch_size = 50
    for i in range(0, len(to_fix), batch_size):
        batch = to_fix[i:i+batch_size]
        title_to_id = {name: eid for eid, name in batch}
        titles_str = "|".join(list(title_to_id.keys()))

        url = "https://ru.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
            "action": "query",
            "prop": "extracts",
            "exintro": 1,
            "explaintext": 1,
            "redirects": 1,
            "titles": titles_str,
            "format": "json"
        })
        req = urllib.request.Request(url, headers={"User-Agent": "MiniWikiBatchRepair/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                
                # Обработка редиректов
                redirs = {r["to"]: r["from"] for r in data.get("query", {}).get("redirects", [])}
                pages = data.get("query", {}).get("pages", {})

                for pid, p in pages.items():
                    norm_title = p.get("title")
                    orig_title = redirs.get(norm_title, norm_title)
                    ext = p.get("extract", "")
                    eid = title_to_id.get(orig_title) or title_to_id.get(norm_title)
                    
                    if eid and ext:
                        cleaned = clean_wiki_paragraph(ext)
                        if cleaned and not cleaned.endswith(('англ.', 'яп.', 'лат.', 'род.', 'исп.', 'араб.', 'нем.', '—')):
                            con.execute("UPDATE entities SET summary_ru = ? WHERE id = ?;", (cleaned, eid))
                            total_repaired += 1
        except Exception as e:
            # print(f"Batch {i} error: {e}")
            pass

        if (i // batch_size) % 5 == 0:
            print(f"   Обработано {i + len(batch)}/{len(to_fix)} статей (восстановлено {total_repaired})...", flush=True)

    print(f"Всего восстановлено описаний: {total_repaired}")

    # Сохраняем обновленные таблицы
    print("4. Сохранение таблиц Parquet (ZSTD)...")
    con.execute(f"COPY entities TO '{ENTITIES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY links TO '{LINKS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY facts TO '{FACTS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY timeline TO '{TIMELINE_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    print("✓ Обновление базы успешно завершено!")

if __name__ == "__main__":
    main()
