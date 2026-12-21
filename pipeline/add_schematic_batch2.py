# -*- coding: utf-8 -*-
"""
Second vector-DSL batch: CS, networks, ML, cloud and energy.

Reuses the compiler/writer from add_schematic_batch.py.

Usage:
  python pipeline/add_schematic_batch2.py --dry-run
  python pipeline/add_schematic_batch2.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import add_schematic_batch as base  # noqa: E402

base.DIAGRAMS = {
    "cpu": {
        "entity_ids": [101662],
        "title": "Процессор: конвейер fetch-decode-execute",
        "type": "Архитектура компьютера / Микропроцессоры",
        "desc": "Процессор выбирает инструкции из памяти, декодирует их, исполняет и записывает результат; кэш скрывает задержки памяти.",
        "dsl": """
BOX 1 4 13 4 "FETCH" single cyan
BOX 15 4 13 4 "DECODE" single green
BOX 29 4 13 4 "EXECUTE" single yellow
BOX 43 4 13 4 "MEMORY" single magenta
BOX 57 4 15 4 "WRITEBACK" single cyan
ARROW 14 6 15 6 gray
ARROW 28 6 29 6 gray
ARROW 42 6 43 6 gray
ARROW 56 6 57 6 gray
TEXT 2 12 "Конвейер: выборка -> декодирование -> исполнение -> память -> запись" white
TEXT 2 14 "Тактовая частота и IPC определяют производительность" white
TEXT 2 17 "Кэш L1/L2/L3 скрывает задержку памяти" cyan
""",
    },
    "gpu": {
        "entity_ids": [40644],
        "title": "Графический процессор: тысячи ядер и растеризация",
        "type": "Архитектура компьютера / GPU",
        "desc": "GPU выполняет одну инструкцию над множеством потоков (SIMT), растеризует примитивы и заполняет фреймбуфер.",
        "dsl": """
TEXT 2 2 "ТЫСЯЧИ ПРОСТЫХ ЯДЕР" cyan
TEXT 2 4 "▣▣▣▣  ▣▣▣▣" gray
TEXT 2 5 "▣▣▣▣  ▣▣▣▣" gray
TEXT 24 5 "SIMT: одна инструкция — много потоков" white
TEXT 24 7 "Пиксели и вершины обрабатываются параллельно" white
BOX 2 10 34 5 "РАСТЕРИЗАЦИЯ" single yellow
BOX 40 10 30 5 "ФРЕЙМБУФЕР" single green
ARROW 36 12 40 12 green
TEXT 2 18 "GPU: масса ядер, высокая пропускная способность, графика и ИИ" white
""",
    },
    "cache": {
        "entity_ids": [95723],
        "title": "Кэш: иерархия памяти от регистров до SSD",
        "type": "Архитектура компьютера / Память",
        "desc": "Чем ближе память к процессору, тем она быстрее и меньше: регистры, L1, L2, L3, RAM и SSD образуют иерархию.",
        "dsl": """
BOX 2 3 20 4 "L1 (32-64 КБ)" single cyan
BOX 2 8 20 4 "L2 (256-512 КБ)" single green
BOX 2 13 20 4 "L3 (8-32 МБ)" single yellow
BOX 2 18 20 4 "RAM (ГБ)" single magenta
ARROW 11 7 11 8 gray
ARROW 11 12 11 13 gray
ARROW 11 17 11 18 gray
TEXT 28 4 "Самый быстрый, но маленький" white
TEXT 28 9 "Больше и медленнее" white
TEXT 28 14 "Общий для ядер" white
TEXT 28 19 "Основная память" white
TEXT 2 23 "Иерархия: регистры -> L1 -> L2 -> L3 -> RAM -> SSD" cyan
""",
    },
    "cloud": {
        "entity_ids": [26142],
        "title": "Облачные вычисления: IaaS, PaaS и SaaS",
        "type": "Информатика / Облачные технологии",
        "desc": "Облако предоставляет инфраструктуру, платформу или готовое приложение по модели аренды; потребитель платит за использование.",
        "dsl": """
