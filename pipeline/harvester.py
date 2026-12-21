import urllib.request
import urllib.parse
import json
import time
import os
import sys

# Добавляем путь к pipeline
sys.path.append(os.path.dirname(__file__))
from schema import get_connection, export_to_parquet

WIKIDATA_SPARQL_URL = "https://query.wikidata.org/sparql"
USER_AGENT = "MiniWikiHarvester/1.0 (academic; compact-knowledge-extractor)"

def run_sparql(query: str, retries=2):
    url = WIKIDATA_SPARQL_URL + "?" + urllib.parse.urlencode({"query": query, "format": "json"})
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data.get("results", {}).get("bindings", [])
        except Exception as e:
            print(f"   [Попытка {attempt+1}/{retries}] Ошибка: {e}", flush=True)
            time.sleep(1)
    return []

class KnowledgeIndexer:
    def __init__(self, con):
        self.con = con
        self.entity_id_map = {}
        self.property_id_map = {}
        self.next_entity_id = 1
        self.next_property_id = 1
        self.facts_batch = []

    def get_or_create_property(self, code: str, name_ru: str, name_en: str, unit: str = None) -> int:
        if code in self.property_id_map:
            return self.property_id_map[code]
        p_id = self.next_property_id
        self.next_property_id += 1
        self.property_id_map[code] = p_id
        self.con.execute(
            "INSERT INTO properties VALUES (?, ?, ?, ?, ?)",
            [p_id, code, name_ru, name_en, unit]
        )
        return p_id

    def get_or_create_entity(self, qid: str, name_ru: str, name_en: str, category: str) -> int:
        if qid in self.entity_id_map:
            return self.entity_id_map[qid]
        e_id = self.next_entity_id
        self.next_entity_id += 1
        self.entity_id_map[qid] = e_id
        name_ru = name_ru or name_en or qid
        name_en = name_en or name_ru or qid
        self.con.execute(
            "INSERT INTO entities VALUES (?, ?, ?, ?, ?)",
            [e_id, qid, name_ru, name_en, category]
        )
        return e_id

    def add_fact(self, subj_id: int, prop_id: int, target_id: int = None, num_val: float = None, str_val: str = None):
        self.facts_batch.append((subj_id, prop_id, target_id, num_val, str_val))
        if len(self.facts_batch) >= 2000:
            self.flush_facts()

    def flush_facts(self):
        if not self.facts_batch:
            return
        self.con.executemany("INSERT INTO facts VALUES (?, ?, ?, ?, ?)", self.facts_batch)
        self.facts_batch.clear()

def harvest_countries(indexer: KnowledgeIndexer):
    print("🌍 [1/5] Сбор стран, столиц, континентов и параметров...", flush=True)
    p_capital = indexer.get_or_create_property("P36", "Столица", "Capital")
    p_continent = indexer.get_or_create_property("P30", "Континент", "Continent")
    p_pop = indexer.get_or_create_property("P1082", "Население", "Population", "чел.")
    p_area = indexer.get_or_create_property("P2046", "Площадь", "Area", "км²")

    query = """
    SELECT ?item ?itemLabel ?capital ?capitalLabel ?continent ?continentLabel ?pop ?area WHERE {
      ?item wdt:P31 wd:Q6256.
      ?item wdt:P36 ?capital.
      ?item wdt:P30 ?continent.
      OPTIONAL { ?item wdt:P1082 ?pop. }
      OPTIONAL { ?item wdt:P2046 ?area. }
      SERVICE wikibase:label { bd:serviceParam wikibase:language "ru,en". }
    }
    """
    rows = run_sparql(query)
    print(f"   -> Получено стран: {len(rows)}", flush=True)
    for r in rows:
        qid = r["item"]["value"].split("/")[-1]
        name = r.get("itemLabel", {}).get("value")
        subj_id = indexer.get_or_create_entity(qid, name, None, "Страна")

        if "capital" in r:
            cap_qid = r["capital"]["value"].split("/")[-1]
            cap_name = r.get("capitalLabel", {}).get("value")
            cap_id = indexer.get_or_create_entity(cap_qid, cap_name, None, "Город")
            indexer.add_fact(subj_id, p_capital, target_id=cap_id)

        if "continent" in r:
            cont_qid = r["continent"]["value"].split("/")[-1]
            cont_name = r.get("continentLabel", {}).get("value")
            cont_id = indexer.get_or_create_entity(cont_qid, cont_name, None, "Континент")
            indexer.add_fact(subj_id, p_continent, target_id=cont_id)

        if "pop" in r:
            try:
                indexer.add_fact(subj_id, p_pop, num_val=float(r["pop"]["value"]))
            except ValueError:
                pass

        if "area" in r:
            try:
                indexer.add_fact(subj_id, p_area, num_val=float(r["area"]["value"]))
            except ValueError:
                pass
    indexer.flush_facts()

