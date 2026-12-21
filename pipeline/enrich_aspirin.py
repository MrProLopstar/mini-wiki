# -*- coding: utf-8 -*-
"""
Enriches entity 7069 (Aspirin / Acetylsalicylic acid) with complete associative links,
accurate pharmacological data, molar mass (180.16 g/mol), and rich summary.
"""

import os
import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet")
FACTS_PATH = os.path.join(DATA_DIR, "facts.parquet")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet")
SCHEMATICS_PATH = os.path.join(DATA_DIR, "schematics.parquet")

def enrich():
    con = duckdb.connect()

    print("=== 1. ОБНОВЛЕНИЕ СУЩНОСТИ 7069 (АСПИРИН) В ENTITIES.PARQUET ===")
    df_ent = con.sql(f"SELECT * FROM '{ENTITIES_PATH.replace('\\', '/')}'").df()
    
    # Обновляем 7069
    mask = df_ent['id'] == 7069
    df_ent.loc[mask, 'name'] = 'Аспирин (ацетилсалициловая кислота)'
    df_ent.loc[mask, 'category'] = 'Фармакология / НПВП (Анальгетики)'
    df_ent.loc[mask, 'summary_ru'] = (
        'Аспирин (ацетилсалициловая кислота) — легендарный лекарственный препарат, один из самых широко '
        'применяемых анальгетиков, антипиретиков и антиагрегантов в истории медицины (входит в список ЖНВЛП ВОЗ). '
        'Относится к группе нестероидных противовоспалительных препаратов (НПВП). Необратимо ингибирует ферменты '
        'циклооксигеназы (ЦОГ-1 и ЦОГ-2), блокируя биосинтез простагландинов (медиаторов боли и воспаления) '
        'и тромбоксана A₂. Широко применяется для снятия головной и зубной боли, снижения лихорадки, '
        'а в кардиологических дозах (75–100 мг) — как золотой стандарт профилактики тромбообразования, '
        'инфаркта миокарда и ишемического инсульта.'
    )
    pq.write_table(pa.Table.from_pandas(df_ent), ENTITIES_PATH, compression='zstd')
    print("✓ entities.parquet обновлен")

    print("\n=== 2. ОБНОВЛЕНИЕ ФАКТОВ В FACTS.PARQUET ===")
    df_facts = con.sql(f"SELECT * FROM '{FACTS_PATH.replace('\\', '/')}'").df()
    
    # Удаляем старые ошибочные факты для 7069
    df_facts = df_facts[df_facts['subject_id'] != 7069]
    
    new_facts = [
        {'subject_id': 7069, 'property_id': 1, 'target_id': None, 'num_val': None, 'str_val': 'C₉H₈O₄'},
        {'subject_id': 7069, 'property_id': 15, 'target_id': None, 'num_val': 180.16, 'str_val': None}, # молярная масса г/моль
        {'subject_id': 7069, 'property_id': 10, 'target_id': None, 'num_val': 1.40, 'str_val': None},   # плотность г/см³
        {'subject_id': 7069, 'property_id': 11, 'target_id': None, 'num_val': 135.0, 'str_val': None},  # температура плавления °C
        {'subject_id': 7069, 'property_id': 2, 'target_id': None, 'num_val': 1897.0, 'str_val': '1897 г. (Феликс Хоффманн, Bayer)'},
        {'subject_id': 7069, 'property_id': 54, 'target_id': None, 'num_val': None, 'str_val': 'ЖНВЛП ВОЗ / АТХ: N02BA01, B01AC06'}
    ]
    import pandas as pd
    df_facts = pd.concat([df_facts, pd.DataFrame(new_facts)], ignore_index=True)
    pq.write_table(pa.Table.from_pandas(df_facts), FACTS_PATH, compression='zstd')
    print("✓ facts.parquet обновлен: масса 180.16 г/моль, t_пл 135°C, год 1897")

    print("\n=== 3. ДОБАВЛЕНИЕ АССОЦИАТИВНЫХ СВЯЗЕЙ В LINKS.PARQUET ===")
    df_links = con.sql(f"SELECT * FROM '{LINKS_PATH.replace('\\', '/')}'").df()

    links_to_add = [
        # (source, relation_id, target)
        (7069, 1, 37588),   # Аспирин -> является -> НПВП
        (7069, 1, 51781),   # Аспирин -> является -> Анальгетик
        (7069, 32, 383292), # Аспирин -> открыватель -> Феликс Хоффманн
        (7069, 40, 33122),  # Аспирин -> производитель -> Bayer
        (7069, 21, 40496),  # Аспирин -> предшественник/сырье -> Салициловая кислота
        (7069, 12, 5346),   # Аспирин -> лекарство/терапия -> Инфаркт миокарда
        (7069, 12, 58300),  # Аспирин -> лекарство/терапия -> Ишемический инсульт
        (7069, 12, 74690),  # Аспирин -> лекарство/терапия -> Тромбоз
        (7069, 12, 80847),  # Аспирин -> лекарство/терапия -> Головная боль
        (7069, 12, 92208),  # Аспирин -> лекарство/терапия -> Гипертермия
        (7069, 12, 33365),  # Аспирин -> лекарство/терапия -> Синдром Кавасаки
        (7069, 12, 91198),  # Аспирин -> лекарство/терапия -> Острая ревматическая лихорадка
        (7069, 5, 4799),    # Аспирин -> аналоги -> Парацетамол
        (7069, 5, 7858),    # Аспирин -> аналоги -> Ибупрофен
        (7069, 3, 393528),  # Аспирин -> часть целого -> Аспирин/Парацетамол/Кофеин

        # Обратные связи для связности графа
        (383292, 31, 7069), # Хоффманн -> изобретение -> Аспирин
        (33122, 49, 7069),  # Bayer -> продукт/бренд -> Аспирин
        (5346, 12, 7069),   # Инфаркт миокарда -> терапия -> Аспирин
        (58300, 12, 7069),  # Ишемический инсульт -> терапия -> Аспирин
        (74690, 12, 7069),  # Тромбоз -> терапия -> Аспирин
        (80847, 12, 7069),  # Головная боль -> терапия -> Аспирин
        (37588, 2, 7069),   # НПВП -> подкласс/препарат -> Аспирин
    ]

    existing_set = set(zip(df_links['source_id'], df_links['relation_id'], df_links['target_id']))
    new_rows = []
    for s, r, t in links_to_add:
        if (s, r, t) not in existing_set:
            new_rows.append({'source_id': s, 'relation_id': r, 'target_id': t})
            existing_set.add((s, r, t))

    if new_rows:
        df_links = pd.concat([df_links, pd.DataFrame(new_rows)], ignore_index=True)
        pq.write_table(pa.Table.from_pandas(df_links), LINKS_PATH, compression='zstd')
        print(f"✓ links.parquet обновлен: добавлено {len(new_rows)} новых связей")
    else:
        print("✓ Все связи уже присутствовали")

    print("\n=== 4. ОБНОВЛЕНИЕ SCHEMATICS.PARQUET ДЛЯ АСПИРИНА ===")
    df_sch = con.sql(f"SELECT * FROM '{SCHEMATICS_PATH.replace('\\', '/')}'").df()
    sch_mask = df_sch['entity_id'] == 7069
    art = """
              O
             //
            C — OH  [ Карбоксильная группа: -COOH ]
           /
      ====C====
     //       \\\\
    C          C — O — C == O  [ Ацетокси-группа: -OCOCH₃ ]
    |  БЕНЗОЛ  |       |         (Необратимо ингибирует фермент ЦОГ)
    C          C       CH₃
     \\\\       //
      ====C====
    """
    desc = (
        "Ацетилсалициловая кислота (C₉H₈O₄): сложный эфир салициловой и уксусной кислот. "
        "Ацетильная группа ковалентно связывается с серином в активном центре циклооксигеназ (ЦОГ-1 и ЦОГ-2), "
        "необратимо блокируя синтез тромбоксана A₂ и простагландинов."
    )
    if sch_mask.any():
        df_sch.loc[sch_mask, 'title'] = 'Аспирин: химическая структура и активные группы'
        df_sch.loc[sch_mask, 'mechanism_type'] = 'Фармакодинамика / Биохимия'
        df_sch.loc[sch_mask, 'ascii_art'] = art
        df_sch.loc[sch_mask, 'description'] = desc
    else:
        new_s = {
            'entity_id': 7069,
            'title': 'Аспирин: химическая структура и активные группы',
            'mechanism_type': 'Фармакодинамика / Биохимия',
            'ascii_art': art,
            'description': desc,
            'vector_dsl': ''
        }
        df_sch = pd.concat([df_sch, pd.DataFrame([new_s])], ignore_index=True)
    pq.write_table(pa.Table.from_pandas(df_sch), SCHEMATICS_PATH, compression='zstd')
    print("✓ schematics.parquet обновлен")
    print("\nГОТОВО!")

if __name__ == "__main__":
    enrich()
