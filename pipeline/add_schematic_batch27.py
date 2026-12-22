# -*- coding: utf-8 -*-
"""Twenty-seventh vector-DSL batch: computer network, API, LLM and tree data structure."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import add_schematic_batch as base  # noqa: E402

DIAGRAMS = {
    "computer_network": {
        "entity_ids": [12137],
        "title": "Компьютерная сеть: узлы, коммутатор и маршрутизатор",
        "type": "Информатика / Компьютерные сети",
        "desc": "Компьютерная сеть объединяет устройства для обмена данными: коммутатор соединяет узлы локально, а маршрутизатор передаёт пакеты между сетями.",
        "dsl": """
TEXT 2 2 "КОМПЬЮТЕРНАЯ СЕТЬ: УЗЛЫ И УСТРОЙСТВА" cyan
BOX 2 5 16 5 "КЛИЕНТ" single cyan
BOX 2 13 16 5 "СЕРВЕР" single cyan
BOX 26 8 16 5 "КОММУТАТОР" single green
BOX 48 8 18 5 "МАРШРУТИЗАТОР" single yellow
TEXT 66 6 "ИНТЕРНЕТ" cyan
ARROW 18 7 26 10 gray
ARROW 18 15 26 11 gray
ARROW 42 10 48 10 gray
ARROW 66 10 70 10 gray
TEXT 2 20 "Данные делятся на пакеты и идут по протоколам TCP/IP" white
TEXT 2 22 "Коммутатор работает внутри сети, маршрутизатор — между сетями" green
""",
    },
    "api": {
        "entity_ids": [23640],
        "title": "API: программный интерфейс взаимодействия",
        "type": "Информатика / Программные интерфейсы",
        "desc": "API задаёт способы обращения одной программы к другой: приложение отправляет запрос, сервис обрабатывает его и возвращает ответ.",
        "dsl": """
TEXT 2 2 "API: ПРОГРАММНЫЙ ИНТЕРФЕЙС" cyan
BOX 2 5 16 6 "ПРИЛОЖЕНИЕ" single cyan
BOX 30 5 16 6 "API" double yellow
BOX 58 5 16 6 "СЕРВИС" single green
ARROW 18 7 30 7 green
TEXT 20 5 "запрос" white
ARROW 18 9 46 9 cyan
TEXT 20 8 "ответ" white
BOX 30 15 16 4 "БАЗА ДАННЫХ" single magenta
ARROW 38 11 38 15 gray
TEXT 2 15 "API скрывает сложность" white
TEXT 2 17 "и задаёт правила вызовов" white
TEXT 2 19 "Формат: функции, методы," white
TEXT 2 21 "HTTP-запросы, события" white
""",
    },
    "llm": {
        "entity_ids": [4667],
        "title": "Большая языковая модель: обучение и генерация токенов",
        "type": "Информатика / Искусственный интеллект",
        "desc": "Большая языковая модель обучается предсказывать следующий токен на огромных текстовых корпусах, а затем настраивается на инструкции и предпочтения людей.",
        "dsl": """
TEXT 2 2 "БОЛЬШАЯ ЯЗЫКОВАЯ МОДЕЛЬ (LLM)" cyan
BOX 2 5 16 5 "ТЕКСТЫ" single cyan
ARROW 18 7 24 7 gray
BOX 24 5 18 5 "ТОКЕНИЗАЦИЯ" single green
ARROW 42 7 48 7 gray
BOX 48 5 22 5 "ТРАНСФОРМЕР" double yellow
TEXT 2 13 "Обучение: предсказание следующего токена на корпусе текстов" white
TEXT 2 16 "Затем тонкая настройка и RLHF по предпочтениям людей" white
TEXT 2 19 "Генерация: модель выбирает следующий токен по вероятностям" green
TEXT 2 22 "Параметры — миллиарды весов; знания не хранятся как база данных" yellow
""",
    },
    "tree": {
        "entity_ids": [176985],
        "title": "Дерево (структура данных): корень, узлы и листья",
        "type": "Информатика / Структуры данных",
        "desc": "Дерево — связная иерархическая структура данных без циклов: от корня идут ветви к внутренним узлам и листьям.",
        "dsl": """
TEXT 2 2 "ДЕРЕВО: ИЕРАРХИЧЕСКАЯ СТРУКТУРА ДАННЫХ" cyan
NODE 37 5 "КОРЕНЬ" ● yellow
LINE 37 6 37 8 gray
LINE 21 8 53 8 gray
LINE 21 8 21 11 gray
LINE 37 8 37 11 gray
LINE 53 8 53 11 gray
NODE 21 12 "УЗЕЛ" ● cyan
NODE 37 12 "УЗЕЛ" ● cyan
NODE 53 12 "УЗЕЛ" ● cyan
LINE 21 13 21 16 gray
LINE 14 16 28 16 gray
LINE 14 16 14 18 gray
LINE 28 16 28 18 gray
LINE 53 13 53 18 gray
NODE 14 19 "ЛИСТ" ● green
NODE 28 19 "ЛИСТ" ● green
NODE 53 19 "ЛИСТ" ● green
TEXT 2 21 "Корень — начало, листья — узлы без потомков" white
TEXT 2 23 "Применяется в файловых системах, DOM и индексах БД" green
""",
    },
}

if __name__ == "__main__":
    base.DIAGRAMS = DIAGRAMS
    base.main()
