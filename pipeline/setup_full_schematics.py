import sys
sys.stdout.reconfigure(encoding='utf-8')
import os
import duckdb

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
SCHEMATICS_PATH = os.path.join(DATA_DIR, "schematics.parquet").replace("\\", "/")

con = duckdb.connect()

con.execute("""
CREATE OR REPLACE TABLE schematics (
    id USMALLINT PRIMARY KEY,
    entity_id UINTEGER,
    title VARCHAR,
    mechanism_type VARCHAR,
    ascii_art VARCHAR,
    description VARCHAR,
    svg_vector VARCHAR
);
""")

# ==============================================================================
# 1. СХЕМЫ МЕХАНИЗМОВ И ТЕХНОЛОГИЧЕСКИХ АГРЕГАТОВ
# ==============================================================================

# ДВС (#36745)
dvs_ascii = r"""
        [ ВПУСКНОЙ ]      [ СВЕЧА / ]      [ ВЫПУСКНОЙ ]
        [  КЛАПАН  ]      [ ФОРСУНКА]      [  КЛАПАН   ]
             \                ||                /
       =======▼===============||===============▼=======
       |                    КАМЕРА                    |
       |                   СГОРАНИЯ                   |
       |               [==============]               |
       |               |   ПОРШЕНЬ    |               |
       |  ЦИЛИНДР      |   (PISTON)   |               |
       |               [======╤=======]               |
       |                      |                       |
       |                      | ШАТУН                 |
       |                      | (CONNECTING ROD)      |
       |                      |                       |
       |                   (══O══)                    |
       |                  /       \                   |
       ==================| КОЛЕН-  |===================
                         |   ВАЛ   |
                          \_______/
"""

dvs_svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 450" width="100%" height="100%">
  <rect width="600" height="450" fill="#0d1117" rx="8"/>
  <text x="300" y="32" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold" text-anchor="middle">ДВИГАТЕЛЬ ВНУТРЕННЕГО СГОРАНИЯ (КШМ)</text>
  <!-- Цилиндр -->
  <rect x="210" y="70" width="180" height="200" fill="#161b22" stroke="#30363d" stroke-width="4"/>
  <!-- Камера сгорания -->
  <polygon points="220,110 300,75 380,110" fill="#d29922" opacity="0.3"/>
  <text x="300" y="100" fill="#f0883e" font-family="sans-serif" font-size="12" text-anchor="middle">ЗОНА ВОСПЛАМЕНЕНИЯ</text>
  <!-- Клапаны -->
  <line x1="240" y1="50" x2="255" y2="75" stroke="#388bfd" stroke-width="4"/>
  <text x="235" y="45" fill="#388bfd" font-family="sans-serif" font-size="11" text-anchor="middle">Впуск</text>
  <line x1="360" y1="50" x2="345" y2="75" stroke="#f85149" stroke-width="4"/>
  <text x="365" y="45" fill="#f85149" font-family="sans-serif" font-size="11" text-anchor="middle">Выпуск</text>
  <!-- Свеча -->
  <rect x="294" y="48" width="12" height="27" fill="#e3b341" stroke="#ffffff" stroke-width="1"/>
  <!-- Поршень -->
  <rect x="220" y="125" width="160" height="65" rx="4" fill="#21262d" stroke="#58a6ff" stroke-width="2"/>
  <text x="300" y="162" fill="#c9d1d9" font-family="sans-serif" font-size="14" font-weight="bold" text-anchor="middle">ПОРШЕНЬ</text>
  <!-- Палец поршня -->
  <circle cx="300" cy="165" r="7" fill="#8b949e"/>
  <!-- Шатун -->
  <line x1="300" y1="165" x2="300" y2="310" stroke="#8b949e" stroke-width="12" stroke-linecap="round"/>
  <!-- Коленвал -->
  <circle cx="300" cy="350" r="55" fill="none" stroke="#30363d" stroke-width="2" stroke-dasharray="4,4"/>
  <circle cx="300" cy="350" r="16" fill="#58a6ff"/>
  <circle cx="300" cy="310" r="10" fill="#f0883e"/>
  <line x1="300" y1="350" x2="300" y2="310" stroke="#f0883e" stroke-width="8"/>
  <text x="300" y="420" fill="#8b949e" font-family="sans-serif" font-size="12" text-anchor="middle">Кривошип коленчатого вала (вращение 360°)</text>
</svg>"""

# Доменная печь (#59372)
blast_ascii = r"""
                      [ ШИХТА: РУДА + КОКС + ФЛЮС ]
                                  │   │
                                  ▼   ▼
                        ┌───────────────────┐
                        │     КОЛОШНИК      │ ~250 °C
                        └─────────┬─────────┘
                                 / \
                                /   \
                               /     \  ШАХТА (Восстановление Fe₂O₃ ──► FeO ──► Fe)
                              /       \ ~400-800 °C
                             /         \
                            │  РАСПАР   │ ~1000 °C (Начало размягчения и плавления)
                             \         /
                              \       / ЗАПЛЕЧИКИ (Капли чугуна стекают вниз)
                        ═══════\═════/═══════
       [ГОРЯЧЕЕ ДУТЬЕ] ──► ──( ФУРМЫ )── ◄── [КИСЛОРОД + ГАЗ] (~1150 °C / зона горения 2000 °C)
                        ═══════│     │═══════
                               │ГОРН │
            [ВЫХОД ШЛАКА]  ◄── ├─────┤ ──► [ВЫПУСК ЖИДКОГО ЧУГУНА] (~1400 °C)
                               └─────┘