BOX 2 3 22 4 "IaaS" single cyan
BOX 2 8 22 4 "PaaS" single green
BOX 2 13 22 4 "SaaS" single yellow
TEXT 28 4 "Виртуальные машины, сети, диски" white
TEXT 28 9 "Платформа, runtime, базы данных" white
TEXT 28 14 "Готовые приложения для пользователя" white
TEXT 2 20 "Модель облака: инфраструктура -> платформа -> приложение" cyan
""",
    },
    "crypto": {
        "entity_ids": [8773],
        "title": "Криптовалюта: транзакция, мемпул и цепь блоков",
        "type": "Криптография / Распределённые реестры",
        "desc": "Транзакция подписывается ключом, попадает в мемпул, включается в блок и навсегда связывается с предыдущими блоками.",
        "dsl": """
BOX 2 3 16 5 "КОШЕЛЁК" single cyan
ARROW 18 5 24 5 yellow
BOX 24 3 18 5 "ТРАНЗАКЦИЯ" single green
ARROW 42 5 48 5 yellow
BOX 48 3 14 5 "MEMPOOL" single yellow
ARROW 62 5 66 5 yellow
BOX 66 3 8 5 "БЛОК" single magenta
BOX 50 11 24 5 "ЦЕПЬ БЛОКОВ" single cyan
ARROW 66 8 66 11 green
TEXT 2 18 "Подпись приватным ключом, проверка сети, включение в блок" white
TEXT 2 20 "Консенсус PoW/PoS защищает от двойной траты" cyan
""",
    },
    "ml": {
        "entity_ids": [9895],
        "title": "Машинное обучение: данные, модель и внедрение",
        "type": "Искусственный интеллект / ML",
        "desc": "Данные превращаются в признаки, модель обучается и оценивается на валидации, после чего внедряется и мониторится.",
        "dsl": """
BOX 2 3 16 4 "ДАННЫЕ" single cyan
ARROW 18 5 22 5 gray
BOX 22 3 14 4 "ПРИЗНАКИ" single green
ARROW 36 5 40 5 gray
BOX 40 3 14 4 "МОДЕЛЬ" single yellow
ARROW 54 5 58 5 gray
BOX 58 3 16 4 "ОБУЧЕНИЕ" single magenta
ARROW 36 7 36 10 gray
BOX 28 10 16 4 "ОЦЕНКА" single yellow
ARROW 44 12 48 12 gray
BOX 48 10 18 4 "ВНЕДРЕНИЕ" single cyan
TEXT 2 17 "Данные -> признаки -> модель -> обучение -> оценка -> деплой" white
TEXT 2 19 "Качество зависит от данных, валидации и мониторинга" white
""",
    },
    "transformer": {
        "entity_ids": [107069],
        "title": "Трансформер: токены, self-attention и FFN",
        "type": "Искусственный интеллект / Нейросети",
        "desc": "Токены превращаются в эмбеддинги, механизм внимания взвешивает весь контекст, а FFN формирует следующее представление.",
        "dsl": """
BOX 2 4 14 5 "ТОКЕНЫ" single cyan
ARROW 16 6 20 6 gray
BOX 20 4 16 5 "EMBEDDING" single green
ARROW 36 6 40 6 gray
BOX 40 4 18 5 "SELF-ATTENTION" single yellow
ARROW 58 6 62 6 gray
BOX 62 4 12 5 "FFN" single magenta
BOX 40 12 18 5 "КОНТЕКСТ" single cyan
ARROW 49 9 49 12 gray
TEXT 4 19 "Токены -> эмбеддинги -> внимание -> FFN -> следующее слово" white
TEXT 4 21 "Attention взвешивает все токены контекста" cyan
""",
    },
    "git": {
        "entity_ids": [26647],
        "title": "Git: рабочая копия, индекс и коммиты",
        "type": "Информатика / Системы контроля версий",
        "desc": "Изменения попадают в индекс, фиксируются коммитом и отправляются в удалённый репозиторий; каждый коммит ссылается на родителя.",
        "dsl": """
