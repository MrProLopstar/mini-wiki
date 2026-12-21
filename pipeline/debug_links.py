import duckdb
con = duckdb.connect()
print("Entities matching алмаз:")
print(con.sql("SELECT id, name FROM 'mini-wiki/data/entities.parquet' WHERE LOWER(name) LIKE '%алмаз%'").fetchall())
print("\nLinks from 7975:")
print(con.sql("SELECT * FROM 'mini-wiki/data/links.parquet' WHERE source_id = 7975").fetchall())
print("\nAll links:")
print(con.sql("SELECT * FROM 'mini-wiki/data/links.parquet' LIMIT 15").fetchall())
