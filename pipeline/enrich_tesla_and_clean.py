import duckdb
import os
import re

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
ENTITIES_PATH = os.path.join(DATA_DIR, "entities.parquet").replace("\\", "/")
REL_TYPES_PATH = os.path.join(DATA_DIR, "relation_types.parquet").replace("\\", "/")
LINKS_PATH = os.path.join(DATA_DIR, "links.parquet").replace("\\", "/")

def clean_summary_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace('\u0301', '')
    first_para = text.split('\n')[0].strip()
    
    life_match = re.search(r'\((?:[^)]*?)(\b\d{1,4}\s*(?:г\.|в\.|до н\.э\.)?\s*—\s*\d{1,4}\s*(?:г\.|в\.)?)(?:[^)]*?)\)', first_para)
    dates = f" ({life_match.group(1)})" if life_match else ""
    
    cleaned = re.sub(
        r'\s*\((?:от\s|род\.|яп\.|англ\.|лат\.|греч\.|араб\.|серб\.|нем\.|др\.-греч\.|фр\.|кит\.|ивр\.|МФА:|букв\.|произн\.|итал\.).*?\)',
        dates,
        first_para
    )
    cleaned = re.sub(r'\s*\(\s*\)', '', cleaned)
    
    abbrevs = ['г.', 'в.', 'вв.', 'гг.', 'ок.', 'т.е.', 'т.д.', 'т.п.', 'руб.', 'коп.', 'им.', 'ул.', 'проф.', 'акад.', 'млн.', 'млрд.', 'тыс.', 'н.э.', 'до н.э.']
    for a in abbrevs:
        cleaned = cleaned.replace(a, a.replace('.', '@@DOT@@'))
    
    sentences = re.split(r'(?<=[.!?])\s+', cleaned)
    if sentences:
        res = " ".join(sentences[:2]).replace('@@DOT@@', '.')
        res = re.sub(r'\s+', ' ', res).strip()
        return res
    return first_para

con = duckdb.connect()

# 1. Загружаем entities
con.execute(f"CREATE TABLE entities AS SELECT * FROM '{ENTITIES_PATH}';")

# 2. Исправляем обрезанные и замусоренные описания в базе
rows = con.execute("SELECT id, summary_ru FROM entities WHERE summary_ru IS NOT NULL").fetchall()
cleaned_count = 0
for eid, s in rows:
    cleaned = clean_summary_text(s)
    if cleaned != s:
        con.execute("UPDATE entities SET summary_ru = ? WHERE id = ?", (cleaned, eid))
        cleaned_count += 1
print(f"Очищено описаний в базе: {cleaned_count}")

# Точечные канонические описания для ключевых сущностей
con.execute("""
UPDATE entities 
SET summary_ru = 'Алмаз — минерал, кубическая аллотропная форма углерода. Обладает наивысшей твёрдостью среди природных материалов (10 по шкале Мооса).'
WHERE id = 7975;

UPDATE entities 
SET summary_ru = 'Никола Тесла (1856 — 1943) — инженер-электротехник, изобретатель в области электротехники и радиотехники. Широко известен благодаря вкладу в создание устройств, работающих на переменном токе, многофазных систем и электродвигателей.'
WHERE id = 880;

UPDATE entities 
SET summary_ru = 'Автомобиль — моторное безрельсовое дорожное транспортное средство, используемое для перевозки людей или грузов.'
WHERE id = 5965;
""")

# 3. Добавляем недостающие сущности (изобретения Теслы, машина и т.д.)
max_id = con.execute("SELECT MAX(id) FROM entities").fetchall()[0][0]
print(f"Текущий MAX ID в entities: {max_id}")