"""

blast_svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 480" width="100%" height="100%">
  <rect width="600" height="480" fill="#0d1117" rx="8"/>
  <text x="300" y="30" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold" text-anchor="middle">ДОМЕННАЯ ПЕЧЬ: ТЕХНОЛОГИЧЕСКИЙ ПРОФИЛЬ</text>
  <!-- Корпус печи -->
  <polygon points="250,80 350,80 380,240 370,330 350,380 350,430 250,430 250,380 230,330 220,240" fill="#161b22" stroke="#e67e22" stroke-width="3"/>
  <!-- Температурные зоны -->
  <text x="300" y="110" fill="#8b949e" font-family="sans-serif" font-size="11" text-anchor="middle">Колошник (~250 °C)</text>
  <text x="300" y="180" fill="#f0883e" font-family="sans-serif" font-size="12" text-anchor="middle">Шахта: Восстановление Fe (400-800 °C)</text>
  <text x="300" y="270" fill="#ff7b72" font-family="sans-serif" font-size="12" text-anchor="middle">Распар: Размягчение (1000 °C)</text>
  <text x="300" y="340" fill="#ffa657" font-family="sans-serif" font-size="11" text-anchor="middle">Заплечики</text>
  <!-- Горн (жидкий чугун и шлак) -->
  <rect x="252" y="385" width="96" height="22" fill="#79c0ff" opacity="0.4"/>
  <text x="300" y="400" fill="#79c0ff" font-family="sans-serif" font-size="10" text-anchor="middle">Шлак (плавает сверху)</text>
  <rect x="252" y="407" width="96" height="22" fill="#ff7b72" opacity="0.8"/>
  <text x="300" y="422" fill="#ffffff" font-family="sans-serif" font-size="11" font-weight="bold" text-anchor="middle">Жидкий чугун 1400°C</text>
  <!-- Фурмы -->
  <line x1="160" y1="365" x2="235" y2="365" stroke="#388bfd" stroke-width="4" marker-end="url(#arrow)"/>
  <text x="190" y="355" fill="#388bfd" font-family="sans-serif" font-size="11" text-anchor="middle">Горячее дутье (1150°C)</text>
  <line x1="440" y1="365" x2="365" y2="365" stroke="#388bfd" stroke-width="4"/>
  <!-- Летка -->
  <line x1="350" y1="418" x2="430" y2="418" stroke="#ff7b72" stroke-width="3"/>
  <text x="475" y="422" fill="#ff7b72" font-family="sans-serif" font-size="11">Чугунная летка</text>
</svg>"""

# Кислородный конвертер стали (#22037)
steel_ascii = r"""
                       [ КИСЛОРОДНАЯ ФУРМА ]
                       [ (ДАВЛЕНИЕ 1.5 МПа)]
                                │  │
                                │  │ O₂ (Сверхзвуковая струя)
                                ▼  ▼
                         ┌──────────────┐
                         │   ГОРЛОВИНА  │  ◄── [ВЫХОД КОНВЕРТЕРНЫХ ГАЗОВ CO/CO₂]
                        /                \
                       /   ФОНТАН ШЛАКА   \
                      /   И МЕТАЛЛА        \
                     │                      │  КОНВЕРТЕР (ФУТЕРОВКА ИЗ ДОЛОМИТА)
                     │    ВАННА СТАЛИ       │  ТЕМПЕРАТУРА ФАКЕЛА: 1600-1700 °C
                     │  ~~~~~~~~~~~~~~~~~~  │
                     │  [ЖИДКАЯ СТАЛЬ (Fe)] │  ◄── Окисление C, Si, Mn, P
                      \                    /
                       \__________________/
"""

