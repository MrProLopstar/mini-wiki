import duckdb

con = duckdb.connect()
print("=== ТЕСЛА В БАЗЕ ===")
res = con.execute("SELECT id, name, category, summary_ru FROM 'mini-wiki/data/entities.parquet' WHERE LOWER(name) LIKE '%тесла%'").fetchall()
for r in res:
    print(f"[#{r[0]}] {r[1]} | {r[2]}")
    print(f"  Summary: {r[3]}")
    links = con.execute("SELECT relation, target_id FROM 'mini-wiki/data/links.parquet' WHERE source_id = ?", [r[0]]).fetchall()
    print(f"  Links ({len(links)}):", links)

print("\n=== МАШИНА В БАЗЕ ===")
res_m = con.execute("SELECT id, name, category FROM 'mini-wiki/data/entities.parquet' WHERE LOWER(name) LIKE '%машин%'").fetchall()
print(f"Найдено {len(res_m)} записей со словом 'машин':")
for r in res_m[:10]:
    print(f"  [#{r[0]}] {r[1]} ({r[2]})")
