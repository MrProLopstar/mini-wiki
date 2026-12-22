# -*- coding: utf-8 -*-
"""Twenty-third vector-DSL batch: heat, evaporation, crystals and pH."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import add_schematic_batch as base  # noqa: E402

DIAGRAMS = {
    "heat": {
        "entity_ids": [62155],
        "title": "Теплота: перенос энергии и теплообмен",
        "type": "Физика / Термодинамика",
        "desc": "Теплота — энергия, передаваемая от более нагретого тела к менее нагретому; она распространяется теплопроводностью, конвекцией и излучением.",
        "dsl": """
TEXT 2 2 "ТЕПЛОТА И ТЕПЛООБМЕН" cyan
BOX 2 5 20 5 "НАГРЕТОЕ ТЕЛО" single red
ARROW 22 7 29 7 yellow
BOX 29 5 18 5 "ТЕПЛО Q" double yellow
ARROW 47 7 54 7 yellow
BOX 54 5 18 5 "ХОЛОДНОЕ ТЕЛО" single cyan
TEXT 2 13 "Q = c · m · ΔT: нагрев зависит от массы и разности температур" white
BOX 2 15 22 4 "ТЕПЛОПРОВОДНОСТЬ" single cyan
BOX 26 15 22 4 "КОНВЕКЦИЯ" single green
BOX 50 15 22 4 "ИЗЛУЧЕНИЕ" single magenta
TEXT 2 21 "Тепло идёт от горячего к холодному до выравнивания температур" white
""",
    },
    "evaporation": {
        "entity_ids": [108079],
        "title": "Испарение: переход жидкости в пар",
        "type": "Физика / Фазовые переходы",
        "desc": "Испарение — парообразование с поверхности жидкости или твёрдого тела; самые быстрые молекулы покидают вещество и уносят энергию.",
        "dsl": """
TEXT 2 2 "ИСПАРЕНИЕ: ПЕРЕХОД ЖИДКОСТЬ → ПАР" cyan
BOX 2 7 22 9 "" single cyan
TEXT 4 9 "ЖИДКОСТЬ" cyan
TEXT 4 12 "● ● ● ● ●" cyan
TEXT 4 14 "● ● ● ● ●" cyan
ARROW 10 6 10 4 yellow
ARROW 16 6 16 4 yellow
TEXT 26 4 "молекулы у поверхности" white
TEXT 26 6 "покидают жидкость" white
TEXT 26 8 "и уносят энергию" green
BOX 48 7 24 6 "ПАР" double yellow
TEXT 50 10 "газ над жидкостью" white
TEXT 2 18 "Испарение идёт при любой температуре и охлаждает жидкость" white
TEXT 2 20 "При кипении пар образуется по всему объёму жидкости" green
TEXT 2 22 "Скорость растёт с температурой и площадью поверхности" cyan
""",
    },
    "crystals": {
        "entity_ids": [56536],
        "title": "Кристаллы: упорядоченная кристаллическая решётка",
        "type": "Физика / Физика твёрдого тела",
        "desc": "Кристаллы — твёрдые тела, в которых частицы расположены регулярно и образуют трёхмерно-периодическую решётку; симметрия решётки определяет форму кристалла.",
        "dsl": """
TEXT 2 2 "КРИСТАЛЛ: КРИСТАЛЛИЧЕСКАЯ РЕШЁТКА" cyan
LINE 4 6 28 6 gray
LINE 4 9 28 9 gray
LINE 4 12 28 12 gray
LINE 4 6 4 12 gray
LINE 12 6 12 12 gray
LINE 20 6 20 12 gray
LINE 28 6 28 12 gray
NODE 4 6 ● cyan
NODE 12 6 ● cyan
NODE 20 6 ● cyan
NODE 28 6 ● cyan
NODE 4 9 ● cyan
NODE 12 9 ● cyan
NODE 20 9 ● cyan
NODE 28 9 ● cyan
NODE 4 12 ● cyan
NODE 12 12 ● cyan
NODE 20 12 ● cyan
NODE 28 12 ● cyan
TEXT 36 5 "Частицы расположены" white
TEXT 36 7 "регулярно и повторяются" white
TEXT 36 9 "в трёх измерениях" white
TEXT 36 12 "Симметрия решётки задаёт" cyan
TEXT 36 14 "форму кристалла" cyan
TEXT 2 16 "Дальний порядок отличает кристалл от стекла и жидкости" white
TEXT 2 19 "Кристаллизация идёт из раствора, расплава или пара" green
TEXT 2 22 "Примеры: алмаз, кварц, поваренная соль, металлы" yellow
""",
    },
    "ph": {
        "entity_ids": [21102],
        "title": "Водородный показатель pH: кислотность и щёлочность",
        "type": "Химия / Растворы и кислотность",
        "desc": "pH — отрицательный десятичный логарифм концентрации ионов водорода; значения ниже 7 означают кислую среду, выше 7 — щелочную.",
        "dsl": """
TEXT 2 2 "ВОДОРОДНЫЙ ПОКАЗАТЕЛЬ pH" cyan
BOX 2 5 20 4 "pH < 7: КИСЛОТА" single red
BOX 24 5 24 4 "pH = 7: НЕЙТРАЛЬНО" single green
BOX 50 5 22 4 "pH > 7: ЩЁЛОЧЬ" single cyan
TEXT 2 12 "Кислота: избыток ионов H+ (лимон, уксус)" red
TEXT 2 15 "Нейтрально: pH = 7, чистая вода при 25 °C" green
TEXT 2 18 "Щёлочь: мало H+, много OH− (мыло, сода)" cyan
TEXT 2 21 "pH = −lg[H+]; каждая единица меняет концентрацию в 10 раз" yellow
TEXT 2 23 "Шкала pH важна для крови, почв, водоёмов и технологий" white
""",
    },
}

if __name__ == "__main__":
    base.DIAGRAMS = DIAGRAMS
    base.main()
