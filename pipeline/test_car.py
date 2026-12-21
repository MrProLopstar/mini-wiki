import duckdb

con = duckdb.connect()
res = con.sql("SELECT id, name, category, summary_ru FROM 'mini-wiki/data/entities.parquet' WHERE LOWER(name) LIKE '%автомобиль%'").fetchall()
print(f"Найдено {len(res)} записей про автомобиль:")
for r in res[:10]:
    print(r)

res2 = con.sql("SELECT id, name, category, summary_ru FROM 'mini-wiki/data/entities.parquet' WHERE LOWER(name) LIKE '%машин%'").fetchall()
print(f"\nНайдено {len(res2)} записей про машин:")
for r in res2[:10]:
    print(r)