steel_svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 450" width="100%" height="100%">
  <rect width="600" height="450" fill="#0d1117" rx="8"/>
  <text x="300" y="32" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold" text-anchor="middle">КИСЛОРОДНО-КОНВЕРТЕРНЫЙ ПРОЦЕСС ВЫПЛАВКИ СТАЛИ</text>
  <!-- Корпус конвертера -->
  <path d="M220,120 L240,80 L360,80 L380,120 L400,240 L380,360 L220,360 L200,240 Z" fill="#161b22" stroke="#58a6ff" stroke-width="3"/>
  <!-- Жидкий металл -->
  <path d="M205,250 Q300,240 395,250 L380,355 L220,355 Z" fill="#f85149" opacity="0.8"/>
  <text x="300" y="310" fill="#ffffff" font-family="sans-serif" font-size="14" font-weight="bold" text-anchor="middle">ЖИДКАЯ СТАЛЬ (1600 °C)</text>
  <!-- Кислородная фурма -->
  <rect x="293" y="20" width="14" height="180" fill="#8b949e" stroke="#ffffff" stroke-width="1"/>
  <!-- Струя O2 -->
  <polygon points="295,200 305,200 320,260 280,260" fill="#79c0ff" opacity="0.7"/>
  <text x="300" y="235" fill="#ffffff" font-family="sans-serif" font-size="11" font-weight="bold" text-anchor="middle">O₂ (1.5 МПа)</text>
  <!-- Факел газов -->
  <text x="440" y="100" fill="#d29922" font-family="sans-serif" font-size="11">Отходящие газы (CO/CO₂)</text>
  <line x1="360" y1="90" x2="420" y2="95" stroke="#d29922" stroke-width="2"/>
</svg>"""

# Транзистор (#21679)
transistor_ascii = r"""
        БИПОЛЯРНЫЙ ТРАНЗИСТОР (N-P-N):       ПОЛЕВОЙ МОП-ТРАНЗИСТОР (MOSFET):

               КОЛЛЕКТОР (C)                           СТОК (DRAIN)
                    │                                       │
                 ┌──┴──┐                                 ┌──┴──┐
                 │  N  │                                 │  N+ │
                 ├─────┤                                 └─────┘
   БАЗА (B) ────►│  P  │ тонкая база      ЗАТВОР (GATE) ──||───  КАНАЛ (n-channel)
                 ├─────┤                                 ┌─────┐
                 │  N  │                                 │  N+ │
                 └──┬──┘                                 └──┬──┘
                    │                                       │
               ЭМИТТЕР (E)                             ИСТОК (SOURCE)
"""

transistor_svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 400" width="100%" height="100%">
  <rect width="600" height="400" fill="#0d1117" rx="8"/>
  <text x="300" y="30" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold" text-anchor="middle">АРХИТЕКТУРА ТРАНЗИСТОРА (BJT &amp; MOSFET)</text>
  <!-- NPN Слева -->
  <rect x="70" y="70" width="180" height="260" rx="6" fill="#161b22" stroke="#30363d" stroke-width="2"/>
  <text x="160" y="95" fill="#58a6ff" font-family="sans-serif" font-size="13" font-weight="bold" text-anchor="middle">БИПОЛЯРНЫЙ N-P-N</text>
  <rect x="90" y="120" width="140" height="50" fill="#1f6feb" opacity="0.4"/>
  <text x="160" y="150" fill="#ffffff" font-family="sans-serif" font-size="12" text-anchor="middle">Коллектор (N)</text>
  <rect x="90" y="175" width="140" height="30" fill="#da3633" opacity="0.5"/>
  <text x="160" y="195" fill="#ffffff" font-family="sans-serif" font-size="11" text-anchor="middle">База (P) тонкая</text>
  <rect x="90" y="210" width="140" height="50" fill="#1f6feb" opacity="0.4"/>
  <text x="160" y="240" fill="#ffffff" font-family="sans-serif" font-size="12" text-anchor="middle">Эмиттер (N)</text>
  <!-- Выводы -->
  <line x1="160" y1="70" x2="160" y2="120" stroke="#c9d1d9" stroke-width="3"/>
  <line x1="30" y1="190" x2="90" y2="190" stroke="#f0883e" stroke-width="3"/>
  <text x="50" y="180" fill="#f0883e" font-family="sans-serif" font-size="11">База</text>
  <line x1="160" y1="260" x2="160" y2="300" stroke="#c9d1d9" stroke-width="3"/>
  <!-- Полевой Справа -->
  <rect x="340" y="70" width="200" height="260" rx="6" fill="#161b22" stroke="#30363d" stroke-width="2"/>
  <text x="440" y="95" fill="#2ea043" font-family="sans-serif" font-size="13" font-weight="bold" text-anchor="middle">ПОЛЕВОЙ МОП (MOSFET)</text>
  <rect x="360" y="130" width="45" height="40" fill="#238636"/>
  <text x="382" y="155" fill="#ffffff" font-family="sans-serif" font-size="11" text-anchor="middle">Исток</text>
  <rect x="475" y="130" width="45" height="40" fill="#238636"/>
  <text x="497" y="155" fill="#ffffff" font-family="sans-serif" font-size="11" text-anchor="middle">Сток</text>
  <rect x="410" y="145" width="60" height="15" fill="#388bfd" opacity="0.6"/>
  <text x="440" y="157" fill="#ffffff" font-family="sans-serif" font-size="9" text-anchor="middle">n-канал</text>
  <line x1="410" y1="120" x2="470" y2="120" stroke="#d29922" stroke-width="4"/>
  <text x="440" y="112" fill="#d29922" font-family="sans-serif" font-size="11" text-anchor="middle">Затвор (Gate)</text>
</svg>"""

