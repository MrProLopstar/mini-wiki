# -*- coding: utf-8 -*-
"""
Adds a new batch of compact vector-DSL schematics to schematics.parquet.

The DSL is compiled into:
  * ANSI/Unicode art for the terminal and the native Rust engine;
  * responsive SVG for the web view;
  * the original DSL is stored in vector_dsl (~0.5-2 KB per diagram).

Usage:
  python pipeline/add_schematic_batch.py --dry-run
  python pipeline/add_schematic_batch.py
  python pipeline/add_schematic_batch.py --overwrite
"""

import argparse
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

import duckdb

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from graphics.vector_engine import compile_vector_to_ascii, compile_vector_to_svg  # noqa: E402

DATA_DIR = BASE_DIR / "data"
SCHEMATICS_PATH = DATA_DIR / "schematics.parquet"
ENTITIES_PATH = DATA_DIR / "entities.parquet"
BACKUP_DIR = DATA_DIR / "backups"

DIAGRAMS = {
    "neuron": {
        "entity_ids": [28090],
        "title": "Нейрон: дендриты, сома, аксон и синапс",
        "type": "Нейробиология / Строение клетки",
        "desc": "Нейрон принимает сигналы дендритами, суммирует их в соме и передаёт по аксону через синапс следующей клетке.",
        "dsl": """
TEXT 2 2 "ДЕНДРИТЫ: приём сигналов" cyan
LINE 2 5 22 10 cyan
LINE 2 18 22 13 cyan
LINE 8 3 22 10 cyan
BOX 22 8 18 7 "СОМА + ЯДРО" double yellow
BOX 44 9 18 4 "АКСОН" single green
LINE 62 11 66 11 green
NODE 68 11 "СИНАПС" ● magenta
TEXT 4 21 "Сигнал: дендриты -> сома -> аксон -> синапс" white
""",
    },
    "brain": {
        "entity_ids": [24415],
        "title": "Головной мозг: доли и основные отделы",
        "type": "Анатомия человека / Нейроанатомия",
        "desc": "Кора больших полушарий делится на лобную, теменную, височную и затылочную доли; ниже расположены мозжечок и ствол мозга.",
        "dsl": """
POLY 8,18 12,6 24,3 40,4 56,7 66,14 58,19 44,21 24,21 12,20 cyan
BOX 12 5 20 5 "ЛОБНАЯ ДОЛЯ" single cyan
BOX 34 5 16 5 "ТЕМЕННАЯ" single green
BOX 12 11 22 5 "ВИСОЧНАЯ" single yellow
BOX 36 11 14 5 "ЗАТЫЛОЧНАЯ" single magenta
BOX 52 9 12 6 "МОЗЖЕЧОК" single green
BOX 30 17 16 4 "СТВОЛ МОЗГА" single red
TEXT 2 2 "КОРА БОЛЬШИХ ПОЛУШАРИЙ" white
TEXT 2 23 "Движение и речь | осязание | слух и память | зрение | координация" white
""",
    },
    "eye": {
        "entity_ids": [34546],
        "title": "Глаз: оптическая система и сетчатка",
        "type": "Анатомия человека / Сенсорные системы",
        "desc": "Свет проходит через роговицу и хрусталик, фокусируется на сетчатке и превращается в нервные импульсы, идущие в мозг.",
        "dsl": """
BOX 2 5 12 9 "РОГОВИЦА" single cyan
BOX 16 6 14 7 "ХРУСТАЛИК" double yellow
BOX 32 5 18 9 "СТЕКЛОВИДНОЕ" single cyan
BOX 52 4 14 11 "СЕТЧАТКА" heavy green
LINE 66 10 67 10 yellow
BOX 67 8 8 4 "НЕРВ" single magenta
ARROW 2 10 13 10 cyan
TEXT 2 2 "СВЕТ" yellow
TEXT 4 18 "Роговица -> зрачок -> хрусталик -> сетчатка -> нерв -> мозг" white
TEXT 4 20 "Хрусталик фокусирует, сетчатка превращает свет в импульсы" white
""",
    },
    "digestive": {
        "entity_ids": [21727],
        "title": "Пищеварительная система человека: путь пищи",
        "type": "Анатомия человека / Пищеварение",
        "desc": "Пища проходит ротовую полость, пищевод, желудок, тонкую и толстую кишку; печень и поджелудочная железа выделяют ферменты.",
        "dsl": """
BOX 2 3 20 3 "РОТОВАЯ ПОЛОСТЬ" single cyan
ARROW 12 6 12 8 cyan
BOX 2 8 20 3 "ПИЩЕВОД" single cyan
ARROW 12 11 12 13 cyan
BOX 2 13 20 3 "ЖЕЛУДОК" single yellow
ARROW 22 14 28 14 yellow
BOX 28 12 20 4 "ТОНКАЯ КИШКА" single green
BOX 50 4 22 3 "ПЕЧЕНЬ / ЖЕЛЧЬ" single magenta
BOX 50 8 22 3 "ПОДЖЕЛУДОЧНАЯ" single magenta
ARROW 44 15 48 19 green
BOX 36 19 30 3 "ТОЛСТАЯ КИШКА" single yellow
TEXT 2 23 "Пища -> измельчение -> всасывание -> выделение" white
""",
    },
    "respiratory": {
        "entity_ids": [27466],
        "title": "Дыхательная система: от носа до альвеол",
        "type": "Анатомия человека / Дыхание",
        "desc": "Воздух проходит верхние дыхательные пути, трахею и бронхи; в альвеолах происходит газообмен между воздухом и кровью.",
        "dsl": """
BOX 2 3 18 6 "ВЕРХНИЕ ПУТИ" single cyan
ARROW 20 6 24 6 cyan
BOX 24 3 20 6 "ТРАХЕЯ / БРОНХИ" single yellow
ARROW 44 6 46 6 yellow
BOX 46 3 14 9 "ЛЁГКИЕ" double green
BOX 60 5 14 6 "АЛЬВЕОЛЫ" double magenta
TEXT 2 15 "Нос -> глотка -> гортань -> трахея -> бронхи -> альвеолы" white
TEXT 2 19 "В альвеолах O2 переходит в кровь, а CO2 выводится из крови" white
TEXT 2 21 "Дыхание поддерживает газовый и кислотно-щелочной баланс" white
""",
    },
    "blood": {
        "entity_ids": [26944],
        "title": "Кровь: плазма и форменные элементы",
        "type": "Гематология / Состав крови",
        "desc": "Плазма переносит питательные вещества и белки; эритроциты отвечают за газообмен, лейкоциты — за иммунитет, тромбоциты — за свёртывание.",
        "dsl": """
BOX 2 3 22 4 "ПЛАЗМА (55%)" single cyan
BOX 2 8 22 4 "ЭРИТРОЦИТЫ" single red
BOX 2 13 22 4 "ЛЕЙКОЦИТЫ" single green
BOX 2 18 22 4 "ТРОМБОЦИТЫ" single yellow
TEXT 26 4 "Вода, белки, соли, питательные вещества" white
TEXT 26 9 "Гемоглобин переносит O2 и CO2" white
TEXT 26 14 "Иммунная защита от инфекций" white
TEXT 26 19 "Свёртывание крови и остановка кровотечений" white
TEXT 2 23 "Кровь: транспорт, иммунитет, гомеостаз, терморегуляция" cyan
""",
    },
    "bacteria": {
        "entity_ids": [8061],
        "title": "Бактериальная клетка: прокариотическое строение",
        "type": "Микробиология / Клетка",
        "desc": "У бактерий нет оформленного ядра: нуклеоид, рибосомы и плазмиды находятся в цитоплазме, а жгутик обеспечивает движение.",
        "dsl": """
TEXT 2 2 "КЛЕТОЧНАЯ СТЕНКА / КАПСУЛА" white
BOX 6 5 30 14 "БАКТЕРИЯ" double cyan
BOX 10 8 20 4 "НУКЛЕОИД" single yellow
TEXT 12 14 "РИБОСОМЫ" yellow
TEXT 10 17 "ПЛАЗМИДЫ" green
LINE 36 16 52 20 green
NODE 58 20 "ЖГУТИК" ● green
TEXT 4 21 "Прокариот без оформленного ядра; делится надвое" white
TEXT 4 23 "Жгутик — движение, пили — обмен генами" white
""",
    },
    "mitosis": {
        "entity_ids": [49689],
        "title": "Митоз: четыре фазы деления клетки",
        "type": "Цитология / Клеточный цикл",
        "desc": "При митозе хромосомы конденсируются, выстраиваются по экватору, расходятся к полюсам и образуют два идентичных ядра.",
        "dsl": """
BOX 2 4 16 8 "ПРОФАЗА" single cyan
BOX 22 4 16 8 "МЕТАФАЗА" single green
BOX 42 4 16 8 "АНАФАЗА" single yellow
BOX 62 4 12 8 "ТЕЛОФАЗА" single magenta
ARROW 18 8 22 8 gray
ARROW 38 8 42 8 gray
ARROW 58 8 62 8 gray
TEXT 4 16 "Профаза -> метафаза -> анафаза -> телофаза" white
TEXT 4 19 "Хромосомы конденсируются и выстраиваются по экватору," white
TEXT 4 21 "затем расходятся к полюсам и формируют два ядра" white
TEXT 4 23 "Итог: две генетически идентичные клетки" cyan
""",
    },
    "photosynthesis": {
        "entity_ids": [430796, 220179, 233364],
        "title": "Фотосинтез: световая фаза и цикл Кальвина",
        "type": "Биохимия / Метаболизм растений",
        "desc": "В световой фазе фотолиз воды даёт O2, ATP и NADPH; в цикле Кальвина фиксируется CO2 и синтезируется глюкоза.",
        "dsl": """
BOX 2 3 22 8 "СВЕТОВАЯ ФАЗА" double cyan
BOX 30 3 24 8 "ЦИКЛ КАЛЬВИНА" double green
ARROW 24 7 30 7 yellow
TEXT 2 14 "Вход: свет, H2O, CO2" cyan
TEXT 2 16 "Световая фаза: фотолиз воды, ATP и NADPH" white
TEXT 2 18 "Цикл Кальвина: фиксация CO2 -> глюкоза" white
TEXT 2 21 "Выход: O2 и C6H12O6" green
""",
    },
    "volcano": {
        "entity_ids": [7581],
        "title": "Вулкан: очаг, жерло, кратер и конус",
        "type": "Геология / Вулканизм",
        "desc": "Магма поднимается из очага по жерлу, изливается лавой и выбрасывает пепел и газы через кратер; вокруг нарастает конус.",
        "dsl": """
TEXT 2 2 "КРАТЕР / ЖЕРЛО" yellow
POLY 18,21 34,4 50,21 yellow
LINE 34 6 34 20 red
POLY 28,17 40,17 44,22 24,22 red
TEXT 54 6 "ПЕПЕЛ И ГАЗЫ" white
TEXT 54 9 "ЛАВА" red
TEXT 54 12 "КОНУС" yellow
TEXT 54 15 "МАГМАТИЧЕСКИЙ ОЧАГ" magenta
TEXT 2 23 "Извержение: газы, пепел, лава; магма поднимается по жерлу" white
""",
    },
    "earthquake": {
        "entity_ids": [5712],
        "title": "Землетрясение: очаг, эпицентр и сейсмические волны",
        "type": "Геофизика / Сейсмология",
        "desc": "Разрыв в очаге излучает P- и S-волны; эпицентр — проекция очага на поверхность, а волны распространяются во все стороны.",
        "dsl": """
LINE 2 12 72 12 gray
BOX 6 4 14 3 "ЭПИЦЕНТР" single cyan
LINE 14 7 14 11 gray
NODE 14 12 "ОЧАГ" ● red
CURVE 20,12 28,8 36,12 44,8 52,12 red
CURVE 20,12 28,16 36,12 44,16 52,12 yellow
TEXT 2 2 "ПОВЕРХНОСТЬ" white
TEXT 2 18 "P-волны (продольные) и S-волны (поперечные)" white
TEXT 2 20 "Эпицентр — проекция очага на поверхность" white
""",
    },
    "water_cycle": {
        "entity_ids": [47052],
        "title": "Круговорот воды в природе",
        "type": "География / Гидрология",
        "desc": "Солнце испаряет воду, пар конденсируется в облака, осадки возвращают воду на землю, а сток замыкает цикл.",
        "dsl": """
BOX 2 3 18 4 "ИСПАРЕНИЕ" single cyan
BOX 26 3 20 4 "КОНДЕНСАЦИЯ" single green
BOX 52 3 20 4 "ОСАДКИ" single yellow
BOX 26 12 20 4 "СТОК / ВОДЫ" single magenta
ARROW 20 5 26 5 yellow
ARROW 46 5 52 5 yellow
ARROW 62 7 62 14 cyan
ARROW 52 14 46 14 cyan
TEXT 2 20 "Солнце испаряет воду, пар конденсируется, осадки возвращают её" white
TEXT 2 22 "Круговорот перераспределяет тепло и пресную воду" white
""",
    },
    "plate_tectonics": {
        "entity_ids": [8883],
        "title": "Тектоника плит: три типа границ",
        "type": "Геология / Тектоника",
        "desc": "На дивергентных границах кора рождается, на конвергентных — погружается в мантию, на трансформных плиты скользят друг относительно друга.",
        "dsl": """
TEXT 2 2 "ТРИ ТИПА ГРАНИЦ ПЛИТ" white
BOX 2 5 22 4 "ДИВЕРГЕНТНАЯ" single cyan
BOX 27 5 22 4 "КОНВЕРГЕНТНАЯ" single green
BOX 52 5 22 4 "ТРАНСФОРМНАЯ" single yellow
ARROW 8 13 2 9 cyan
ARROW 14 13 20 9 cyan
ARROW 32 13 38 9 green
ARROW 44 13 38 9 green
ARROW 55 13 70 13 yellow
TEXT 2 17 "Дивергентная: плиты расходятся, образуется новая кора" white
TEXT 2 19 "Конвергентная: сходятся, субдукция и горы" white
TEXT 2 21 "Трансформная: скользят вдоль друг друга" white
TEXT 2 23 "Движение плит вызвано конвекцией в мантии" cyan
""",
    },
    "solar_eclipse": {
        "entity_ids": [3200],
        "title": "Солнечное затмение: Солнце, Луна и Земля",
        "type": "Астрономия / Небесная механика",
        "desc": "Когда Луна проходит между Солнцем и Землёй, её тень падает на поверхность; полная фаза видна в узкой полосе.",
        "dsl": """
NODE 8 12 "СОЛНЦЕ" ● yellow
NODE 34 12 "ЛУНА" ○ gray
NODE 60 12 "ЗЕМЛЯ" ◉ cyan
LINE 18 12 30 12 yellow
LINE 40 12 54 12 gray
TEXT 2 4 "ТЕНЬ ЛУНЫ (УМБРА)" white
TEXT 2 18 "Солнце -> Луна -> Земля: полное затмение в узкой полосе" white
TEXT 2 20 "Луна закрывает диск Солнца; тень движется по поверхности" white
""",
    },
    "galaxy": {
        "entity_ids": [8367],
        "title": "Спиральная галактика: ядро, рукава и гало",
        "type": "Астрономия / Галактики",
        "desc": "В центре галактики находится ядро, от которого расходятся спиральные рукава из звёзд, газа и пыли; гало содержит тёмную материю.",
        "dsl": """
NODE 36 12 "ЯДРО" ◉ yellow
CURVE 36,12 28,7 18,6 6,12 cyan
CURVE 36,12 44,7 54,6 68,12 cyan
CURVE 36,12 28,17 18,18 6,12 magenta
CURVE 36,12 44,17 54,18 68,12 magenta
TEXT 2 2 "СПИРАЛЬНЫЕ РУКАВА" cyan
TEXT 54 2 "ГАЛО / ТЁМНАЯ МАТЕРИЯ" gray
TEXT 2 21 "Миллиарды звёзд, газ и пыль; диаметр — десятки тысяч световых лет" white
""",
    },
    "comet": {
        "entity_ids": [27808],
        "title": "Комета: ядро, кома и два хвоста",
        "type": "Астрономия / Малые тела",
        "desc": "При приближении к Солнцу лёд ядра сублимирует, образуя кому; солнечный ветер вытягивает ионный и пылевой хвосты.",
        "dsl": """
NODE 10 12 "" ● white
TEXT 2 12 "ЯДРО" white
POLY 18,12 66,4 66,6 18,12 cyan
POLY 18,12 66,20 66,18 18,12 yellow
TEXT 2 2 "СОЛНЕЧНЫЙ ВЕТЕР ->" yellow
TEXT 20 14 "КОМА" cyan
TEXT 2 21 "Ядро — лёд и пыль; кома и хвосты возникают при нагреве" white
""",
    },
    "circuit": {
        "entity_ids": [106808],
        "title": "Электрическая цепь: источник, нагрузка и ток",
        "type": "Физика / Электротехника",
        "desc": "Замкнутая цепь соединяет источник ЭДС с нагрузкой; сила тока определяется законом Ома I = U / R.",
        "dsl": """
BOX 2 4 16 6 "ИСТОЧНИК" single cyan
LINE 18 7 40 7 yellow
BOX 40 4 14 6 "РЕЗИСТОР" single green
LINE 54 7 70 7 yellow
LINE 70 7 70 18 yellow
LINE 70 18 10 18 yellow
LINE 10 18 10 10 yellow
TEXT 24 2 "КЛЮЧ (замкнут)" yellow
TEXT 2 21 "Закон Ома: I = U / R; ток течёт от + к -" white
""",
    },
    "solar_cell": {
        "entity_ids": [82370],
        "title": "Солнечная батарея: p-n переход и фототок",
        "type": "Физика / Фотовольтаика",
        "desc": "Фотоны создают электрон-дырочные пары; поле p-n перехода разделяет заряды, и во внешней цепи возникает ток.",
        "dsl": """
BOX 2 4 26 10 "КРЕМНИЙ p-ТИП" single red
BOX 32 4 26 10 "КРЕМНИЙ n-ТИП" single blue
LINE 28 9 32 9 gray
TEXT 4 2 "ФОТОН ->" yellow
ARROW 14 2 14 4 yellow
TEXT 4 16 "Свет создаёт электрон-дырочные пары" white
TEXT 4 18 "Поле p-n перехода разделяет заряды" white
TEXT 4 20 "Электроны идут во внешнюю цепь — ток" white
TEXT 4 22 "КПД кремниевых панелей: 18-22%" cyan
""",
    },
    "laser": {
        "entity_ids": [28012],
        "title": "Лазер: активная среда, резонатор и пучок",
        "type": "Физика / Квантовая электроника",
        "desc": "Накачка переводит атомы в возбуждённое состояние; фотоны усиливаются между зеркалами и выходят когерентным пучком.",
        "dsl": """
BOX 2 8 20 6 "АКТИВНАЯ СРЕДА" double cyan
BOX 22 8 8 6 "100%" single yellow
BOX 54 8 8 6 "95%" single yellow
LINE 30 11 54 11 red
ARROW 62 11 72 11 red
TEXT 2 2 "НАКАЧКА" yellow
ARROW 10 4 10 8 yellow
TEXT 2 16 "Фотоны, испущенные возбуждёнными атомами," white
TEXT 2 18 "усиливаются в резонаторе и выходят когерентным пучком" white
TEXT 2 21 "Лазер: монохромный, когерентный, узконаправленный свет" cyan
""",
    },
    "em_spectrum": {
        "entity_ids": [25541],
        "title": "Электромагнитный спектр: от радио до гамма",
        "type": "Физика / Электромагнитные волны",
        "desc": "Радиоволны, СВЧ, инфракрасное, видимое, ультрафиолетовое, рентгеновское и гамма-излучение различаются длиной волны и энергией фотонов.",
        "dsl": """
BOX 1 5 9 4 "РАДИО" single cyan
BOX 11 5 9 4 "СВЧ" single green
BOX 21 5 10 4 "ИК" single yellow
BOX 32 5 11 4 "ВИДИМЫЙ" single white
BOX 44 5 10 4 "УФ" single magenta
BOX 55 5 11 4 "РЕНТГЕН" single red
BOX 67 5 9 4 "ГАММА" single cyan
TEXT 2 2 "ЭЛЕКТРОМАГНИТНЫЙ СПЕКТР" white
TEXT 2 12 "Длина волны убывает, частота и энергия растут ->" white
TEXT 2 16 "Радио: км-м | СВЧ: см | ИК: мкм | видимый: 380-750 нм" white
TEXT 2 18 "УФ: 10-380 нм | рентген: 0.01-10 нм | гамма: менее 0.01 нм" white
TEXT 2 21 "Все диапазоны — электромагнитные волны, различаются частотой" cyan
""",
    },
    "airplane": {
        "entity_ids": [20945],
        "title": "Самолёт: подъёмная сила, тяга, вес и сопротивление",
        "type": "Аэродинамика / Авиация",
        "desc": "Крыло создаёт подъёмную силу, двигатель — тягу; в установившемся полёте подъёмная сила уравновешивает вес, а тяга — сопротивление.",
        "dsl": """
POLY 18,12 46,5 54,12 46,16 18,16 cyan
TEXT 2 2 "ПОДЪЁМНАЯ СИЛА" green
ARROW 36 9 36 2 green
TEXT 2 18 "Тяга ->" yellow
ARROW 8 12 17 12 yellow
TEXT 60 5 "СОПРОТИВЛЕНИЕ" red
ARROW 60 12 55 12 red
TEXT 28 21 "ВЕС" gray
ARROW 36 16 36 21 gray
TEXT 2 23 "Полёт: подъёмная сила = вес, тяга = сопротивление" white
""",
    },
    "compiler": {
        "entity_ids": [73407],
        "title": "Компилятор: от исходного кода до машинного",
        "type": "Информатика / Компиляторы",
        "desc": "Компилятор разбирает исходный код, строит дерево разбора и промежуточное представление, оптимизирует его и генерирует машинный код.",
        "dsl": """
BOX 1 4 13 5 "ИСХОДНИК" single cyan
ARROW 14 6 16 6 gray
BOX 16 4 12 5 "ЛЕКСЕР" single green
ARROW 28 6 30 6 gray
BOX 30 4 12 5 "ПАРСЕР" single yellow
ARROW 42 6 44 6 gray
BOX 44 4 16 5 "ОПТИМИЗАТОР" single magenta
ARROW 60 6 62 6 gray
BOX 62 4 12 5 "CODEGEN" single cyan
TEXT 2 13 "Исходный код -> токены -> дерево разбора (AST) -> IR" white
TEXT 2 15 "Оптимизация -> генерация машинного кода -> бинарник" white
TEXT 2 18 "Ошибки лексики и синтаксиса ловятся на ранних этапах" cyan
""",
    },
    "dns": {
        "entity_ids": [26378],
        "title": "DNS: иерархическое разрешение имён",
        "type": "Компьютерные сети / Интернет",
        "desc": "Resolver последовательно спрашивает корневой сервер, сервер зоны TLD и авторитативный сервер домена, кэшируя ответ.",
        "dsl": """
BOX 2 4 15 5 "RESOLVER" single cyan
ARROW 17 6 21 6 yellow
BOX 21 4 14 5 "ROOT" single yellow
ARROW 35 6 39 6 yellow
BOX 39 4 15 5 "TLD .com" single green
ARROW 54 6 58 6 yellow
BOX 58 4 16 5 "AUTH DNS" single magenta
TEXT 2 12 "1. Клиент спрашивает resolver: IP для example.com" white
TEXT 2 14 "2. Root -> TLD -> авторитативный сервер зоны" white
TEXT 2 16 "3. Ответ A-записи + TTL, кэширование на всех уровнях" white
TEXT 2 19 "DNS — распределённая иерархическая база имён" cyan
""",
    },
    "tls": {
        "entity_ids": [23610],
        "title": "TLS: рукопожатие и защищённый канал",
        "type": "Криптография / Сетевые протоколы",
        "desc": "Клиент и сервер согласуют версии и шифры, проверяют сертификат и выводят общий ключ; дальнейший обмен шифруется симметрично.",
        "dsl": """
BOX 2 3 22 8 "КЛИЕНТ" single cyan
BOX 30 3 22 8 "СЕРВЕР" single green
DARR 24 7 30 7 yellow
TEXT 2 14 "1. ClientHello: версии, шифры, случайное число" white
TEXT 2 16 "2. ServerHello + сертификат + ключ" white
TEXT 2 18 "3. Проверка сертификата и обмен ключами" white
TEXT 2 20 "4. Симметричный шифр AES/ChaCha20 защищает данные" white
TEXT 2 23 "TLS: конфиденциальность, целостность и аутентификация" cyan
""",
    },
}