BOX 1 4 14 5 "ФАЙЛЫ" single cyan
ARROW 15 6 17 6 gray
BOX 17 4 14 5 "ИНДЕКС" single green
ARROW 31 6 33 6 gray
BOX 33 4 18 5 "ЛОКАЛЬНЫЙ РЕПО" single yellow
ARROW 51 6 53 6 gray
BOX 53 4 19 5 "УДАЛЁННЫЙ РЕПО" single cyan
TEXT 2 12 "add -> commit -> push; ветки и merge объединяют историю" white
TEXT 2 14 "Рабочая копия -> индекс -> локальные коммиты -> сервер" white
TEXT 2 17 "История неизменяема: каждый коммит ссылается на родителя" cyan
""",
    },
    "docker": {
        "entity_ids": [46229],
        "title": "Docker: образ, реестр и контейнер",
        "type": "Информатика / Контейнеризация",
        "desc": "Dockerfile собирается в образ, образ хранится в реестре и запускается как изолированный контейнер с зависимостями.",
        "dsl": """
BOX 2 3 16 4 "DOCKERFILE" single cyan
ARROW 18 5 22 5 gray
BOX 22 3 14 4 "ОБРАЗ" single green
ARROW 36 5 40 5 gray
BOX 40 3 16 4 "РЕЕСТР" single yellow
ARROW 56 5 60 5 gray
BOX 60 3 14 4 "КОНТЕЙНЕР" single magenta
TEXT 2 12 "Образ: код + зависимости + runtime" white
TEXT 2 14 "Контейнер изолирован namespaces и cgroups" white
TEXT 2 17 "Один образ — одинаковое окружение везде" cyan
""",
    },
    "kubernetes": {
        "entity_ids": [52833],
        "title": "Kubernetes: control plane, узлы и поды",
        "type": "Информатика / Оркестрация",
        "desc": "Control plane хранит желаемое состояние, планировщик размещает поды на узлах, а kubelet запускает контейнеры и поддерживает replicas.",
        "dsl": """
BOX 2 3 22 5 "CONTROL PLANE" single cyan
BOX 30 3 16 5 "API SERVER" single green
BOX 52 3 20 5 "SCHEDULER" single yellow
BOX 2 12 20 5 "NODE 1" single cyan
BOX 26 12 20 5 "NODE 2" single green
BOX 50 12 22 5 "PODS / SERVICES" single magenta
ARROW 12 8 12 12 gray
ARROW 34 8 34 12 gray
ARROW 58 8 58 12 gray
TEXT 2 20 "Control plane управляет подами; kubelet запускает контейнеры" white
TEXT 2 22 "Декларативное состояние: replicas, rollout, self-healing" cyan
""",
    },
    "battery": {
        "entity_ids": [271962],
        "title": "Аккумулятор: анод, катод и электролит",
        "type": "Физика / Электрохимия",
        "desc": "При разряде ионы идут через электролит, а электроны — по внешней цепи; при заряде внешний источник разворачивает реакцию.",
        "dsl": """
BOX 2 4 20 8 "АНОД (-)" single red
BOX 30 4 20 8 "КАТОД (+)" single blue
BOX 54 4 18 8 "ЭЛЕКТРОЛИТ" single yellow
ARROW 22 8 30 8 yellow
ARROW 50 8 54 8 yellow
TEXT 4 14 "Ионы Li+ идут от анода к катоду при разряде" white
TEXT 4 16 "Электроны — по внешней цепи, создавая ток" white
TEXT 4 19 "При заряде внешний источник разворачивает реакцию" cyan
""",
    },
    "ozone": {
        "entity_ids": [65345],
        "title": "Озоновый слой: поглощение ультрафиолета",
        "type": "Экология / Атмосфера",
        "desc": "Озон в стратосфере поглощает жёсткий ультрафиолет; фреоны разрушают O3, а Монреальский протокол ограничил их выбросы.",
        "dsl": """
TEXT 2 2 "СОЛНЕЧНЫЙ УФ" yellow
ARROW 10 3 10 6 yellow
BOX 2 6 70 5 "ОЗОНОВЫЙ СЛОЙ (O3)" double cyan
TEXT 4 14 "O3 поглощает жёсткий УФ (UV-B и UV-C)" white
TEXT 4 16 "Разрушается фреонами; восстанавливается десятилетиями" white
TEXT 4 19 "Монреальский протокол запретил озоноразрушающие вещества" cyan
""",
    },
}

if __name__ == "__main__":
    base.main()