# ==============================================================================
# 2. ИСТОРИЧЕСКИЕ КАРТЫ СРАЖЕНИЙ (BATTLE MAPS)
# ==============================================================================

# Битва при Каннах (#26783)
cannae_ascii = r"""
        КАРФАГЕНЯНЕ (ГАННИБАЛ)            РИМСКИЕ ЛЕГИОНЫ (ВАРРОН)
  [Испанская/галльская конница]            [Римская конница]
           (Гасдрубал)                            (Павел)
                │                                    │
    ┌───────────┴────────────────┐                   │
    │  ИЗОГНУТЫЙ ПОЛУМЕСЯЦ       │          ═════════▼═════════
    │  Галлы и испанцы в центре  │   ◄════  86 000 ЛЕГИОНЕРОВ
    └───────────┬────────────────┘   ДАВЯТ  ПЛОТНЫЙ ГЛУБОКИЙ КЛИН
                │                    ВПЕРЕД ═════════╤═════════
   [Африканские ветераны во фланг]                   │
                │                                    │
        ════════▼════════════════════════════════════▼═════════
        [РЕКА АУФИД / ОФАНТО] (Прикрывает южный фланг боя)
        ────────────────────────────────────────────────────────
        ТАКТИКА: Центр Ганнибала умышленно отступает назад, 
        образуя мешок. Конница громит римские фланги и запирает
        окружение с тыла. Классический шедевр окружения в истории!
"""

cannae_svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 650 420" width="100%" height="100%">
  <rect width="650" height="420" fill="#0d1117" rx="8"/>
  <text x="325" y="30" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold" text-anchor="middle">БИТВА ПРИ КАННАХ (216 г. до н.э.) — ДВОЙНОЙ ОХВАТ ГАННИБАЛА</text>
  <!-- Река Ауфид -->
  <path d="M0,380 Q200,350 400,370 T650,360" fill="none" stroke="#388bfd" stroke-width="12" opacity="0.6"/>
  <text x="540" y="395" fill="#79c0ff" font-family="sans-serif" font-size="12">Река Ауфид (Офанто)</text>
  <!-- Римский клин (Синие) -->
  <rect x="360" y="140" width="140" height="140" rx="4" fill="#1f6feb" opacity="0.7" stroke="#ffffff" stroke-width="1.5"/>
  <text x="430" y="210" fill="#ffffff" font-family="sans-serif" font-size="13" font-weight="bold" text-anchor="middle">РИМЛЯНЕ</text>
  <text x="430" y="230" fill="#c9d1d9" font-family="sans-serif" font-size="11" text-anchor="middle">86 000 легионеров</text>
  <line x1="360" y1="210" x2="280" y2="210" stroke="#f85149" stroke-width="4" marker-end="url(#arrow)"/>
  <!-- Карфагенский полумесяц (Красные) -->
  <path d="M220,100 Q280,210 220,320" fill="none" stroke="#f85149" stroke-width="14" stroke-linecap="round"/>
  <text x="180" y="215" fill="#f85149" font-family="sans-serif" font-size="11" font-weight="bold">Центр (Галлы/Испанцы)</text>
  <!-- Африканские фаланги на флангах -->
  <rect x="230" y="90" width="40" height="25" fill="#da3633"/>
  <text x="250" y="80" fill="#ff7b72" font-family="sans-serif" font-size="10" text-anchor="middle">Ветераны</text>
  <rect x="230" y="305" width="40" height="25" fill="#da3633"/>
  <text x="250" y="345" fill="#ff7b72" font-family="sans-serif" font-size="10" text-anchor="middle">Ветераны</text>
  <!-- Стрелы охвата конницы Гасдрубала -->
  <path d="M160,80 Q350,40 520,120" fill="none" stroke="#d29922" stroke-width="3" stroke-dasharray="6,4"/>
  <path d="M520,120 L530,220" fill="none" stroke="#d29922" stroke-width="4"/>
  <polygon points="530,220 525,205 535,205" fill="#d29922"/>
  <text x="470" y="70" fill="#d29922" font-family="sans-serif" font-size="11" font-weight="bold">Удар тяжелой конницы в тыл</text>
  <!-- Аннотация -->
  <rect x="30" y="300" width="160" height="50" rx="4" fill="#161b22" stroke="#30363d"/>
  <text x="110" y="320" fill="#8b949e" font-family="sans-serif" font-size="10" text-anchor="middle">Потери Рима: ~70 000</text>
  <text x="110" y="338" fill="#39d353" font-family="sans-serif" font-size="10" text-anchor="middle">Полное окружение котла</text>
