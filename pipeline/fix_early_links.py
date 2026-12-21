import os
import duckdb

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet").replace("\\", "/")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")

def main():
    con = duckdb.connect()
    con.execute(f"CREATE TABLE links AS SELECT * FROM '{LINKS_PATH}';")

    print("Исправление связей из раннего прототипа (source_id < 11000)...")

    # 1. Old 28 (where target is country/state) -> 77 (Гражданство)
    c_28 = con.execute("""
        UPDATE links 
        SET relation_id = 77 
        WHERE source_id < 11000 AND relation_id = 28;
    """).fetchall()
    print("   Исправлено связей гражданства (старый 28 -> 77):", con.execute("SELECT count(*) FROM links WHERE source_id < 11000 AND relation_id = 77;").fetchall()[0][0])

    # 2. Old 14 (where target is award/medal) -> 39 (Награда), or country -> 73 (Страна создания)
    # Сначала награды
    con.execute(f"""
        UPDATE links 
        SET relation_id = 39 
        WHERE source_id < 11000 AND relation_id = 14 
          AND target_id IN (
              SELECT id FROM '{ENTITIES_PATH}' 
              WHERE category ILIKE '%наград%' OR category ILIKE '%медал%' OR category ILIKE '%преми%' OR name ILIKE '%мяч%' OR name ILIKE '%орден%'
          );
    """)
    # Затем оставшиеся 14 в 73 (Страна создания)
    con.execute("""
        UPDATE links 
        SET relation_id = 73 
        WHERE source_id < 11000 AND relation_id = 14;
    """)

    # 3. Old 15 (где цель организация/клуб/университет) -> 40 (Организация / работодатель), иначе 76 (Страна)
    con.execute("""
        UPDATE links 
        SET relation_id = 40 
        WHERE source_id < 11000 AND relation_id = 15;
    """)

    # 4. Old 12 (Создатель) -> 33 (Создатель)
    con.execute("""
        UPDATE links 
        SET relation_id = 33 
        WHERE source_id < 11000 AND relation_id = 12;
    """)

    # 5. Old 13 (Киностудия) -> 68 (Киностудия / лейбл)
    con.execute("""
        UPDATE links 
        SET relation_id = 68 
        WHERE source_id < 11000 AND relation_id = 13;
    """)

    # 6. Old 26 (Работодатель) -> 40 (Организация / работодатель)
    con.execute("""
        UPDATE links 
        SET relation_id = 40 
        WHERE source_id < 11000 AND relation_id = 26;
    """)

    # 7. Old 22 (Изобретатель) -> 32 (Изобретатель / открыватель)
    con.execute("""
        UPDATE links 
        SET relation_id = 32 
        WHERE source_id < 11000 AND relation_id = 22;
    """)

    # 8. Old 24 (Основатель) -> 24 (Основатель) - совпадает
    # 9. Old 16 (Гражданство) -> 77 (Гражданство)
    con.execute("""
        UPDATE links 
        SET relation_id = 77 
        WHERE source_id < 11000 AND relation_id = 16;
    """)

    # 10. Old 6 (Подкласс) -> 2 (Подкласс)
    con.execute("""
        UPDATE links 
        SET relation_id = 2 
        WHERE source_id < 11000 AND relation_id = 6;
    """)

    # 11. Old 5 (Является) -> 1 (Является)
    con.execute("""
        UPDATE links 
        SET relation_id = 1 
        WHERE source_id < 11000 AND relation_id = 5;
    """)

    # 12. Удаляем точные дубликаты
    con.execute("""
        CREATE TABLE links_clean AS 
        SELECT DISTINCT source_id, relation_id, target_id 
        FROM links;
    """)

    con.execute(f"COPY links_clean TO '{LINKS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    print("✓ Связи в links.parquet успешно исправлены и очищены от аномалий!")

if __name__ == "__main__":
    main()