new_entities = [
    # id, name, category, summary_ru
    (max_id + 1, "машина", "Техника и механизмы", "Машина — техническое устройство, выполняющее механические движения для преобразования энергии, материалов и информации."),
    (max_id + 2, "Катушка Теслы", "Электротехника", "Резонансный трансформатор, производящий высокое электрическое напряжение высокой частоты. Изобретена Николой Теслой в 1891 году."),
    (max_id + 3, "Переменный ток", "Физика и электродинамика", "Электрический ток, который периодически изменяется по величине и направлению во времени. Основа современной глобальной энергосистемы."),
    (max_id + 4, "Асинхронный электродвигатель", "Машиностроение и электротехника", "Электрическая машина переменного тока, преобразующая электрическую энергию в механическую. Широко применяется в промышленности и на транспорте."),
    (max_id + 5, "Радиоуправление", "Радиотехника и телемеханика", "Метод беспроводного управления механизмами с помощью радиосигналов. Продемонстрирован Теслой в 1898 году на радиоуправляемой лодке."),
    (max_id + 6, "Турбина Теслы", "Машиностроение", "Безлопастная центростремительная турбина, использующая эффект пограничного слоя вязких жидкостей и газов. Запатентована Теслой в 1913 году."),
    (max_id + 7, "Медаль Эдисона", "Награды в науке и технике", "Высшая награда Института инженеров электротехники и электроники (IEEE) за выдающиеся достижения в области электротехники."),
    (max_id + 8, "Медаль Эллиота Крессона", "Награды в науке и технике", "Высшая награда Института Франклина, вручавшаяся за выдающиеся открытия в науке и технике."),
    (max_id + 9, "Медаль Джона Скотта", "Награды в науке и технике", "Престижная американская награда за изобретения, принесшие наибольшую практическую пользу человечеству."),
    (max_id + 10, "Westinghouse Electric", "Компании и промышленность", "Американская электротехническая корпорация, внедрившая систему переменного тока Теслы в промышленном масштабе."),
    (max_id + 11, "изобретатель", "Профессии", "Человек, создающий принципиально новые устройства, технические решения или методы."),
    (max_id + 12, "инженер-электрик", "Профессии", "Специалист по проектированию, разработке и обслуживанию электрических и электронных систем."),
    (max_id + 13, "физик", "Профессии", "Учёный, специалист в области физики, исследующий фундаментальные свойства материи и энергии."),
    (max_id + 14, "электротехника", "Отрасли науки и техники", "Область науки и техники, связанная с генерацией, передачей, распределением и практическим использованием электрической энергии."),
    (max_id + 15, "радиотехника", "Отрасли науки и техники", "Наука и техника передачи, приема и обработки информации с помощью электромагнитных волн.")
]

for row in new_entities:
    con.execute("INSERT INTO entities VALUES (?, ?, ?, ?)", row)
print(f"Добавлено {len(new_entities)} новых связанных сущностей.")

# Сохраняем обновленный entities.parquet
con.execute(f"COPY entities TO '{ENTITIES_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
print("entities.parquet успешно обновлен.")

# 4. Формируем связи (links)
# Загружаем текущие links
con.execute(f"CREATE TABLE links AS SELECT * FROM '{LINKS_PATH}';")

tesla_id = 880
car_id = 5965
mach_id = max_id + 1
coil_id = max_id + 2
ac_id = max_id + 3
motor_id = max_id + 4
rc_id = max_id + 5
turbine_id = max_id + 6
edison_medal_id = max_id + 7
cresson_medal_id = max_id + 8
scott_medal_id = max_id + 9
westinghouse_id = max_id + 10
inventor_id = max_id + 11
ee_id = max_id + 12
phys_id = max_id + 13
electrotech_id = max_id + 14
radiotech_id = max_id + 15

# Relations mapping:
# 1: 💡 Изобретения / работы
# 2: 👔 Профессия
# 3: 🔬 Сфера деятельности
# 4: 🏆 Награда
# 5: 🔹 Является
# 6: 🔺 Подкласс
# 22: ⚙️ Изобретатель
# 26: 🏢 Работодатель

new_links = [
    # Тесла -> изобретения
    (tesla_id, 1, coil_id),
    (tesla_id, 1, ac_id),
    (tesla_id, 1, motor_id),
    (tesla_id, 1, rc_id),
    (tesla_id, 1, turbine_id),
    
    # Тесла -> профессии
    (tesla_id, 2, inventor_id),
    (tesla_id, 2, ee_id),
    (tesla_id, 2, phys_id),
    
    # Тесла -> сферы
    (tesla_id, 3, electrotech_id),
    (tesla_id, 3, radiotech_id),
    
    # Тесла -> награды
    (tesla_id, 4, edison_medal_id),
    (tesla_id, 4, cresson_medal_id),
    (tesla_id, 4, scott_medal_id),
    
    # Тесла -> работодатель
    (tesla_id, 26, westinghouse_id),
    
    # Обратные связи: изобретения -> Тесла
    (coil_id, 22, tesla_id),
    (ac_id, 22, tesla_id),
    (motor_id, 22, tesla_id),
    (rc_id, 22, tesla_id),
    (turbine_id, 22, tesla_id),
    
    # Связи машины и автомобиля
    (mach_id, 6, car_id),       # Машина -> Подкласс -> Автомобиль
    (car_id, 5, mach_id),        # Автомобиль -> Является -> Машина
    
    # Алмаз -> углерод (id 18: Состоит из)
    (7975, 18, 309)             # Алмаз -> Состоит из -> углерод
]

for s_id, r_id, t_id in new_links:
    con.execute("INSERT INTO links VALUES (?, ?, ?)", (s_id, r_id, t_id))

print(f"Добавлено {len(new_links)} новых связей в links.")

con.execute(f"COPY (SELECT DISTINCT * FROM links ORDER BY source_id, relation_id) TO '{LINKS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
print("links.parquet успешно обновлен и сохранен.")