</svg>"""

# Бородинское сражение (#28852)
borodino_ascii = r"""
        АРМИЯ НАПОЛЕОНА (135 000)          РУССКАЯ АРМИЯ КУТУЗОВА (120 000)
    [Северный фланг: Богарне]       ──►    [Правый фланг: Барклай де Толли]
    ───────────────────────────────────────────────────────────────────────
    [Центр: Атака на Курганную]    ──►   [БАТАРЕЯ РАЕВСКОГО] (18 орудий)
    [высоту дивизиями Морана]              Высота несколько раз переходит из рук в руки
    ───────────────────────────────────────────────────────────────────────
    [Южный фланг: Мюрат, Даву, Ней] ──►   [БАГРАТИОНОВЫ ФЛЕШИ]
    (8 массированных штурмов)              Смертельное ранение П.И. Багратиона
    ───────────────────────────────────────────────────────────────────────
    [РЕЙД ВО ФЛАНГ]: Кавалерия Уварова и казаки Платова обходят армию 
    Наполеона с севера через реку Колочь, задерживая решающий удар французов.
"""

borodino_svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 650 420" width="100%" height="100%">
  <rect width="650" height="420" fill="#0d1117" rx="8"/>
  <text x="325" y="30" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold" text-anchor="middle">БОРОДИНСКОЕ СРАЖЕНИЕ (26 августа / 7 сентября 1812 г.)</text>
  <!-- Река Колоча -->
  <path d="M50,100 Q250,130 400,90 T650,110" fill="none" stroke="#388bfd" stroke-width="8" opacity="0.6"/>
  <text x="250" y="115" fill="#79c0ff" font-family="sans-serif" font-size="11">река Колоча</text>
  <!-- Русские укрепления (Зеленые) -->
  <!-- Батарея Раевского -->
  <polygon points="400,180 430,165 430,205" fill="#238636" stroke="#ffffff" stroke-width="1"/>
  <text x="445" y="190" fill="#39d353" font-family="sans-serif" font-size="12" font-weight="bold">Курганная высота (Раевский)</text>
  <!-- Багратионовы флеши -->
  <polygon points="360,280 390,260 390,310" fill="#238636" stroke="#ffffff" stroke-width="1"/>
  <text x="405" y="295" fill="#39d353" font-family="sans-serif" font-size="12" font-weight="bold">Багратионовы флеши</text>
  <!-- Шевардинский редут -->
  <circle cx="150" cy="300" r="14" fill="#30363d" stroke="#8b949e"/>
  <text x="150" y="330" fill="#8b949e" font-family="sans-serif" font-size="10" text-anchor="middle">Шевардино</text>
  <!-- Французские удары (Синие стрелы Наполеона) -->
  <path d="M180,290 L340,285" fill="none" stroke="#1f6feb" stroke-width="5"/>
  <polygon points="350,285 335,278 335,292" fill="#1f6feb"/>
  <text x="250" y="275" fill="#58a6ff" font-family="sans-serif" font-size="11" font-weight="bold">Штурм Нея и Мюрата</text>
  <path d="M220,180 L380,185" fill="none" stroke="#1f6feb" stroke-width="5"/>
  <polygon points="390,185 375,178 375,192" fill="#1f6feb"/>
  <!-- Рейд Платова и Уварова -->
  <path d="M480,90 Q300,50 180,90" fill="none" stroke="#d29922" stroke-width="3" stroke-dasharray="6,4"/>
  <polygon points="180,90 195,85 195,95" fill="#d29922"/>
  <text x="320" y="65" fill="#d29922" font-family="sans-serif" font-size="11">Рейд казаков Платова и Уварова в тыл</text>
</svg>"""

# Сталинградская битва (#2010) — Операция «Уран»
stalingrad_ascii = r"""
        ОПЕРАЦИЯ «УРАН» (КОНТРНАСТУПЛЕНИЕ ПОД СТАЛИНГРАДОМ)
     ══════════════════════════════════════════════════════════
     ЮГО-ЗАПАДНЫЙ И ДОНСКОЙ ФРОНТЫ        СТАЛИНГРАДСКИЙ ФРОНТ
     (Ватутин, Рокоссовский)             (Ерёменко)
           │                                   │
           ▼ (Северный удар)                   ▼ (Южный удар)
     ┌────────────────────────┐          ┌───────────────────────┐
     │ Прорыв румынской       │          │ Прорыв румынских      │
     │ 3-й армии на Дону      │          │ позиций к югу от Волги│
     └───────────┬────────────┘          └───────────┬───────────┘
                 │                                   │
                 ▼                                   ▼
        ══════════════════════════════════════════════════════
        СОЕДИНЕНИЕ В РАЙОНЕ ГОРОДА КАЛАЧ-НА-ДОНУ (23.11.1942)
        ──────────────────────────────────────────────────────
        В КОТЛЕ ОКАЗАЛИСЬ: 6-я полевая армия Паулюса и части
        4-й танковой армии вермахта (всего 330 000 солдат).
        Коренной перелом в Великой Отечественной войне!
"""

