import duckdb
import os

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet").replace("\\", "/")

def fix_7975():
    con = duckdb.connect()
    con.execute(f"CREATE TABLE entities AS SELECT * FROM '{ENTITIES_PATH}';")
    con.execute(f"CREATE TABLE links AS SELECT * FROM '{LINKS_PATH}';")

    # 1. Исправляем Алмаз (#7975)
    almaz_summary = (
        "Алма́з (от пратюрк. almaz, буквально: «неподдающийся», через араб. ألماس‎ из др.-греч. ἀδάμας «несокрушимый») — "
        "минерал, кубическая аллотропная форма углерода. При нормальных условиях метастабилен. "
        "Обладает наивысшей среди минералов твердостью 10 по шкале Мооса и максимальной теплопроводностью среди твердых тел."
    )
    con.execute("""
        UPDATE entities 
        SET category = 'Минерал, кубическая аллотропная форма углерода',
            summary_ru = ?
        WHERE id = 7975;
    """, [almaz_summary])

    # Добавляем связанные сущности
    max_id = con.sql("SELECT MAX(id) FROM entities").fetchall()[0][0]

    links_to_create = [
        ("🧪 Состоит из", "Углерод (C)", "Химический элемент"),
        ("🔄 Аллотропный родственник", "Графит", "Аллотропная форма углерода"),
        ("💎 Эталон твердости (10)", "Шкала Мооса", "Шкала твердости минералов"),
        ("⛏️ Источник добычи", "Кимберлитовая трубка", "Месторождение алмазов"),
        ("🔹 Является", "Драгоценный камень", "Классификация минералов")
    ]

    for rel, t_name, t_cat in links_to_create:
        t_row = con.execute("SELECT id FROM entities WHERE name = ?", [t_name]).fetchall()
        if t_row:
            t_id = t_row[0][0]
        else:
            max_id += 1
            t_id = max_id
            con.execute("INSERT INTO entities VALUES (?, ?, ?, NULL)", [t_id, t_name, t_cat])
        con.execute("INSERT INTO links VALUES (7975, ?, ?)", [rel, t_id])

    con.execute(f"COPY entities TO '{ENTITIES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY links TO '{LINKS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    print("Сущность #7975 (Алмаз) успешно обновлена со всеми связями!")

if __name__ == "__main__":
    fix_7975()
