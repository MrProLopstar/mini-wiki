# -*- coding: utf-8 -*-
"""Twenty-fifth vector-DSL batch: cellular respiration, blood groups, lymphatic system and kidney."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import add_schematic_batch as base  # noqa: E402

DIAGRAMS = {
    "cellular_respiration": {
        "entity_ids": [57911],
        "title": "Клеточное дыхание: глюкоза, кислород и АТФ",
        "type": "Биология / Клеточный метаболизм",
        "desc": "Клеточное дыхание окисляет глюкозу до углекислого газа и воды; энергия запасается в АТФ, а кислород служит конечным акцептором электронов.",
        "dsl": """
TEXT 2 2 "КЛЕТОЧНОЕ ДЫХАНИЕ: ГЛЮКОЗА → АТФ" cyan
BOX 2 5 20 5 "ГЛИКОЛИЗ" single cyan
ARROW 22 7 26 7 gray
BOX 26 5 22 5 "ЦИКЛ КРЕБСА" single green
ARROW 48 7 52 7 gray
BOX 52 5 22 5 "ДЫХАТЕЛЬНАЯ ЦЕПЬ" single yellow
ARROW 63 10 63 14 yellow
BOX 48 15 26 4 "АТФ — ЭНЕРГИЯ" double magenta
TEXT 2 15 "Глюкоза + O₂ → CO₂ + H₂O + 30–32 АТФ" white
TEXT 2 18 "Кислород — конечный акцептор электронов" green
TEXT 2 21 "Реакции идут в цитоплазме и митохондриях" cyan
""",
    },
    "blood_group": {
        "entity_ids": [20570],
        "title": "Группа крови: система ABO и резус-фактор",
        "type": "Медицина / Гематология",
        "desc": "Группа крови определяется антигенами на эритроцитах и антителами плазмы; система ABO и резус-фактор учитываются при переливании и беременности.",
        "dsl": """
TEXT 2 2 "ГРУППЫ КРОВИ СИСТЕМЫ ABO" cyan
BOX 2 5 11 4 "I (0)" single cyan
BOX 15 5 11 4 "II (A)" single cyan
BOX 28 5 11 4 "III (B)" single cyan
BOX 41 5 11 4 "IV (AB)" single cyan
TEXT 2 11 "Группа    Антигены    Антитела" yellow
TEXT 2 13 "I (0)     нет         α и β" white
TEXT 2 15 "II (A)    A           β" white
TEXT 2 17 "III (B)   B           α" white
TEXT 2 19 "IV (AB)   A и B       нет" white
TEXT 56 5 "РЕЗУС-ФАКТОР" cyan
TEXT 56 7 "Rh+ или Rh−" white
TEXT 56 10 "Несовместимость" white
TEXT 56 12 "вызывает склеивание" white
TEXT 56 14 "эритроцитов" white
TEXT 2 22 "Группа крови наследуется и проверяется перед переливанием" green
""",
    },
    "lymphatic_system": {
        "entity_ids": [40456],
        "title": "Лимфатическая система: дренаж тканей и иммунитет",
        "type": "Биология / Анатомия",
        "desc": "Лимфатическая система собирает тканевую жидкость в лимфу, фильтрует её в лимфоузлах и возвращает в кровоток, участвуя в иммунной защите.",
        "dsl": """
TEXT 2 2 "ЛИМФАТИЧЕСКАЯ СИСТЕМА: ДРЕНАЖ И ИММУНИТЕТ" cyan
BOX 2 5 20 5 "ТКАНИ" single cyan
ARROW 22 7 28 7 gray
BOX 28 5 20 5 "ЛИМФОСОСУДЫ" single green
ARROW 48 7 54 7 gray
BOX 54 5 18 5 "ЛИМФОУЗЛЫ" single yellow
ARROW 63 10 63 13 yellow
BOX 44 13 30 4 "ГРУДНОЙ ПРОТОК → КРОВЬ" double magenta
TEXT 2 12 "Лимфа — жидкость с лимфоцитами" white
TEXT 2 15 "Узлы фильтруют лимфу" white
TEXT 2 17 "и запускают иммунный ответ" white
TEXT 2 20 "Лимфу двигают клапаны, мышцы и дыхание" green
TEXT 2 22 "Нарушение оттока лимфы вызывает отёк" yellow
""",
    },
    "kidney": {
        "entity_ids": [44229],
        "title": "Почка: нефрон и образование мочи",
        "type": "Биология / Анатомия",
        "desc": "Почка фильтрует кровь в клубочках, возвращает нужные вещества в канальцах и выводит продукты обмена с мочой, регулируя давление и состав крови.",
        "dsl": """
TEXT 2 2 "ПОЧКА: НЕФРОН И ОБРАЗОВАНИЕ МОЧИ" cyan
BOX 2 5 20 4 "КЛУБОЧЕК" single red
ARROW 22 7 28 7 gray
BOX 28 5 20 4 "КАПСУЛА" single cyan
ARROW 48 7 54 7 gray
BOX 54 5 20 4 "КАНАЛЬЦЫ" single yellow
ARROW 64 9 64 12 yellow
BOX 44 13 30 4 "МОЧА В ЛОХАНКУ" double green
TEXT 2 12 "Фильтрация крови под давлением" white
TEXT 2 15 "Всасывание воды, глюкозы и солей" white
TEXT 2 19 "Почка регулирует давление, объём крови и pH" green
TEXT 2 22 "Через почки проходит около 20% сердечного выброса" yellow
""",
    },
}

if __name__ == "__main__":
    base.DIAGRAMS = DIAGRAMS
    base.main()