stalingrad_svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 650 420" width="100%" height="100%">
  <rect width="650" height="420" fill="#0d1117" rx="8"/>
  <text x="325" y="30" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold" text-anchor="middle">ОПЕРАЦИЯ «УРАН» — ОКРУЖЕНИЕ ПОД СТАЛИНГРАДОМ (ноябрь 1942)</text>
  <!-- Река Волга и Дон -->
  <path d="M520,60 Q510,200 480,400" fill="none" stroke="#388bfd" stroke-width="8" opacity="0.6"/>
  <text x="540" y="240" fill="#79c0ff" font-family="sans-serif" font-size="12">Волга</text>
  <path d="M120,60 Q260,180 200,380" fill="none" stroke="#388bfd" stroke-width="6" opacity="0.4"/>
  <text x="140" y="150" fill="#79c0ff" font-family="sans-serif" font-size="11">Дон</text>
  <!-- Котел Сталинграда (Синие вермахт) -->
  <ellipse cx="440" cy="220" rx="60" ry="45" fill="#161b22" stroke="#f85149" stroke-width="3" stroke-dasharray="4,4"/>
  <text x="440" y="215" fill="#f85149" font-family="sans-serif" font-size="12" font-weight="bold" text-anchor="middle">6-Я АРМИЯ</text>
  <text x="440" y="235" fill="#c9d1d9" font-family="sans-serif" font-size="11" text-anchor="middle">Паулюс (330 тыс.)</text>
  <!-- Северная клешня РККА (Красная) -->
  <path d="M160,90 Q280,120 300,230" fill="none" stroke="#da3633" stroke-width="6"/>
  <polygon points="300,230 290,215 305,215" fill="#da3633"/>
  <text x="230" y="110" fill="#ff7b72" font-family="sans-serif" font-size="11" font-weight="bold">Юго-Западный фронт</text>
  <!-- Южная клешня РККА -->
  <path d="M400,350 Q340,320 305,245" fill="none" stroke="#da3633" stroke-width="6"/>
  <polygon points="305,245 300,260 315,260" fill="#da3633"/>
  <text x="390" y="340" fill="#ff7b72" font-family="sans-serif" font-size="11" font-weight="bold">Сталинградский фронт</text>
  <!-- Калач-на-Дону -->
  <circle cx="300" cy="235" r="8" fill="#e3b341"/>
  <text x="300" y="260" fill="#e3b341" font-family="sans-serif" font-size="11" font-weight="bold" text-anchor="middle">Калач-на-Дону (смыкание клещей)</text>
</svg>"""

# ==============================================================================
# 3. ХИМИЧЕСКИЕ СТРУКТУРНЫЕ ФОРМУЛЫ (2D ASCII + ВЕКТОРНЫЙ SVG)
# ==============================================================================

# Ацетилсалициловая кислота / Аспирин (#7069)
aspirin_ascii = r"""
              O
             //
            C — OH  (Карбоксильная группа)
           /
      ====C====
     //       \\
    C          C — O — C == O  (Сложноэфирная ацетильная группа)
    |  БЕНЗОЛ  |       |
    C          C       CH₃
     \\       //
      ====C====
"""

aspirin_svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 350" width="100%" height="100%">
  <rect width="500" height="350" fill="#0d1117" rx="8"/>
  <text x="250" y="30" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold" text-anchor="middle">АЦЕТИЛСАЛИЦИЛОВАЯ КИСЛОТА (АСПИРИН, C₉H₈O₄)</text>
  <g transform="translate(150, 80)" stroke="#58a6ff" stroke-width="3" fill="none">
    <!-- Бензольное кольцо -->
    <polygon points="60,60 110,30 160,60 160,120 110,150 60,120" stroke="#c9d1d9" stroke-width="3"/>
    <circle cx="110" cy="90" r="32" stroke="#8b949e" stroke-width="2" stroke-dasharray="4,4"/>
    <!-- Карбоксил -COOH -->
    <line x1="160" y1="60" x2="210" y2="30"/>
    <line x1="210" y1="30" x2="250" y2="45"/>
    <line x1="207" y1="30" x2="207" y2="-10"/>
    <line x1="213" y1="30" x2="213" y2="-10"/>
    <!-- Эфирная группа -OCOCH3 -->
    <line x1="160" y1="120" x2="200" y2="145"/>
    <line x1="220" y1="145" x2="250" y2="130"/>
    <line x1="250" y1="130" x2="290" y2="150"/>
    <line x1="247" y1="130" x2="247" y2="90"/>
    <line x1="253" y1="130" x2="253" y2="90"/>
  </g>
  <!-- Текстовые атомы -->
  <text x="365" y="115" fill="#ff7b72" font-family="sans-serif" font-size="14" font-weight="bold">O</text>
  <text x="405" y="130" fill="#ff7b72" font-family="sans-serif" font-size="14" font-weight="bold">OH</text>
  <text x="355" y="230" fill="#ff7b72" font-family="sans-serif" font-size="14" font-weight="bold">O</text>
  <text x="400" y="170" fill="#ff7b72" font-family="sans-serif" font-size="14" font-weight="bold">O</text>
  <text x="445" y="235" fill="#79c0ff" font-family="sans-serif" font-size="14" font-weight="bold">CH₃</text>
  <text x="250" y="320" fill="#8b949e" font-family="sans-serif" font-size="12" text-anchor="middle">Ингибитор циклооксигеназы (ЦОГ-1 и ЦОГ-2) • Антиагрегант и анальгетик</text>
</svg>"""

