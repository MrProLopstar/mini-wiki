# -*- coding: utf-8 -*-
"""
Injects universal compact Micro-Vector DSL diagrams into schematics.parquet.
Compiles each DSL stream into both Terminal ANSI Art and clean SVG Vector.
"""

import os
import sys
import duckdb

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from graphics.vector_engine import compile_vector_to_ascii, compile_vector_to_svg

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
SCHEMATICS_PATH = os.path.join(DATA_DIR, "schematics.parquet").replace("\\", "/")

# Universal Library of Vector DSL Diagrams
DIAGRAMS = {
    # 1. TCP/IP Стек протоколов
    "tcp_ip": {
        "entity_ids": [36905, 1668, 2273],
        "title": "Стек протоколов TCP/IP: инкапсуляция данных",
        "type": "Компьютерные сети / Сетевой стек",
        "desc": "Четырёхуровневая модель передачи данных с пошаговой инкапсуляцией заголовков: Данные -> TCP сегмент -> IP пакет -> Ethernet кадр.",
        "dsl": """
BOX 2 2 70 3 "Прикладной уровень (Application: HTTP, DNS, SSH, TLS)" double cyan
ARROW 37 5 37 7 green
BOX 2 7 70 3 "Транспортный уровень (Transport: TCP порты, UDP, сегментация)" single green
ARROW 37 10 37 12 green
BOX 2 12 70 3 "Сетевой уровень (Internet: IP адресация, ICMP, маршрутизация)" single yellow
ARROW 37 15 37 17 green
BOX 2 17 70 3 "Канальный и физический уровень (Network Access: Ethernet, MAC, Wi-Fi)" heavy magenta
TEXT 4 21 "Инкапсуляция: [Данные] -> [TCP|Данные] -> [IP|TCP|Данные] -> [MAC|IP|TCP|CRC]" white
"""
    },

    # 2. Клиент-Серверная архитектура
    "client_server": {
        "entity_ids": [53679, 2611],
        "title": "Архитектура Веб-приложения (Client-Server Flow)",
        "type": "Программная инженерия / Веб-системы",
        "desc": "Жизненный цикл HTTP/HTTPS запроса: от браузера клиента через DNS и балансировщик нагрузки к серверу приложений и реплицируемой БД.",
        "dsl": """
BOX 2 3 16 5 "Клиент / Web Browser" rounded cyan
DARR 18 5 24 5 yellow
BOX 24 3 14 5 "DNS & CDN Edge" single yellow
DARR 38 5 44 5 green
BOX 44 3 14 5 "Балансировщик Nginx / Envoy" single green
DARR 58 5 62 5 green
BOX 62 2 12 4 "App Server" single magenta
BOX 62 7 12 4 "App Server" single magenta
BOX 44 14 26 5 "База данных (PostgreSQL / DuckDB)" double blue
ARROW 68 11 68 14 cyan
TEXT 4 11 "1. HTTPS Request -> 2. DNS Resolve -> 3. TLS Terminate -> 4. SQL Query" white
"""
    },

    # 3. Нейронная сеть (Многослойный перцептрон)
    "neural_net": {
        "entity_ids": [24882, 94574, 468],
        "title": "Искусственная нейронная сеть: прямое распространение",
        "type": "Машинное обучение / Архитектура ИИ",
        "desc": "Многослойный перцептрон: входной слой признаков x, полносвязные скрытые слои с весами W и функциями активации ReLU, выходной слой вероятностей.",
        "dsl": """
TEXT 2 2 "Входной слой (X)" cyan
NODE 8 5 "x1" ● cyan
NODE 8 10 "x2" ● cyan
NODE 8 15 "x3" ● cyan

TEXT 26 2 "Скрытый слой (W, ReLU)" yellow
NODE 35 4 "h1" ◉ yellow
NODE 35 8 "h2" ◉ yellow
NODE 35 12 "h3" ◉ yellow
NODE 35 16 "h4" ◉ yellow

TEXT 56 2 "Выходной слой (Softmax)" green
NODE 65 7 "y1 (Класс A)" ⊗ green
NODE 65 13 "y2 (Класс B)" ⊗ green

LINE 10 5 33 4 gray
LINE 10 5 33 8 gray
LINE 10 10 33 8 gray
LINE 10 10 33 12 gray
LINE 10 15 33 12 gray
LINE 10 15 33 16 gray

ARROW 37 4 63 7 green
ARROW 37 8 63 7 green
ARROW 37 12 63 13 green
ARROW 37 16 63 13 green

TEXT 14 20 "y = σ(W₂ · ReLU(W₁ · x + b₁) + b₂)" white
"""
    },

    # 4. База данных и B-дерево
    "database_btree": {
        "entity_ids": [36202, 116649],
        "title": "B-дерево: сбалансированная структура индексов СУБД",
        "type": "Структуры данных / Базы данных",
        "desc": "Организация дискового индекса B-Tree: логарифмический поиск O(log N). Узлы ветвления направляют сканирование к листовым страницам с записями.",
        "dsl": """
BOX 25 2 26 3 "[ 20 | 50 | 80 ] (Root)" double cyan
ARROW 28 5 15 8 yellow
ARROW 38 5 38 8 yellow
ARROW 48 5 60 8 yellow

BOX 4 8 22 3 "[ 5 | 12 | 18 ] (Branch)" single yellow
BOX 28 8 22 3 "[ 27 | 35 | 44 ] (Branch)" single yellow
BOX 52 8 22 3 "[ 58 | 65 | 73 ] (Branch)" single yellow

ARROW 8 11 6 14 green
ARROW 19 11 20 14 green
ARROW 34 11 34 14 green
ARROW 60 11 60 14 green

BOX 2 14 12 3 "Лист [1..4]" rounded green
BOX 16 14 13 3 "Лист [5..11]" rounded green
BOX 31 14 13 3 "Лист [21..26]" rounded green
BOX 56 14 13 3 "Лист [51..57]" rounded green

LINE 14 15 16 15 magenta
LINE 29 15 31 15 magenta
TEXT 4 19 "Листовые узлы связаны двусвязным списком для быстрого RANGE SCAN (BETWEEN)" white
"""
    },

    # 5. Блокчейн
    "blockchain": {
        "entity_ids": [26151],
        "title": "Блокчейн: криптографическая цепь блоков транзакций",
        "type": "Криптография / Распределённые реестры",
        "desc": "Неизменяемая структура данных: каждый следующий блок включает криптографический хеш заголовка предыдущего блока SHA-256.",
        "dsl": """
BOX 2 3 20 12 "БЛОК #101" single cyan
TEXT 4 5 "Хеш: 0000a4f..." yellow
TEXT 4 7 "Пред.хеш: 00008b1..." gray
TEXT 4 9 "Merkle: 3c91d..." green
TEXT 4 11 "Nonce: 784219" white
TEXT 4 13 "Транзакции: 2450" cyan

ARROW 22 8 28 8 green

BOX 28 3 20 12 "БЛОК #102" single cyan
TEXT 30 5 "Хеш: 0000c1e..." yellow
TEXT 30 7 "Пред.хеш: 0000a4f..." green
TEXT 30 9 "Merkle: 8e42a..." green
TEXT 30 11 "Nonce: 194022" white
TEXT 30 13 "Транзакции: 1980" cyan

ARROW 48 8 54 8 green

BOX 54 3 20 12 "БЛОК #103" single cyan
TEXT 56 5 "Хеш: 00009f2..." yellow
TEXT 56 7 "Пред.хеш: 0000c1e..." green
TEXT 56 9 "Merkle: 11a5b..." green
TEXT 56 11 "Nonce: 450198" white
TEXT 56 13 "Транзакции: 3120" cyan

TEXT 2 17 "Proof-of-Work: нахождение Nonce, при котором SHA256(Заголовок) < Target" white
"""
    },

    # 6. Турбореактивный двигатель
    "jet_engine": {
        "entity_ids": [72730, 18116],
        "title": "Турбореактивный двигатель: проточная часть",
        "type": "Авиадвигателестроение / Термодинамика",
        "desc": "Схема одновального ТРД: воздухозаборник -> многоступенчатый осевой компрессор -> кольцевая камера сгорания -> газовая турбина -> реактивное сопло.",
        "dsl": """
TEXT 2 2 "[Воздухозаборник]" cyan
POLY 2,5 14,8 14,14 2,17 cyan
ARROW 2 11 12 11 cyan

TEXT 18 2 "[Компрессор]" yellow
BOX 16 6 14 10 "Ступени РК/НА" single yellow

TEXT 34 2 "[Камера сгорания]" red
BOX 32 7 14 8 "Керосин + T°" double red

TEXT 50 2 "[Турбина]" magenta
BOX 48 6 12 10 "Привод вала" single magenta

TEXT 64 2 "[Сопло]" green
POLY 62,7 72,5 72,17 62,15 green
ARROW 64 11 74 11 green

LINE 23 11 54 11 yellow
TEXT 20 18 "Общий вал компрессора и турбины (до 15 000 об/мин)" white
TEXT 4 20 "Тяга создаётся за счёт реактивной струи истекающих горячих газов (3-й закон Ньютона)" white
"""
    },

    # 7. Ядерный реактор (ВВЭР)
    "nuclear_reactor": {
        "entity_ids": [37595],
        "title": "Ядерный реактор ВВЭР: активная зона и первый контур",
        "type": "Ядерная энергетика / Физика реакторов",
        "desc": "Водо-водяной энергетический реактор: ядерное деление U-235 в активной зоне, поглощающие регулирующие стержни, перенос тепла под давлением 16 МПа в парогенератор.",
        "dsl": """
BOX 4 2 24 16 "Корпус реактора" heavy cyan
TEXT 6 4 "[Регулирующие стержни B4C]" yellow
LINE 8 6 8 11 yellow
LINE 12 6 12 11 yellow
LINE 16 6 16 11 yellow
LINE 20 6 20 11 yellow

BOX 6 11 20 5 "Активная зона: ТВЭЛ (U-235)" single red

ARROW 28 6 42 6 red
TEXT 30 5 "Горячая вода 320°C" red

BOX 42 3 16 14 "Парогенератор" rounded green
ARROW 42 14 28 14 cyan
TEXT 30 15 "Охлажд. 290°C" cyan

ARROW 58 5 66 5 yellow
BOX 66 3 8 7 "Турбина" single yellow
TEXT 66 11 "Электрогенератор" yellow
TEXT 4 20 "Замедлитель и теплоноситель — сверхчистая вода под давлением 160 атм (без кипения)" white
"""
    },

    # 8. Электродвигатель постоянного тока
    "electric_motor": {
        "entity_ids": [133899],
        "title": "Электродвигатель: сила Лоренца и вращающий момент",
        "type": "Электротехника / Электрические машины",
        "desc": "Взаимодействие тока рамки якоря с магнитным полем статора. Сила Ампера F = I·B·L создает вращающий момент; коллектор обеспечивает переключение полярности.",
        "dsl": """
BOX 4 4 12 12 "Статор: Магнитный полюс [ СЕВЕР (N) ]" heavy red
BOX 56 4 12 12 "Статор: Магнитный полюс [ ЮГ (S) ]" heavy blue

ARROW 16 7 56 7 cyan
ARROW 16 10 56 10 cyan
ARROW 16 13 56 13 cyan
TEXT 26 5 "Магнитные линии B ──►" cyan

BOX 28 7 16 6 "Якорь / Ротор" rounded yellow
ARROW 30 6 30 4 red
TEXT 32 4 "Сила F ↑" red
ARROW 42 14 42 16 red
TEXT 44 16 "Сила F ↓" red

TEXT 24 15 "Коллектор и щётки (+/-)" white
TEXT 4 19 "Момент сил: M = B · I · S · sin(α). Сила Лоренца вращает рамку непрерывно" white
"""
    },

    # 9. Трансформатор
    "transformer": {
        "entity_ids": [32877],
        "title": "Трансформатор: электромагнитная индукция",
        "type": "Электротехника / Преобразование энергии",
        "desc": "Замкнутый ферромагнитный сердечник. Переменный ток первичной обмотки создает магнитный поток Ф, наводящий ЭДС во вторичной обмотке (U1/U2 = N1/N2).",
        "dsl": """
BOX 18 3 36 14 "Ферромагнитный сердечник (Шихтованная сталь)" heavy gray

TEXT 2 7 "Вход U1 ~" cyan
LINE 10 8 18 8 cyan
LINE 10 10 18 10 cyan
LINE 10 12 18 12 cyan
TEXT 4 14 "Обмотка N1" cyan

TEXT 58 7 "Выход U2 ~" yellow
LINE 54 8 62 8 yellow
LINE 54 10 62 10 yellow
LINE 54 12 62 12 yellow
TEXT 58 14 "Обмотка N2" yellow

ARROW 24 5 48 5 green
ARROW 48 15 24 15 green
TEXT 28 9 "Магнитный поток" green
TEXT 32 11 "Φ(t) = Φ₀·cos(ωt)" green

TEXT 6 19 "Коэффициент трансформации: k = U₁/U₂ = N₁/N₂ = I₂/I₁" white
"""
    },

    # 10. Солнечная система
    "solar_system": {
        "entity_ids": [1176, 695, 1157, 2194],
        "title": "Солнечная система: порядок планет и строение",
        "type": "Астрономия / Планетология",
        "desc": "Центральная звезда Солнце (99.86% массы) и 8 планет: земная группа (Меркурий, Венера, Земля, Марс), пояс астероидов, газовые гиганты (Юпитер, Сатурн) и ледяные гиганты (Уран, Нептун).",
        "dsl": """
TEXT 2 1 "═══ СТРОЕНИЕ СОЛНЕЧНОЙ СИСТЕМЫ (ПОРЯДОК ПЛАНЕТ И ЗОНЫ) ═══" cyan
BOX 2 3 16 17 "СОЛНЦЕ" double yellow
TEXT 4 5 "Звезда G2V" yellow
TEXT 4 7 "99.86% массы" yellow
TEXT 4 9 "T = 5500 °C" yellow
TEXT 4 11 "D=1.39 млн км" yellow
TEXT 4 13 "Свет до Земли" yellow
TEXT 4 14 "8 мин 20 сек" yellow
TEXT 4 16 "Вращение:" yellow
TEXT 4 17 "25—35 суток" yellow

LINE 17 6 22 6 yellow
LINE 22 4 22 9 cyan

LINE 22 4 25 4 cyan
NODE 25 4 "Меркурий (0.39 а.е. │ кратеры, без атм.)" ● gray

LINE 22 5 25 5 yellow
NODE 25 5 "Венера   (0.72 а.е. │ CO₂, парниковый 465°C)" ● yellow

LINE 22 7 25 7 green
NODE 25 7 "Земля    (1.00 а.е. │ Океаны, жизнь, Луна)" ◉ green

LINE 22 9 25 9 red
NODE 25 9 "Марс     (1.52 а.е. │ Фобос, Деймос, Олимп)" ● red

LINE 17 11 74 11 gray
TEXT 42 11 " ПОЯС АСТЕРОИДОВ (Церера, Веста, 2.7 а.е.) " gray center

LINE 17 16 22 16 yellow
LINE 22 13 22 19 yellow

LINE 22 13 25 13 yellow
NODE 25 13 "Юпитер  (5.20 а.е. │ Газовый, 95 спутников)" ◉ yellow

LINE 22 15 25 15 yellow
NODE 25 15 "Сатурн  (9.58 а.е. │ Кольца льда, 146 спутн.)" ◉ yellow

LINE 22 17 25 17 cyan
NODE 25 17 "Уран    (19.2 а.е. │ Ледяной, наклон 98°)" ● cyan

LINE 22 19 25 19 blue
NODE 25 19 "Нептун  (30.1 а.е. │ Ледяной, штормы, Тритон)" ● blue

LINE 2 21 74 21 gray
TEXT 38 21 " ПОЯС КОЙПЕРА И ОБЛАКО ООРТА (Плутон, Эрида, кометы) " gray center
"""
    },

    # 11. Внутреннее строение Земли
    "earth_layers": {
        "entity_ids": [695],
        "title": "Внутреннее геосферное строение Земли",
        "type": "Геофизика / Геология",
        "desc": "Слоистое радиальное строение: континентальная/океаническая кора (5-70 км), силикатная мантия (до 2900 км), жидкое внешнее ядро и твёрдое железо-никелевое внутреннее ядро.",
        "dsl": """
BOX 2 2 70 3 "Земная кора (литосфера): 5—70 км (граниты, базальты)" single green
ARROW 37 5 37 7 green
BOX 2 7 70 3 "Верхняя мантия и астеносфера: до 670 км (перидотит, вязкое течение)" single yellow
ARROW 37 10 37 12 yellow
BOX 2 12 70 3 "Нижняя мантия: до 2890 км (бриджманит, высокое давление)" single yellow
ARROW 37 15 37 17 red
BOX 2 17 70 3 "Внешнее ядро (жидкий Fe-Ni сплав): генерирует геомагнитное поле Земли" single red
ARROW 37 20 37 21 red
TEXT 18 22 "Внутреннее ядро: твёрдый кристаллический шар Fe-Ni (T ≈ 6000 K)" white
"""
    },

    # 12. Молекула Воды (H2O)
    "water_molecule": {
        "entity_ids": [2809],
        "title": "Молекула Воды (H₂O): угловая форма и водородная связь",
        "type": "Химия / Строение молекул",
        "desc": "Угловая конфигурация (угол 104.5°) за счёт sp3-гибридизации кислорода с 2 неподелёнными электронными парами. Высокий дипольный момент (1.85 D).",
        "dsl": """
NODE 36 6 "Кислород (δ-)" ◉ red

BOND 35 7 24 13 single cyan
BOND 37 7 48 13 single cyan

NODE 22 14 "Водород H (δ+)" ● white
NODE 50 14 "Водород H (δ+)" ● white

TEXT 32 10 "104.5°" yellow
DARR 25 14 47 14 yellow

TEXT 14 17 "····· Водородная связь (20 кДж/моль) ·····" gray
TEXT 6 19 "Полярность молекулы обеспечивает растворение солей и аномально высокую теплоёмкость" white
"""
    },

    # 13. Метан (CH4)
    "methane": {
        "entity_ids": [31167],
        "title": "Метан (CH₄): тетраэдрическая геометрия молекулы",
        "type": "Органическая химия / Углеводороды",
        "desc": "Идеальный тетраэдр: атом углерода в sp3-гибридизации связан с 4 атомами водорода углами ровно 109°28'.",
        "dsl": """
NODE 36 3 "H (Вершина)" ● white
BOND 36 4 36 8 single cyan

NODE 36 9 "Углерод C (sp³)" ◉ yellow

BOND 34 10 24 14 single cyan
NODE 22 15 "H (База 1)" ● white

BOND 38 10 48 14 single cyan
NODE 50 15 "H (База 2)" ● white

BOND 36 10 36 16 wedge cyan
NODE 36 17 "H (База 3, клиновидная связь)" ● white

TEXT 28 6 "109.5°" yellow
TEXT 8 19 "Простейший предельный углеводород, основа природного газа (энергия связей C-H: 439 кДж/моль)" white
"""
    },

    # 14. Молекула Глюкозы
    "glucose": {
        "entity_ids": [20857],
        "title": "D-Глюкоза (C₆H₁₂O₆): циклическая форма Хеуорса",
        "type": "Биохимия / Углеводы",
        "desc": "Шестичленное пиранозное полуацетальное кольцо. Основной энергетический субстрат клеточного метаболизма и гликолиза.",
        "dsl": """
TEXT 32 3 "CH₂OH" green
BOND 36 4 36 6 single cyan
TEXT 34 7 "C-5" yellow
BOND 38 7 48 9 single cyan
TEXT 50 9 "Кислород O" red
BOND 50 11 46 13 single cyan
TEXT 44 14 "C-1 (OH)" yellow

BOND 32 7 24 9 single cyan
TEXT 20 9 "C-4 (OH)" yellow
BOND 22 11 26 13 single cyan
TEXT 26 14 "C-3 (OH)" yellow
BOND 30 14 40 14 single cyan
TEXT 34 14 "C-2 (OH)" yellow

TEXT 6 17 "Гликолиз: C₆H₁₂O₆ + 2NAD⁺ + 2ADP + 2Pi ──► 2 Пируват + 2NADH + 2ATP" white
"""
    },

    # 15. Биологическая клетка
    "cell_biology": {
        "entity_ids": [7056],
        "title": "Эукариотическая клетка: компартменты и органеллы",
        "type": "Цитология / Клеточная биология",
        "desc": "Строение животной клетки: билипидная плазматическая мембрана, ядро с хроматином, эндоплазматический ретикулум, аппарат Гольджи и митохондрии.",
        "dsl": """
BOX 2 2 70 16 "Плазматическая мембрана (Билипидный фосфолипидный слой)" rounded green

BOX 6 5 24 10 "Клеточное Ядро" double cyan
TEXT 8 8 "Ядрышко (РНК)" yellow
TEXT 8 11 "Хроматин / ДНК" cyan

BOX 34 4 18 5 "Аппарат Гольджи" single magenta
BOX 34 10 18 5 "ЭПР (Рибосомы)" single yellow

BOX 54 5 16 5 "Митохондрия (АТФ)" rounded red
BOX 54 11 16 5 "Лизосома" single blue

TEXT 4 19 "Компартментализация обеспечивает независимое протекание биохимических процессов" white
"""
    },

    # 16. Митохондрия
    "mitochondria": {
        "entity_ids": [15981],
        "title": "Митохондрия: кристы и синтез АТФ",
        "type": "Биохимия / Энергетика клетки",
        "desc": "Двумембранная энергетическая станция клетки: межмембранный протонный градиент, цикл Кребса в матриксе и окислительное фосфорилирование АТФ-синтазой.",
        "dsl": """
BOX 4 2 66 16 "Внешняя мембрана (Порины)" rounded cyan
BOX 8 4 58 12 "Внутренняя мембрана" rounded yellow

TEXT 12 6 "[Кристы: складки внутренней мембраны]" yellow
LINE 12 8 36 8 yellow
LINE 12 10 36 10 yellow

TEXT 40 8 "Матрикс (ЦТК / Цикл Кребса)" green
TEXT 40 10 "мтДНК и рибосомы 70S" cyan

TEXT 12 13 "АТФ-синтаза: поток протонов H⁺ вращает ротор FoF1 (АДФ + Фн ──► АТФ)" red
TEXT 4 19 "Хемиосмотическая теория Митчелла: синтез 36-38 молекул АТФ на 1 молекулу глюкозы" white
"""
    },

    # 17. Анатомия сердца и круги кровообращения
    "heart_anatomy": {
        "entity_ids": [8322, 158350],
        "title": "Четырёхкамерное сердце и круги кровообращения",
        "type": "Анатомия человека / Кардиология",
        "desc": "Малый (легочный) и большой (системный) круги: правые отделы перекачивают венозную кровь в лёгкие, левые отделы нагнетают оксигенированную кровь в аорту.",
        "dsl": """
BOX 4 3 28 6 "Правое предсердие (ПП)" single blue
BOX 36 3 28 6 "Левое предсердие (ЛП)" single red

ARROW 18 9 18 12 blue
ARROW 50 9 50 12 red

BOX 4 12 28 6 "Правый желудочек (ПЖ)" double blue
BOX 36 12 28 6 "Левый желудочек (ЛЖ)" double red

ARROW 18 18 26 21 blue
TEXT 14 21 "──► В лёгкие (Малый круг)" blue

ARROW 50 18 58 21 red
TEXT 44 21 "──► В Аорту / Органы (Большой круг)" red

TEXT 4 1 "Венозная кровь (CO₂)" blue
TEXT 42 1 "Артериальная кровь (O₂)" red
"""
    },

    # 18. Курская битва (1943)
    "kursk_battle": {
        "entity_ids": [10246],
        "title": "Курская битва (1943): крушение операции «Цитадель»",
        "type": "Военная история / Карты сражений",
        "desc": "Схема Курского выступа: глубокоэшелонированная советская оборона (8 рубежей), отражение ударов немецких танковых клиньев у Понырей и Прохоровки.",
        "dsl": """
TEXT 2 2 "Северный фас (Центральный фронт: Рокоссовский)" cyan
BOX 4 4 28 3 "Оборона Поныри / Ольховатка" heavy cyan
ARROW 18 1 18 4 red
TEXT 10 0 "9-я армия Моделя (Тигры/Фердинанды) ↓" red

TEXT 28 9 "КУРСКИЙ ВЫСТУП (Красная Армия)" yellow
CURVE 10,7 28,10 45,7 60,11 yellow

TEXT 2 13 "Южный фас (Воронежский фронт: Ватутин)" cyan
BOX 4 15 28 3 "Оборонительный рубеж Обоянь" heavy cyan
BOX 38 15 28 3 "Прохоровское танковое поле" double yellow

ARROW 52 20 52 18 red
TEXT 36 21 "↑ 4-я танковая армия Гота и II танковый корпус СС" red
TEXT 4 23 "Результат: срыв блицкрига, контрнаступление «Кутузов» и «Румянцев», перелом в ВОВ" white
"""
    },

    # 19. Битва при Ватерлоо (1815)
    "waterloo_battle": {
        "entity_ids": [2480],
        "title": "Битва при Ватерлоо (1815): последнее сражение Наполеона",
        "type": "Военная история / Тактические схемы",
        "desc": "Позиция союзников Веллингтона на высотах Мон-Сен-Жан (каре), упорная оборона замка Угумон и решающий фланговый удар прусской армии Блюхера у Плансенуа.",
        "dsl": """
BOX 6 3 32 3 "Англо-голландцы (Веллингтон: каре пехоты)" heavy cyan
BOX 4 7 12 3 "Ферма Угумон" single cyan
BOX 24 7 14 3 "Ла-Э-Сент" single cyan

ARROW 20 15 20 10 red
ARROW 28 15 28 10 red
BOX 12 15 24 3 "Французы: Наполеон (Гвардия, Ней)" heavy red

ARROW 65 14 42 16 blue
BOX 44 14 28 3 "← Пруссаки (Блюхер, удар во фланг)" heavy blue

TEXT 4 20 "Отражение атак тяжёлой кавалерии Нея в каре, подход Блюхера к 17:00 и разгром Наполеона" white
"""
    },

    # 20. Куликовская битва (1380)
    "kulikovo_battle": {
        "entity_ids": [46045],
        "title": "Куликовская битва (1380): схема Засадного полка",
        "type": "Военная история / Карты сражений",
        "desc": "Расположение русских полков между реками Дон и Непрядва: Сторожевой, Передовой, Большой полк и внезапный сокрушительный удар Засадного полка в тыл ордынцам.",
        "dsl": """
TEXT 2 2 "Река Непрядва ~~~~~" cyan
LINE 0 3 20 3 cyan

BOX 14 5 18 3 "Передовой полк" single yellow
BOX 10 9 26 3 "БОЛЬШОЙ ПОЛК (Дмитрий Донской)" heavy cyan
BOX 2 9 7 3 "Полк левой руки" single cyan
BOX 38 9 7 3 "Полк правой руки" single cyan

TEXT 20 14 "Войска Мамая (Орда) ↑" red
ARROW 24 16 24 12 red

BOX 48 5 24 4 "ЗАСАДНЫЙ ПОЛК (Боброк, Серпуховской)" double green
ARROW 52 9 32 12 green
TEXT 40 10 "Удар во фланг и тыл!" green

TEXT 2 19 "Местность не давала ордынцам применить конный охват. Удар засады обратил войско Мамая в бегство" white
"""
    }
}

