import sys
sys.stdout.reconfigure(encoding='utf-8')
import duckdb

con = duckdb.connect()

# Сколько у нас фактов с датами?
dates_cnt = con.execute("""
    SELECT p.name, count(*) as cnt, min(f.str_val) as min_date, max(f.str_val) as max_date
    FROM 'mini-wiki/data/facts.parquet' f
    JOIN 'mini-wiki/data/properties.parquet' p ON f.property_id = p.id
    WHERE f.property_id IN (12, 13, 14, 2)
    GROUP BY p.name
""").fetchdf()
print("ФАКТЫ С ДАТАМИ:")
print(dates_cnt.to_string())

# Сколько у нас связей предшественник / преемник?
pred_cnt = con.execute("""
    SELECT r.id, r.name, count(*) as cnt
    FROM 'mini-wiki/data/links.parquet' l
    JOIN 'mini-wiki/data/relation_types.parquet' r ON l.relation_id = r.id
    WHERE r.id IN (21, 22, 27, 28, 29)
    GROUP BY r.id, r.name
""").fetchdf()
print("\nСВЯЗИ ПРЕДШЕСТВЕННИК / ПРЕЕМНИК:")
print(pred_cnt.to_string())