# Кофеин (#8672)
caffeine_ascii = r"""
            O
            ||
        CH₃—N —— C ===== O
            |    |
        O = C    C —— N — CH₃
            |   //     \\
        CH₃—N — C       CH
                 \     /
                  N ===
"""

caffeine_svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 350" width="100%" height="100%">
  <rect width="500" height="350" fill="#0d1117" rx="8"/>
  <text x="250" y="30" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold" text-anchor="middle">КОФЕИН (1,3,7-ТРИМЕТИЛКСАНТИН, C₈H₁₀N₄O₂)</text>
  <!-- Пуриновое бициклическое ядро -->
  <g transform="translate(140, 80)" stroke="#58a6ff" stroke-width="2.5" fill="none">
    <!-- 6-членный цикл -->
    <polygon points="60,60 110,30 160,60 160,120 110,150 60,120" stroke="#c9d1d9" stroke-width="2"/>
    <!-- 5-членный цикл имидазола -->
    <polygon points="160,60 210,80 190,135 160,120" stroke="#79c0ff" stroke-width="2"/>
    <!-- Карбонилы =O -->
    <line x1="57" y1="120" x2="20" y2="140" stroke="#ff7b72" stroke-width="3"/>
    <line x1="110" y1="28" x2="110" y2="-5" stroke="#ff7b72" stroke-width="3"/>
  </g>
  <text x="145" y="230" fill="#ff7b72" font-family="sans-serif" font-size="14" font-weight="bold">O</text>
  <text x="250" y="70" fill="#ff7b72" font-family="sans-serif" font-size="14" font-weight="bold">O</text>
  <text x="185" y="145" fill="#388bfd" font-family="sans-serif" font-size="13" font-weight="bold">N-CH₃</text>
  <text x="315" y="160" fill="#388bfd" font-family="sans-serif" font-size="13" font-weight="bold">N-CH₃</text>
  <text x="250" y="320" fill="#8b949e" font-family="sans-serif" font-size="12" text-anchor="middle">Антагонист аденозиновых рецепторов A₁ и A₂A в ЦНС</text>
</svg>"""

# Пенициллины (#19093)
penicillin_ascii = r"""
        R — C == O
            |
            NH
            |               S
         O = C ———— CH —— CH   CH₃
             |      |      | \ /
             N ———— CH ——— C   CH₃
                    |      |
                    COOH   H
           [БЕТА-ЛАКТАМ] [ТИАЗОЛИДИН]
"""

penicillin_svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 520 350" width="100%" height="100%">
  <rect width="520" height="350" fill="#0d1117" rx="8"/>
  <text x="260" y="30" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold" text-anchor="middle">БЕТА-ЛАКТАМНОЕ ЯДРО ПЕНИЦИЛЛИНОВ (6-АПК)</text>
  <g transform="translate(130, 90)" stroke="#58a6ff" stroke-width="2.5" fill="none">
    <!-- 4-членный бета-лактамный цикл -->
    <rect x="70" y="60" width="60" height="60" stroke="#f85149" stroke-width="3" rx="2"/>
    <text x="100" y="95" fill="#f85149" font-family="sans-serif" font-size="11" text-anchor="middle">β-лактам</text>
    <!-- Карбонил =O бета-лактама -->
    <line x1="68" y1="120" x2="35" y2="140" stroke="#f85149" stroke-width="3"/>
    <!-- 5-членный тиазолидиновый цикл -->
    <polygon points="130,60 180,40 210,80 180,120 130,120" stroke="#e3b341" stroke-width="2.5"/>
    <text x="170" y="85" fill="#e3b341" font-family="sans-serif" font-size="10" text-anchor="middle">тиазолидин</text>
  </g>
  <text x="145" y="240" fill="#ff7b72" font-family="sans-serif" font-size="14" font-weight="bold">=O</text>
  <text x="310" y="130" fill="#e3b341" font-family="sans-serif" font-size="14" font-weight="bold">S</text>
  <text x="350" y="170" fill="#79c0ff" font-family="sans-serif" font-size="12">-(CH₃)₂</text>
  <text x="260" y="320" fill="#8b949e" font-family="sans-serif" font-size="12" text-anchor="middle">Ингибирует транспептидазу бактериальной клеточной стенки</text>
</svg>"""

# Серная кислота (#21908)
sulfuric_ascii = r"""
               O
               ||
        HO —— S ===== O
               |
               OH
    (Тетраэдрическая молекула H₂SO₄)
"""

