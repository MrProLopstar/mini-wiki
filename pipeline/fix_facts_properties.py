import sys
sys.stdout.reconfigure(encoding='utf-8')
import duckdb
import os

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet").replace("\\", "/")
PROPERTIES_PATH = os.path.join(DATA_DIR, "properties.parquet").replace("\\", "/")

con = duckdb.connect()

# 1. Обновляем properties.parquet
PROPERTIES_SETUP = [
    (1,  "Химическая формула", None),
    (2,  "Год открытия / события", "год н.э."),
    (3,  "Температура процесса", "°C"),
    (4,  "Эффективность / Выход", "%"),
    (5,  "Твердость", "HRC"),
    (6,  "Длительность воздействия", "мин"),
    (7,  "Смертность без лечения", "%"),
    (8,  "Смертность с протоколом", "%"),
    (9,  "Напряжение ячейки", "Вольт"),
    (10, "Плотность", "г/см³"),
    (11, "Температура плавления", "°C"),
    (12, "Дата выхода / публикации", None),
    (13, "Дата рождения", None),
    (14, "Дата смерти", None),
    (15, "Масса", "кг"),
    (16, "Население", "чел."),
    (17, "Площадь", "км²"),
    (18, "Количество серий", "эп."),
    (19, "Температура кипения", "°C"),
    (20, "Символ элемента", None),
    (21, "Атомный номер", None),
    (22, "Количество томов", "т."),
    (23, "Твердость по Моосу", "из 10")
]

con.execute("CREATE TABLE properties (id USMALLINT PRIMARY KEY, name VARCHAR, unit VARCHAR);")
for row in PROPERTIES_SETUP:
    con.execute("INSERT INTO properties VALUES (?, ?, ?)", row)
con.execute(f"COPY properties TO '{PROPERTIES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
print("✅ properties.parquet приведен к 23 каноническим свойствам.")

# 2. Перемапливаем facts
con.execute(f"CREATE TABLE facts AS SELECT * FROM '{FACTS_PATH}';")

print("Facts before migration:", con.execute("SELECT count(*) FROM facts").fetchall()[0][0])

# Переносим свойства
# 1 -> 12 (Дата выхода / публикации)
con.execute("UPDATE facts SET property_id = 12 WHERE property_id = 1 AND str_val SIMILAR TO '[0-9]{4}-[0-9]{2}-[0-9]{2}%';")
# 2 -> 13 (Дата рождения)
con.execute("UPDATE facts SET property_id = 13 WHERE property_id = 2 AND str_val SIMILAR TO '[0-9]{4}-[0-9]{2}-[0-9]{2}%';")
# 3 -> 14 (Дата смерти)
con.execute("UPDATE facts SET property_id = 14 WHERE property_id = 3 AND str_val SIMILAR TO '[0-9]{4}-[0-9]{2}-[0-9]{2}%';")
# 4 -> 18 (Количество серий)
con.execute("UPDATE facts SET property_id = 18 WHERE property_id = 4 AND subject_id > 300;")
# 5 -> 1 (Химическая формула)
con.execute("UPDATE facts SET property_id = 1 WHERE property_id = 5 AND str_val IS NOT NULL;")
# 6 -> 20 (Символ элемента)
con.execute("UPDATE facts SET property_id = 20 WHERE property_id = 6 AND str_val IS NOT NULL;")
# 7 -> 21 (Атомный номер)
con.execute("UPDATE facts SET property_id = 21 WHERE property_id = 7 AND num_val IS NOT NULL;")
# 8 -> 15 (Масса)
con.execute("UPDATE facts SET property_id = 15 WHERE property_id = 8 AND num_val IS NOT NULL;")
# 9 -> 11 (Температура плавления)
con.execute("UPDATE facts SET property_id = 11 WHERE property_id = 9 AND num_val IS NOT NULL;")
# 10 -> 19 (Температура кипения) для subject_id >= 10345
con.execute("UPDATE facts SET property_id = 19 WHERE property_id = 10 AND subject_id >= 10345;")
# 11 -> 10 (Плотность) для subject_id >= 10345
con.execute("UPDATE facts SET property_id = 10 WHERE property_id = 11 AND subject_id >= 10345;")
# 12 -> 23 (Твердость по Моосу) если num_val не NULL
con.execute("UPDATE facts SET property_id = 23 WHERE property_id = 12 AND num_val IS NOT NULL;")
# 13 -> 16 (Население) если num_val не NULL
con.execute("UPDATE facts SET property_id = 16 WHERE property_id = 13 AND num_val IS NOT NULL;")
# 14 -> 17 (Площадь) если num_val не NULL
con.execute("UPDATE facts SET property_id = 17 WHERE property_id = 14 AND num_val IS NOT NULL;")

con.execute(f"COPY (SELECT * FROM facts ORDER BY subject_id, property_id) TO '{FACTS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
print("✅ facts.parquet успешно перемаплен!")

# Проверяем для Наруто Шиппууден (57245)
check_57245 = con.execute(f"""
    SELECT f.subject_id, f.property_id, p.name, f.num_val, f.str_val, p.unit
    FROM facts f
    JOIN properties p ON f.property_id = p.id
    WHERE f.subject_id = 57245
""").fetchdf()
print("\nПроверка 57245:")
print(check_57245.to_string())
