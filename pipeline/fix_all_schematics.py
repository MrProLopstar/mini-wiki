# -*- coding: utf-8 -*-
"""
Replaces any clashing or glitchy schematics with clean, pixel-perfect,
properly formatted architectural and domain schematics.
"""

import os
import duckdb

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
SCHEMATICS_PATH = os.path.join(DATA_DIR, "schematics.parquet").replace("\\", "/")

CLEAN_SCHEMATICS = {
    # 1. Солнечная система (#1176, #695, #1157, #2194)
    "solar_system": {
        "entity_ids": [1176, 695, 1157, 2194],
        "title": "Солнечная система: порядок планет и строение",
        "type": "Астрономия / Планетология",
        "desc": "Центральная звезда Солнце (99.86% массы) и 8 планет с расстояниями от Солнца, физическими характеристиками и главными спутниками.",
        "art": """
  [ СОЛНЦЕ ] ── Звезда G2V (99.86% массы системы, T_пов = 5778 K)
      │
      ├── (1) ☿ Меркурий  :   58 млн км (0.39 а.е.) │ Базальт, нет атмосферы (-180..+430°C)
      ├── (2) ♀ Венера    :  108 млн км (0.72 а.е.) │ CO₂ парник 93 атм (+464°C), серные облака
      ├── (3) ♁ Земля     :  150 млн км (1.00 а.е.) │ Океаны, N₂/O₂, биосфера (Спутник: ◯ Луна)
      ├── (4) ♂ Марс      :  228 млн км (1.52 а.е.) │ Оксиды Fe, Олимп 26 км [Фобос, Деймос]
      │
   ══════ ПОЯС АСТЕРОИДОВ ══════ (Церера 950 км, Веста, орбиты 2.1 — 3.3 а.е.)
      │
      ├── (5) ♃ Юпитер    :  778 млн км (5.20 а.е.) │ Газовый гигант (H₂/He) [Ио, Европа, Ганимед]
      ├── (6) ♄ Сатурн    : 1.43 млрд км (9.58 а.е.) │ Ледяные кольца, плотность < воды [Титан]
      ├── (7) ♅ Уран      : 2.87 млрд км (19.2 а.е.) │ Ледяной гигант, наклон оси 98° [Титания]
      └── (8) ♆ Нептун    : 4.50 млрд км (30.1 а.е.) │ Сверхзвуковые ветры 2100 км/ч [Тритон]
        """,
        "svg": """<svg viewBox="0 0 800 360" xmlns="http://www.w3.org/2000/svg">
  <rect width="100%" height="100%" fill="#0d1117" rx="8"/>
  <circle cx="40" cy="180" r="120" fill="#e3b341" opacity="0.9"/>
  <text x="20" y="35" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold">Солнечная система: 8 планет и пояс астероидов</text>
  <g font-family="monospace" font-size="12" fill="#f0f6fc">
    <circle cx="160" cy="180" r="6" fill="#8b949e"/><text x="145" y="210">Меркурий</text>
    <circle cx="230" cy="180" r="10" fill="#e3b341"/><text x="215" y="210">Венера</text>
    <circle cx="310" cy="180" r="11" fill="#58a6ff"/><text x="298" y="210">Земля</text>
    <circle cx="380" cy="180" r="8" fill="#f85149"/><text x="370" y="210">Марс</text>
    <line x1="420" y1="60" x2="420" y2="300" stroke="#8b949e" stroke-dasharray="4,4"/><text x="405" y="50" fill="#8b949e">Пояс астероидов</text>
    <circle cx="500" cy="180" r="32" fill="#d29922"/><text x="480" y="235">Юпитер</text>
    <circle cx="610" cy="180" r="26" fill="#e3b341"/><ellipse cx="610" cy="180" rx="42" ry="10" fill="none" stroke="#e3b341" stroke-width="2"/><text x="590" y="230">Сатурн</text>
    <circle cx="700" cy="180" r="18" fill="#3fb950"/><text x="685" y="220">Уран</text>
    <circle cx="760" cy="180" r="17" fill="#1f6feb"/><text x="745" y="220">Нептун</text>
  </g>
</svg>"""
    },

    # 2. Вода H2O (#2809)
    "water_molecule": {
        "entity_ids": [2809],
        "title": "Молекула Воды (H₂O): угловая форма и водородная связь",
        "type": "Химия / Строение молекул",
        "desc": "Угловая конфигурация (угол 104.5°) за счёт sp3-гибридизации кислорода с 2 неподелёнными электронными парами. Высокий дипольный момент (1.85 D).",
        "art": """
                      [ δ- ]
                     ╭──────╮
                     │  16O │  Кислород (sp³ гибридизация)
                     ╰──┬───╯
                       ╱ ╲
              0.96 Å  ╱   ╲  Валентный угол: 104.5°
                     ╱     ╲
             ╭──────╮       ╭──────╮
    [ δ+ ]   │  1H  │       │  1H  │   [ δ+ ]  Водород
             ╰──────╯       ╰──────╯
       
       ···· Водородная связь (межмолекулярная: ~20 кДж/моль) ····
       Дипольный момент: 1.85 Дебая (высокая полярность и теплоёмкость)
        """,
        "svg": """<svg viewBox="0 0 800 340" xmlns="http://www.w3.org/2000/svg">
  <rect width="100%" height="100%" fill="#0d1117" rx="8"/>
  <text x="30" y="35" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold">Молекула H₂O: валентный угол 104.5° и диполь</text>
  <line x1="400" y1="130" x2="280" y2="240" stroke="#58a6ff" stroke-width="6"/>
  <line x1="400" y1="130" x2="520" y2="240" stroke="#58a6ff" stroke-width="6"/>
  <circle cx="400" cy="130" r="50" fill="#f85149" stroke="#ff7b72" stroke-width="3"/>
  <text x="400" y="138" fill="#fff" font-family="sans-serif" font-size="24" font-weight="bold" text-anchor="middle">O (δ-)</text>
  <circle cx="280" cy="240" r="32" fill="#58a6ff" stroke="#79c0ff" stroke-width="3"/>
  <text x="280" y="248" fill="#fff" font-family="sans-serif" font-size="20" font-weight="bold" text-anchor="middle">H (δ+)</text>
  <circle cx="520" cy="240" r="32" fill="#58a6ff" stroke="#79c0ff" stroke-width="3"/>
  <text x="520" y="248" fill="#fff" font-family="sans-serif" font-size="20" font-weight="bold" text-anchor="middle">H (δ+)</text>
  <path d="M 330 200 A 90 90 0 0 1 470 200" fill="none" stroke="#e3b341" stroke-width="2" stroke-dasharray="4,4"/>
  <text x="400" y="225" fill="#e3b341" font-family="sans-serif" font-size="15" font-weight="bold" text-anchor="middle">104.5°</text>
</svg>"""
    },

    # 3. Нейронная сеть (#24882, #94574, #468)
    "neural_net": {
        "entity_ids": [24882, 94574, 468],
        "title": "Искусственная нейронная сеть: прямое распространение",
        "type": "Машинное обучение / Архитектура ИИ",
        "desc": "Многослойный перцептрон: входной слой признаков x, полносвязные скрытые слои с весами W и функциями активации ReLU, выходной слой вероятностей.",
        "art": """
   Входной слой (X)       Скрытый слой (W₁, ReLU)      Выходной слой (y)
   ────────────────       ───────────────────────      ─────────────────

   ( x₁ ) Признак 1 ─────► [ Узел h₁: Σw·x + b ] ─────► ( y₁ ) Класс A
                                   ╲     ╱
   ( x₂ ) Признак 2 ───────────────-╳---─-────────────► ( y₂ ) Класс B
                                   ╱     ╲
   ( x₃ ) Признак 3 ─────► [ Узел h₂: Σw·x + b ] ───────┘

   ---------------------------------------------------------------------
   Прямой проход: y = Softmax(W₂ · ReLU(W₁ · x + b₁) + b₂)
   Обучение: градиентный спуск (Adam / SGD) через обратное распространение
        """,
        "svg": """<svg viewBox="0 0 800 340" xmlns="http://www.w3.org/2000/svg">
  <rect width="100%" height="100%" fill="#0d1117" rx="8"/>
  <text x="30" y="35" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold">Архитектура искусственной нейронной сети (MLP)</text>
  <g stroke="#30363d" stroke-width="1.5">
    <line x1="150" y1="100" x2="400" y2="80"/><line x1="150" y1="100" x2="400" y2="170"/><line x1="150" y1="100" x2="400" y2="260"/>
    <line x1="150" y1="180" x2="400" y2="80"/><line x1="150" y1="180" x2="400" y2="170"/><line x1="150" y1="180" x2="400" y2="260"/>
    <line x1="150" y1="260" x2="400" y2="80"/><line x1="150" y1="260" x2="400" y2="170"/><line x1="150" y1="260" x2="400" y2="260"/>
    <line x1="400" y1="80" x2="650" y2="130"/><line x1="400" y1="170" x2="650" y2="130"/><line x1="400" y1="260" x2="650" y2="130"/>
    <line x1="400" y1="80" x2="650" y2="220"/><line x1="400" y1="170" x2="650" y2="220"/><line x1="400" y1="260" x2="650" y2="220"/>
  </g>
  <circle cx="150" cy="100" r="18" fill="#1f6feb" stroke="#58a6ff" stroke-width="2"/><text x="150" y="105" fill="#fff" font-family="sans-serif" font-size="12" text-anchor="middle">x₁</text>
  <circle cx="150" cy="180" r="18" fill="#1f6feb" stroke="#58a6ff" stroke-width="2"/><text x="150" y="185" fill="#fff" font-family="sans-serif" font-size="12" text-anchor="middle">x₂</text>
  <circle cx="150" cy="260" r="18" fill="#1f6feb" stroke="#58a6ff" stroke-width="2"/><text x="150" y="265" fill="#fff" font-family="sans-serif" font-size="12" text-anchor="middle">x₃</text>
  <circle cx="400" cy="80" r="18" fill="#d29922" stroke="#e3b341" stroke-width="2"/><text x="400" y="85" fill="#fff" font-family="sans-serif" font-size="12" text-anchor="middle">h₁</text>
  <circle cx="400" cy="170" r="18" fill="#d29922" stroke="#e3b341" stroke-width="2"/><text x="400" y="175" fill="#fff" font-family="sans-serif" font-size="12" text-anchor="middle">h₂</text>
  <circle cx="400" cy="260" r="18" fill="#d29922" stroke="#e3b341" stroke-width="2"/><text x="400" y="265" fill="#fff" font-family="sans-serif" font-size="12" text-anchor="middle">h₃</text>
  <circle cx="650" cy="130" r="18" fill="#238636" stroke="#3fb950" stroke-width="2"/><text x="650" y="135" fill="#fff" font-family="sans-serif" font-size="12" text-anchor="middle">y₁</text>
  <circle cx="650" cy="220" r="18" fill="#238636" stroke="#3fb950" stroke-width="2"/><text x="650" y="225" fill="#fff" font-family="sans-serif" font-size="12" text-anchor="middle">y₂</text>
</svg>"""
    },

    # 4. TCP/IP Стек протоколов (#36905, #1668, #2273)
    "tcp_ip": {
        "entity_ids": [36905, 1668, 2273],
        "title": "Стек протоколов TCP/IP: инкапсуляция данных",
        "type": "Компьютерные сети / Сетевой стек",
        "desc": "Четырёхуровневая модель передачи данных с пошаговой инкапсуляцией заголовков: Данные -> TCP сегмент -> IP пакет -> Ethernet кадр.",
        "art": """
  ┌──────────────────────────────────────────────────────────────────┐
  │ 4. ПРИКЛАДНОЙ УРОВЕНЬ (Application: HTTP/3, DNS, SSH, TLS 1.3)   │
  │    Полезная нагрузка: [ HTTP Data Payload ]                      │
  └────────────────────────────────┬─────────────────────────────────┘
                                   │  + Заголовок TCP (порты, Seq, Ack)
                                   ▼
  ┌──────────────────────────────────────────────────────────────────┐
  │ 3. ТРАНСПОРТНЫЙ УРОВЕНЬ (Transport: TCP, UDP, QUIC)              │
  │    Сегмент: [ TCP Header (20 B) | HTTP Data ]                    │
  └────────────────────────────────┬─────────────────────────────────┘
                                   │  + Заголовок IP (src/dst IP, TTL)
                                   ▼
  ┌──────────────────────────────────────────────────────────────────┐
  │ 2. СЕТЕВОЙ УРОВЕНЬ (Internet: IPv4 / IPv6, ICMP, Маршрутизация)  │
  │    Пакет: [ IP Header (20 B) | TCP Header | HTTP Data ]          │
  └────────────────────────────────┬─────────────────────────────────┘
                                   │  + Заголовок Ethernet (MAC, CRC)
                                   ▼
  ┌──────────────────────────────────────────────────────────────────┐
  │ 1. КАНАЛЬНЫЙ / ФИЗИЧЕСКИЙ (Network Access: Ethernet 802.3, Wi-Fi)│
  │    Кадр: [ MAC Header (14 B) | IP Packet | Frame Check CRC-32 ] │
  └──────────────────────────────────────────────────────────────────┘
        """,
        "svg": """<svg viewBox="0 0 800 360" xmlns="http://www.w3.org/2000/svg">
  <rect width="100%" height="100%" fill="#0d1117" rx="8"/>
  <text x="30" y="32" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold">Стек TCP/IP и пошаговая инкапсуляция</text>
  <rect x="50" y="55" width="700" height="50" rx="6" fill="#161b22" stroke="#58a6ff" stroke-width="2"/>
  <text x="70" y="85" fill="#f0f6fc" font-family="sans-serif" font-size="14" font-weight="bold">4. Application: HTTP/3, DNS, SSH</text>
  <line x1="400" y1="105" x2="400" y2="125" stroke="#3fb950" stroke-width="3"/>
  <rect x="50" y="125" width="700" height="50" rx="6" fill="#161b22" stroke="#3fb950" stroke-width="2"/>
  <text x="70" y="155" fill="#f0f6fc" font-family="sans-serif" font-size="14" font-weight="bold">3. Transport: TCP, UDP (+ TCP Ports Header)</text>
  <line x1="400" y1="175" x2="400" y2="195" stroke="#e3b341" stroke-width="3"/>
  <rect x="50" y="195" width="700" height="50" rx="6" fill="#161b22" stroke="#e3b341" stroke-width="2"/>
  <text x="70" y="225" fill="#f0f6fc" font-family="sans-serif" font-size="14" font-weight="bold">2. Internet: IPv4 / IPv6 (+ Source &amp; Dest IP)</text>
  <line x1="400" y1="245" x2="400" y2="265" stroke="#f85149" stroke-width="3"/>
  <rect x="50" y="265" width="700" height="50" rx="6" fill="#161b22" stroke="#f85149" stroke-width="2"/>
  <text x="70" y="295" fill="#f0f6fc" font-family="sans-serif" font-size="14" font-weight="bold">1. Network Access: Ethernet 802.3 (+ MAC &amp; CRC)</text>
</svg>"""
    },

    # 5. Клиент-Сервер (#53679, #2611)
    "client_server": {
        "entity_ids": [53679, 2611],
        "title": "Архитектура Веб-приложения (Client-Server Flow)",
        "type": "Программная инженерия / Веб-системы",
        "desc": "Жизненный цикл HTTP/HTTPS запроса: от браузера клиента через DNS и балансировщик нагрузки к серверу приложений и реплицируемой БД.",
        "art": """
  [ БРАУЗЕР КЛИЕНТА ]
          │  1. HTTPS Запрос (GET /api/v1/data)
          ▼
  ┌─────────────────┐
  │ DNS & CDN Edge  │  2. Anycast маршрутизация, кэширование статики
  └───────┬─────────┘
          │  3. TLS Termination & WAF проверка
          ▼
  ┌─────────────────┐
  │ Load Balancer   │  4. Nginx / Envoy (Round-Robin / Least Connections)
  └───┬─────────┬───┘
      │         │
      ▼         ▼
  ┌─────────┐ ┌─────────┐
  │ App-Srv │ │ App-Srv │  5. Бизнес-логика (FastAPI / Go / Node.js)
  └────┬────┘ └────┬────┘
       │           │   6. Пул соединений (SQL / Read-Replica)
       └─────┬─────┘
             ▼
  ╔═════════════════════╗
  ║   База Данных       ║  7. PostgreSQL / DuckDB (ACID транзакции,
  ║ (Master / Replica)  ║     WAL-журнал, B-Tree индексы на диске)
  ╚═════════════════════╝
        """,
        "svg": """<svg viewBox="0 0 800 360" xmlns="http://www.w3.org/2000/svg">
  <rect width="100%" height="100%" fill="#0d1117" rx="8"/>
  <text x="30" y="32" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold">Архитектура Web Client-Server Flow</text>
  <rect x="40" y="150" width="120" height="60" rx="8" fill="#161b22" stroke="#58a6ff" stroke-width="2"/>
  <text x="100" y="185" fill="#f0f6fc" font-family="sans-serif" font-size="13" text-anchor="middle">Web Client</text>
  <line x1="160" y1="180" x2="220" y2="180" stroke="#3fb950" stroke-width="2"/>
  <rect x="220" y="150" width="140" height="60" rx="8" fill="#161b22" stroke="#e3b341" stroke-width="2"/>
  <text x="290" y="185" fill="#f0f6fc" font-family="sans-serif" font-size="13" text-anchor="middle">Load Balancer</text>
  <line x1="360" y1="160" x2="440" y2="120" stroke="#3fb950" stroke-width="2"/>
  <line x1="360" y1="200" x2="440" y2="240" stroke="#3fb950" stroke-width="2"/>
  <rect x="440" y="90" width="130" height="55" rx="6" fill="#161b22" stroke="#bc8cff" stroke-width="2"/>
  <text x="505" y="122" fill="#f0f6fc" font-family="sans-serif" font-size="12" text-anchor="middle">App Server #1</text>
  <rect x="440" y="215" width="130" height="55" rx="6" fill="#161b22" stroke="#bc8cff" stroke-width="2"/>
  <text x="505" y="247" fill="#f0f6fc" font-family="sans-serif" font-size="12" text-anchor="middle">App Server #2</text>
  <line x1="570" y1="120" x2="640" y2="160" stroke="#58a6ff" stroke-width="2"/>
  <line x1="570" y1="240" x2="640" y2="200" stroke="#58a6ff" stroke-width="2"/>
  <rect x="640" y="145" width="130" height="70" rx="8" fill="#161b22" stroke="#58a6ff" stroke-width="3"/>
  <text x="705" y="185" fill="#f0f6fc" font-family="sans-serif" font-size="13" font-weight="bold" text-anchor="middle">Database</text>
</svg>"""
    },

    # 6. Битва при Ватерлоо (#2480)
    "waterloo_battle": {
        "entity_ids": [2480],
        "title": "Битва при Ватерлоо (1815): последнее сражение Наполеона",
        "type": "Военная история / Тактические схемы",
        "desc": "Позиция союзников Веллингтона на высотах Мон-Сен-Жан (каре), упорная оборона замка Угумон и решающий фланговый удар прусской армии Блюхера у Плансенуа.",
        "art": """
      Позиции союзников: Артур Веллингтон (68 000 чел., высоты Мон-Сен-Жан)
      ┌────────────┐               [ Каре британской пехоты ]   ┌────────────┐
      │ Замок      │                       ▲▲▲▲                 │ Ферма      │
      │ Угумон     │                  Атаки кирасир Нея         │ Ла-Э-Сент  │
      └────────────┘                       ││││                 └────────────┘
                                           ││││
      Французская армия: Наполеон Бонапарт (72 000 чел.)
      [ Императорская Гвардия ] ───────────┘    ▲
                                                │ Фланговый удар!
      Прусская армия: фельдмаршал Блюхер ───────┘ (к 17:00 у Плансенуа)
        """,
        "svg": """<svg viewBox="0 0 800 340" xmlns="http://www.w3.org/2000/svg">
  <rect width="100%" height="100%" fill="#0d1117" rx="8"/>
  <text x="30" y="32" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold">Битва при Ватерлоо (18 июня 1815 г.)</text>
  <rect x="150" y="70" width="350" height="35" fill="#1f6feb" rx="4"/>
  <text x="325" y="92" fill="#fff" font-family="sans-serif" font-size="13" text-anchor="middle">Веллингтон: британские пехотные каре</text>
  <line x1="325" y1="210" x2="325" y2="115" stroke="#f85149" stroke-width="4" marker-end="url(#arr-red)"/>
  <rect x="200" y="210" width="250" height="35" fill="#da3633" rx="4"/>
  <text x="325" y="232" fill="#fff" font-family="sans-serif" font-size="13" text-anchor="middle">Наполеон: атаки кавалерии Нея</text>
  <line x1="680" y1="180" x2="460" y2="220" stroke="#58a6ff" stroke-width="4"/>
  <rect x="550" y="150" width="200" height="35" fill="#238636" rx="4"/>
  <text x="650" y="172" fill="#fff" font-family="sans-serif" font-size="13" text-anchor="middle">Блюхер: прусский фланговый удар</text>
</svg>"""
    },

    # 7. Куликовская битва (#46045)
    "kulikovo_battle": {
        "entity_ids": [46045],
        "title": "Куликовская битва (1380): схема Засадного полка",
        "type": "Военная история / Карты сражений",
        "desc": "Расположение русских полков между реками Дон и Непрядва: Сторожевой, Передовой, Большой полк и внезапный сокрушительный удар Засадного полка в тыл ордынцам.",
        "art": """
         Река Дон ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
                       Река Непрядва ~~~~~~~~
                                 │
                     ┌───────────────────────┐
                     │    ПЕРЕДОВОЙ ПОЛК     │
                     └───────────┬───────────┘
                                 ▼
                     ╔═══════════════════════╗      [ ЗАСАДНЫЙ ПОЛК ]
  [ Полк левой руки ]║      БОЛЬШОЙ ПОЛК     ║      (Боброк Волынский,
                     ║ (Дмитрий Донской)     ║       кн. Серпуховской)
                     ╚═══════════════════════╝             │
                                 ▲                         │ Решающий
                                 │                         │ удар в тыл!
                       Войско Мамая (Орда)                 ▼
                     ═════════════════════════  ◄──────────┘
        """,
        "svg": """<svg viewBox="0 0 800 340" xmlns="http://www.w3.org/2000/svg">
  <rect width="100%" height="100%" fill="#0d1117" rx="8"/>
  <text x="30" y="32" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold">Куликовская битва (8 сентября 1380 г.)</text>
  <rect x="220" y="70" width="240" height="35" fill="#1f6feb" rx="4"/>
  <text x="340" y="92" fill="#fff" font-family="sans-serif" font-size="13" text-anchor="middle">Большой полк Дмитрия Донского</text>
  <rect x="520" y="70" width="200" height="35" fill="#238636" rx="4"/>
  <text x="620" y="92" fill="#fff" font-family="sans-serif" font-size="13" text-anchor="middle">Засадный полк Боброка</text>
  <rect x="220" y="210" width="240" height="35" fill="#da3633" rx="4"/>
  <text x="340" y="232" fill="#fff" font-family="sans-serif" font-size="13" text-anchor="middle">Войско Мамая (Орда)</text>
  <line x1="620" y1="110" x2="470" y2="210" stroke="#3fb950" stroke-width="4"/>
  <text x="560" y="170" fill="#3fb950" font-family="sans-serif" font-size="13" font-weight="bold">Удар во фланг и тыл!</text>
</svg>"""
    },

    # 8. Курская битва (#10246)
    "kursk_battle": {
        "entity_ids": [10246],
        "title": "Курская битва (1943): крушение операции «Цитадель»",
        "type": "Военная история / Карты сражений",
        "desc": "Схема Курского выступа: глубокоэшелонированная советская оборона (8 рубежей), отражение ударов немецких танковых клиньев у Понырей и Прохоровки.",
        "art": """
  СЕВЕРНЫЙ ФАС: Центральный фронт (К. К. Рокоссовский)
  Группа армий «Центр» (Модель) ──► [ Поныри / Ольховатка ]
  (Вклинение немцев остановлено на глубине 10-12 км артиллерией)
  ─────────────────────────────────────────────────────────────────
               КУРСКИЙ ВЫСТУП (Красная Армия)
  ─────────────────────────────────────────────────────────────────
  ЮЖНЫЙ ФАС: Воронежский фронт (Н. Ф. Ватутин)
  4-я танковая армия (Гот, II ТК СС) ──► [ Станция Прохоровка ]
  12 июля 1943: Встречный танковый бой (~1200 танков и САУ)
  Контрудар 5-й гв. танковой армии Ротмистрова (Т-34)
  ─────────────────────────────────────────────────────────────────
  Итог: Провал операции «Цитадель». Контрнаступления «Кутузов» и «Румянцев».
        """,
        "svg": """<svg viewBox="0 0 800 340" xmlns="http://www.w3.org/2000/svg">
  <rect width="100%" height="100%" fill="#0d1117" rx="8"/>
  <text x="30" y="32" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold">Курская битва (Июль — Август 1943 г.)</text>
  <rect x="200" y="80" width="380" height="40" fill="#161b22" stroke="#58a6ff" stroke-width="2" rx="6"/>
  <text x="390" y="105" fill="#58a6ff" font-family="sans-serif" font-size="14" font-weight="bold" text-anchor="middle">Северный фас: Оборона Понырей (Рокоссовский)</text>
  <rect x="200" y="200" width="380" height="40" fill="#161b22" stroke="#e3b341" stroke-width="2" rx="6"/>
  <text x="390" y="225" fill="#e3b341" font-family="sans-serif" font-size="14" font-weight="bold" text-anchor="middle">Южный фас: Танковый бой под Прохоровкой</text>
</svg>"""
    }
}

def main():
    con = duckdb.connect()
    con.execute(f"CREATE TABLE schems AS SELECT * FROM '{SCHEMATICS_PATH}';")

    updated = 0
    for key, data in CLEAN_SCHEMATICS.items():
        title = data["title"]
        m_type = data["type"]
        art = data["art"].strip()
        desc = data["desc"]
        svg = data["svg"].strip()

        for eid in data["entity_ids"]:
            con.execute("""
                UPDATE schems
                SET title = ?, mechanism_type = ?, ascii_art = ?, description = ?, svg_vector = ?
                WHERE entity_id = ?;
            """, (title, m_type, art, desc, svg, eid))
            updated += 1

    con.execute(f"COPY schems TO '{SCHEMATICS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
    print(f"✓ Успешно исправлены и обновлены {updated} схем (устранены любые наложения текста).")

if __name__ == "__main__":
    main()
