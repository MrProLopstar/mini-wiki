import duckdb
import re
from collections import Counter

con = duckdb.connect()

print("=" * 70)
print("🔍 ГЛОБАЛЬНЫЙ АУДИТ ВСЕЙ БАЗЫ ДАННЫХ (444 050 СУЩНОСТЕЙ)")
print("=" * 70)

# 1. АУДИТ КАТЕГОРИЙ
print("\n[1] АУДИТ КАТЕГОРИЙ...")
cat_df = con.execute("""
    SELECT category, count(*) as cnt 
    FROM 'mini-wiki/data/entities.parquet' 
    GROUP BY category 
    ORDER BY cnt DESC
""").df()

print(f"Всего уникальных категорий: {len(cat_df):,}")

# Ищем подозрительные категории
suspicious_cats = []
for _, r in cat_df.iterrows():
    c = str(r['category'])
    cnt = r['cnt']
    c_lower = c.lower().strip()
    # Проверки на заглушки, обрывки, непереведённый английский, глаголы, предлоги, числительные
    if c_lower in ('понятие', 'термин', 'объект', 'сущность', 'крупнейшая', 'одна', 'десятки тысяч', 'сорок второе', 'none', ''):
        suspicious_cats.append((c, cnt, "Явная заглушка/обрывок"))
    elif re.search(r'^[a-z]', c):
        suspicious_cats.append((c, cnt, "С маленькой буквы"))
    elif re.search(r'^[a-zA-Z\s\'-]+$', c) and cnt > 5:
        suspicious_cats.append((c, cnt, "Полностью на английском"))
    elif len(c) > 40:
        suspicious_cats.append((c, cnt, "Слишком длинное название категории"))
    elif any(c_lower.startswith(w) for w in ('в ', 'на ', 'с ', 'из ', 'для ', 'по ', 'о ')):
        suspicious_cats.append((c, cnt, "Начинается с предлога"))

print(f"Найдено подозрительных категорий: {len(suspicious_cats)}")
for c, cnt, reason in suspicious_cats[:25]:
    print(f"  • '{c}' ({cnt:,} шт.) — {reason}")

# 2. АУДИТ ОПИСАНИЙ (РЕЗЮМЕ)
print("\n[2] АУДИТ ОПИСАНИЙ (РЕЗЮМЕ)...")
sum_stats = con.execute("""
    SELECT 
        COUNT(*) as total,
        COUNT(CASE WHEN summary_ru IS NULL OR length(trim(summary_ru)) = 0 THEN 1 END) as empty,
        COUNT(CASE WHEN regexp_matches(summary_ru, '^[а-яёa-z]') THEN 1 END) as lower_start,
        COUNT(CASE WHEN summary_ru ILIKE '%энциклопедическая статья%' THEN 1 END) as enc_art,
        COUNT(CASE WHEN summary_ru ILIKE '%связанная сущность%' THEN 1 END) as rel_ent,
        COUNT(CASE WHEN summary_ru ILIKE '%общие знания%' THEN 1 END) as gen_know,
        COUNT(CASE WHEN summary_ru ILIKE '%— понятие.%' OR summary_ru ILIKE '%— термин.%' OR summary_ru ILIKE '%— объект.%' THEN 1 END) as dummy_end,
        COUNT(CASE WHEN summary_ru ILIKE '%&quot;%' OR summary_ru ILIKE '%&amp;%' OR summary_ru ILIKE '%&#%' THEN 1 END) as html_entities
    FROM 'mini-wiki/data/entities.parquet'
""").df()
print(sum_stats.to_string())

# 3. АУДИТ ФАКТОВ
print("\n[3] АУДИТ ФАКТОВ...")
facts_stats = con.execute("""
    SELECT 
        p.id, p.name, p.unit, count(*) as cnt,
        min(f.num_val) as min_val, max(f.num_val) as max_val
    FROM 'mini-wiki/data/facts.parquet' f
    JOIN 'mini-wiki/data/properties.parquet' p ON f.property_id = p.id
    GROUP BY p.id, p.name, p.unit
    ORDER BY p.id
""").df()
print(facts_stats.to_string())

# Ищем аномалии массы (кг для микромолекул)
chem_mass = con.execute("""
    SELECT count(*) 
    FROM 'mini-wiki/data/facts.parquet' f
    JOIN 'mini-wiki/data/entities.parquet' e ON f.subject_id = e.id
    WHERE f.property_id = 15 AND (e.category ILIKE '%хим%' OR e.category ILIKE '%фарм%' OR e.category ILIKE '%веществ%')
""").fetchall()[0][0]
print(f"Химических сущностей с массой (property 15): {chem_mass}")

# 4. АУДИТ СВЯЗЕЙ (LINKS)
print("\n[4] АУДИТ СВЯЗЕЙ...")
links_stats = con.execute("""
    SELECT 
        COUNT(*) as total_links,
        COUNT(DISTINCT relation_id) as unique_rels,
        COUNT(CASE WHEN source_id = target_id THEN 1 END) as self_loops
    FROM 'mini-wiki/data/links.parquet'
""").df()
print(links_stats.to_string())

# Битые ссылки (foreign keys)
broken_src = con.execute("""
    SELECT count(*) 
    FROM 'mini-wiki/data/links.parquet' l
    LEFT JOIN 'mini-wiki/data/entities.parquet' e ON l.source_id = e.id
    WHERE e.id IS NULL
""").fetchall()[0][0]
broken_tgt = con.execute("""
    SELECT count(*) 
    FROM 'mini-wiki/data/links.parquet' l
    LEFT JOIN 'mini-wiki/data/entities.parquet' e ON l.target_id = e.id
    WHERE e.id IS NULL
""").fetchall()[0][0]
print(f"Битых исходящих ссылок: {broken_src}, битых входящих: {broken_tgt}")

# 5. СХЕМЫ
print("\n[5] АУДИТ СХЕМ...")
schem_count = con.execute("SELECT count(*) FROM 'mini-wiki/data/schematics.parquet'").fetchall()[0][0]
print(f"Всего схем в базе: {schem_count}")