def main():
    parser = argparse.ArgumentParser(description="Добавить пакет векторных схем")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--overwrite", action="store_true", help="обновлять схемы у сущностей, у которых она уже есть")
    args = parser.parse_args()

    if not SCHEMATICS_PATH.exists():
        raise SystemExit(f"Не найден {SCHEMATICS_PATH}")

    con = duckdb.connect()
    existing_ids = {
        int(row[1]): int(row[0])
        for row in con.sql(f"SELECT id, entity_id FROM '{SCHEMATICS_PATH}'").fetchall()
    }
    entity_ids = {
        int(row[0])
        for row in con.sql(f"SELECT id FROM '{ENTITIES_PATH}'").fetchall()
    }
    max_id = max(existing_ids.values()) if existing_ids else 0

    prepared = []
    missing = []
    skipped = []
    for key, item in DIAGRAMS.items():
        for entity_id in item["entity_ids"]:
            if entity_id not in entity_ids:
                missing.append((key, entity_id))
                continue
            if entity_id in existing_ids and not args.overwrite:
                skipped.append((key, entity_id, existing_ids[entity_id]))
                continue
            prepared.append((key, item, entity_id))

    print(f"Схем в базе: {len(existing_ids)}; сущностей: {len(entity_ids):,}")
    print(f"Новых записей: {len(prepared)}; пропущено (уже есть схема): {len(skipped)}")
    if missing:
        print(f"Нет сущностей: {missing}")
    if args.dry_run:
        for key, item, entity_id in prepared:
            art = compile_vector_to_ascii(item["dsl"])
            svg = compile_vector_to_svg(item["dsl"], title=item["title"])
            print(
                f"  {key:18} entity={entity_id:7} "
                f"art={len(art)}b svg={len(svg)}b dsl={len(item['dsl'].strip())}b"
            )
        return

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = BACKUP_DIR / f"schematics-{stamp}.parquet"
    shutil.copy2(SCHEMATICS_PATH, backup)

    con.execute(
        """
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
        """
    )
    con.execute(f"INSERT INTO schematics_new SELECT * FROM '{SCHEMATICS_PATH}';")

    inserted = 0
    updated = 0
    for key, item, entity_id in prepared:
        art = compile_vector_to_ascii(item["dsl"])
        svg = compile_vector_to_svg(item["dsl"], title=item["title"])
        dsl = item["dsl"].strip() + "\n"
        if entity_id in existing_ids and args.overwrite:
            con.execute(
                """
                UPDATE schematics_new
                SET title=?, mechanism_type=?, ascii_art=?, description=?,
                    svg_vector=?, vector_dsl=?
                WHERE entity_id=?;
                """,
                (
                    item["title"],
                    item["type"],
                    art,
                    item["desc"],
                    svg,
                    dsl,
                    entity_id,
                ),
            )
            updated += 1
        else:
            max_id += 1
            con.execute(
                "INSERT INTO schematics_new VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
                (
                    max_id,
                    entity_id,
                    item["title"],
                    item["type"],
                    art,
                    item["desc"],
                    svg,
                    dsl,
                ),
            )
            inserted += 1

    temp = SCHEMATICS_PATH.with_suffix(".parquet.tmp")
    con.execute(
        f"COPY schematics_new TO '{temp.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD);"
    )
    con.close()
    os.replace(temp, SCHEMATICS_PATH)

    total = duckdb.connect().sql(f"SELECT count(*) FROM '{SCHEMATICS_PATH}'").fetchall()[0][0]
    print(f"Добавлено: {inserted}; обновлено: {updated}; всего схем: {total}")
    print(f"Бэкап: {backup}")


if __name__ == "__main__":
    main()