def harvest_elements(indexer: KnowledgeIndexer):
    print("🧪 [2/5] Сбор химических элементов таблицы Менделеева...", flush=True)
    p_symbol = indexer.get_or_create_property("P246", "Символ", "Symbol")
    p_num = indexer.get_or_create_property("P1086", "Атомный номер", "Atomic number")
    p_mass = indexer.get_or_create_property("P2067", "Атомная масса", "Atomic mass", "а.е.м.")

    query = """
    SELECT ?item ?itemLabel ?symbol ?num ?mass WHERE {
      ?item wdt:P31 wd:Q11344.
      ?item wdt:P246 ?symbol.
      ?item wdt:P1086 ?num.
      OPTIONAL { ?item wdt:P2067 ?mass. }
      SERVICE wikibase:label { bd:serviceParam wikibase:language "ru,en". }
    }
    """
    rows = run_sparql(query)
    print(f"   -> Получено химических элементов: {len(rows)}", flush=True)
    for r in rows:
        qid = r["item"]["value"].split("/")[-1]
        name = r.get("itemLabel", {}).get("value")
        subj_id = indexer.get_or_create_entity(qid, name, None, "Химический элемент")

        if "symbol" in r:
            indexer.add_fact(subj_id, p_symbol, str_val=r["symbol"]["value"])
        if "num" in r:
            try:
                indexer.add_fact(subj_id, p_num, num_val=float(r["num"]["value"]))
            except ValueError:
                pass
        if "mass" in r:
            try:
                indexer.add_fact(subj_id, p_mass, num_val=float(r["mass"]["value"]))
            except ValueError:
                pass
    indexer.flush_facts()

def harvest_astronomy(indexer: KnowledgeIndexer):
    print("🪐 [3/5] Сбор планет и тел Солнечной системы...", flush=True)
    p_orbit = indexer.get_or_create_property("P397", "Вращается вокруг", "Orbits")
    p_radius = indexer.get_or_create_property("P2120", "Радиус", "Radius", "км")

    query = """
    SELECT ?item ?itemLabel ?parent ?parentLabel ?radius WHERE {
      ?item wdt:P31 wd:Q634.
      OPTIONAL { ?item wdt:P397 ?parent. }
      OPTIONAL { ?item wdt:P2120 ?radius. }
      SERVICE wikibase:label { bd:serviceParam wikibase:language "ru,en". }
    }
    """
    rows = run_sparql(query)
    print(f"   -> Получено планет: {len(rows)}", flush=True)
    for r in rows:
        qid = r["item"]["value"].split("/")[-1]
        name = r.get("itemLabel", {}).get("value")
        subj_id = indexer.get_or_create_entity(qid, name, None, "Астрономия")

        if "parent" in r:
            par_qid = r["parent"]["value"].split("/")[-1]
            par_name = r.get("parentLabel", {}).get("value")
            par_id = indexer.get_or_create_entity(par_qid, par_name, None, "Астрономия")
            indexer.add_fact(subj_id, p_orbit, target_id=par_id)

        if "radius" in r:
            try:
                indexer.add_fact(subj_id, p_radius, num_val=float(r["radius"]["value"]))
            except ValueError:
                pass
    indexer.flush_facts()