sulfuric_svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 450 320" width="100%" height="100%">
  <rect width="450" height="320" fill="#0d1117" rx="8"/>
  <text x="225" y="30" fill="#58a6ff" font-family="sans-serif" font-size="16" font-weight="bold" text-anchor="middle">СЕРНАЯ КИСЛОТА (H₂SO₄)</text>
  <circle cx="225" cy="160" r="28" fill="#e3b341"/>
  <text x="225" y="167" fill="#000000" font-family="sans-serif" font-size="20" font-weight="bold" text-anchor="middle">S</text>
  <!-- Связи =O -->
  <line x1="225" y1="132" x2="225" y2="70" stroke="#ff7b72" stroke-width="4"/>
  <circle cx="225" cy="60" r="18" fill="#ff7b72"/>
  <text x="225" y="66" fill="#ffffff" font-family="sans-serif" font-size="14" font-weight="bold" text-anchor="middle">O</text>
  <line x1="250" y1="170" x2="310" y2="195" stroke="#ff7b72" stroke-width="4"/>
  <circle cx="325" cy="200" r="18" fill="#ff7b72"/>
  <text x="325" y="206" fill="#ffffff" font-family="sans-serif" font-size="14" font-weight="bold" text-anchor="middle">O</text>
  <!-- Связи -OH -->
  <line x1="198" y1="160" x2="140" y2="160" stroke="#58a6ff" stroke-width="3"/>
  <text x="100" y="166" fill="#79c0ff" font-family="sans-serif" font-size="15" font-weight="bold">HO-</text>
  <line x1="225" y1="188" x2="225" y2="245" stroke="#58a6ff" stroke-width="3"/>
  <text x="225" y="270" fill="#79c0ff" font-family="sans-serif" font-size="15" font-weight="bold" text-anchor="middle">-OH</text>
</svg>"""

all_schematics = [
    (1, 36745, "Двигатель внутреннего сгорания: кривошипно-шатунный механизм", "Кинематическая схема", dvs_ascii, "Преобразует тепловую энергию расширения сгорающих газов в движение поршня и вращение коленчатого вала через шатун.", dvs_svg),
    (2, 59372, "Доменная печь: противоток шихты и восстановительных газов", "Металлургический агрегат", blast_ascii, "Вертикальная шахтная печь непрерывного действия для выплавки жидкого чугуна из руды с использованием кокса и кислородного дутья.", blast_svg),
    (3, 22037, "Кислородный конвертер: продувка и обезуглероживание стали", "Металлургический агрегат", steel_ascii, "Сталеплавильный сосуд с огнеупорной футеровкой для продувки чугуна кислородом с выгоранием углерода до стали.", steel_svg),
    (4, 21679, "Транзистор: структура p-n переходов и полевого управления током", "Электронный компонент", transistor_ascii, "Полупроводниковый триод, где малый входной сигнал базы или затвора управляет мощным током силовой цепи.", transistor_svg),
    (5, 26783, "Битва при Каннах (216 г. до н.э.): классический двойной охват", "Карта сражения", cannae_ascii, "Тактический шедевр Ганнибала: отступающий выпуклый центр завлек римские легионы в мешок, конница заперла кольцо с тыла.", cannae_svg),
    (6, 28852, "Бородинское сражение (1812 г.): схема расположения и ключевые пункты", "Карта сражения", borodino_ascii, "Генеральное сражение Отечественной войны 1812 года: оборона Багратионовых флешей, батареи Раевского и рейд конницы Уварова.", borodino_svg),
    (7, 2010,  "Сталинградская битва: операция «Уран» (окружение 6-й армии)", "Карта сражения", stalingrad_ascii, "Стратегический контрудар советских фронтов с окружением 330-тысячной группировки Паулюса в районе Калача-на-Дону.", stalingrad_svg),
    (8, 7069,  "Аспирин (ацетилсалициловая кислота): химическая структура", "Химическая структура", aspirin_ascii, "Сложный эфир салициловой и уксусной кислот. Необратимо ингибирует циклооксигеназу, блокируя синтез тромбоксана и простагландинов.", aspirin_svg),
    (9, 8672,  "Кофеин: пуриновое гетероциклическое ядро", "Химическая структура", caffeine_ascii, "1,3,7-триметилксантин. Блокирует аденозиновые рецепторы нейронов, стимулируя сердечную деятельность и умственную активность.", caffeine_svg),
    (10, 19093, "Пенициллины: бициклическое бета-лактамное ядро (6-АПК)", "Химическая структура", penicillin_ascii, "Конденсированная система из четырехчленного бета-лактамного и пятичленного тиазолидинового колец.", penicillin_svg),
    (11, 21908, "Серная кислота: тетраэдрическое строение молекулы", "Химическая структура", sulfuric_ascii, "Сильная двухосновная кислота, где атом серы находится в высшей степени окисления +6.", sulfuric_svg)
]

for row in all_schematics:
    con.execute("INSERT INTO schematics VALUES (?, ?, ?, ?, ?, ?, ?)", row)

con.execute(f"COPY schematics TO '{SCHEMATICS_PATH}' (FORMAT PARQUET, COMPRESSION ZSTD);")
print(f"✅ schematics.parquet успешно обновлен! Всего {len(all_schematics)} схем, карт сражений и химических структур со сверхлегкими SVG-векторами.")