def main():
    con = duckdb.connect()

    print("=== 1. ОБНОВЛЕНИЕ ТАБЛИЦЫ SCHEMATICS.PARQUET С ПОЛЕМ VECTOR_DSL ===")
    con.execute(f"CREATE TABLE schematics_old AS SELECT * FROM '{SCHEMATICS_PATH}';")

    # Создаём новую структуру таблицы с полем vector_dsl
    con.execute("""
        CREATE TABLE schematics_new (
            id USMALLINT,
            entity_id UINTEGER,
            title VARCHAR,
            mechanism_type VARCHAR,
            ascii_art VARCHAR,
            description VARCHAR,
            svg_vector VARCHAR,
            vector_dsl VARCHAR
        );
    """)

    # Копируем старые схемы, если vector_dsl пока нет — генерируем базовый
    old_rows = con.execute("SELECT id, entity_id, title, mechanism_type, ascii_art, description, svg_vector FROM schematics_old;").fetchall()
    for r in old_rows:
        con.execute("""
            INSERT INTO schematics_new VALUES (?, ?, ?, ?, ?, ?, ?, ?);
        """, (r[0], r[1], r[2], r[3], r[4], r[5], r[6], ""))

    max_id = con.execute("SELECT COALESCE(MAX(id), 0) FROM schematics_new;").fetchall()[0][0]

    print(f"Старых схем скопировано: {len(old_rows)}")
    print(f"\n=== 2. КОМПИЛЯЦИЯ И ВНЕДРЕНИЕ НОВЫХ ВЕКТОРНЫХ СХЕМ (DSL) ===")

    inserted_count = 0
    updated_count = 0

    for key, data in DIAGRAMS.items():
        clean_dsl = data["dsl"].strip()
        # Компилируем арт и SVG с помощью движка!
        compiled_ascii = compile_vector_to_ascii(clean_dsl)
        compiled_svg = compile_vector_to_svg(clean_dsl, title=data["title"])

        for eid in data["entity_ids"]:
            # Проверяем, существует ли уже схема для этой сущности
            existing = con.execute("SELECT id FROM schematics_new WHERE entity_id = ?;", (eid,)).fetchall()
            if existing:
                sid = existing[0][0]
                con.execute("""
                    UPDATE schematics_new
                    SET title = ?, mechanism_type = ?, ascii_art = ?, description = ?, svg_vector = ?, vector_dsl = ?
                    WHERE id = ?;
                """, (data["title"], data["type"], compiled_ascii, data["desc"], compiled_svg, clean_dsl, sid))
                updated_count += 1
            else:
                max_id += 1
                con.execute("""
                    INSERT INTO schematics_new VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """, (
                    max_id,
                    eid,
                    data["title"],
                    data["type"],
                    compiled_ascii,
                    data["desc"],
                    compiled_svg,
                    clean_dsl
                ))
                inserted_count += 1

    total_schems = con.execute("SELECT count(*) FROM schematics_new;").fetchall()[0][0]
    print(f"✓ Добавлено новых схем: {inserted_count}")
    print(f"✓ Обновлено существующих: {updated_count}")
    print(f"✓ Всего универсальных схем в энциклопедии: {total_schems}")

    con.execute(f"COPY schematics_new TO '{SCHEMATICS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    print(f"✓ Таблица {SCHEMATICS_PATH} успешно записана с полем vector_dsl!")

if __name__ == "__main__":
    main()