def harvest_constants(indexer: KnowledgeIndexer):
    print("⚛️  [4/5] Сбор физических законов и констант...", flush=True)
    p_val = indexer.get_or_create_property("P1181", "Числовое значение", "Numeric value")
    p_sym = indexer.get_or_create_property("P2534", "Формула / Обозначение", "Formula")

    query = """
    SELECT ?item ?itemLabel ?val ?sym WHERE {
      ?item wdt:P31 wd:Q1053008.
      OPTIONAL { ?item wdt:P1181 ?val. }
      OPTIONAL { ?item wdt:P2534 ?sym. }
      SERVICE wikibase:label { bd:serviceParam wikibase:language "ru,en". }
    } LIMIT 80
    """
    rows = run_sparql(query)
    print(f"   -> Получено констант: {len(rows)}", flush=True)
    for r in rows:
        qid = r["item"]["value"].split("/")[-1]
        name = r.get("itemLabel", {}).get("value")
        subj_id = indexer.get_or_create_entity(qid, name, None, "Физическая константа")

        if "val" in r:
            try:
                indexer.add_fact(subj_id, p_val, num_val=float(r["val"]["value"]))
            except ValueError:
                pass

        if "sym" in r:
            indexer.add_fact(subj_id, p_sym, str_val=r["sym"]["value"])
    indexer.flush_facts()

def harvest_scientists(indexer: KnowledgeIndexer):
    print("💡 [5/5] Сбор выдающихся ученых и их областей...", flush=True)
    p_field = indexer.get_or_create_property("P101", "Сфера деятельности", "Field of work")
    p_award = indexer.get_or_create_property("P166", "Награда", "Award received")

    query = """
    SELECT ?item ?itemLabel ?field ?fieldLabel WHERE {
      ?item wdt:P166 wd:Q7188.
      ?item wdt:P101 ?field.
      SERVICE wikibase:label { bd:serviceParam wikibase:language "ru,en". }
    } LIMIT 100
    """
    rows = run_sparql(query)
    print(f"   -> Получено записей ученых: {len(rows)}", flush=True)
    award_id = indexer.get_or_create_entity("Q7188", "Нобелевская премия по физике", "Nobel Prize in Physics", "Награда")
    for r in rows:
        qid = r["item"]["value"].split("/")[-1]
        name = r.get("itemLabel", {}).get("value")
        subj_id = indexer.get_or_create_entity(qid, name, None, "Ученый")
        indexer.add_fact(subj_id, p_award, target_id=award_id)

        if "field" in r:
            field_qid = r["field"]["value"].split("/")[-1]
            field_name = r.get("fieldLabel", {}).get("value")
            field_id = indexer.get_or_create_entity(field_qid, field_name, None, "Дисциплина")
            indexer.add_fact(subj_id, p_field, target_id=field_id)

    indexer.flush_facts()

def main():
    print("=" * 60)
    print("🚀 СТАРТ КОНВЕЙЕРА СБОРА ЗНАНИЙ МИРА (Parquet + ZSTD)")
    print("=" * 60)
    t0 = time.time()
    con = get_connection()
    indexer = KnowledgeIndexer(con)

    harvest_countries(indexer)
    harvest_elements(indexer)
    harvest_astronomy(indexer)
    harvest_constants(indexer)
    harvest_scientists(indexer)

    export_to_parquet(con)
    t1 = time.time()
    print("=" * 60)
    print(f"✨ Конвейер завершен за {t1 - t0:.1f} сек!")
    print("=" * 60)

if __name__ == "__main__":
    main()
