# mini-wiki

[![CI](https://github.com/MrProLopstar/mini-wiki/actions/workflows/ci.yml/badge.svg)](https://github.com/MrProLopstar/mini-wiki/actions/workflows/ci.yml)

Локальная офлайн-энциклопедия на Parquet: быстрый нативный просмотрщик (Rust TUI), Python-версия и MCP-сервер для доступа из ИИ-агентов.

**Скачать:** готовый автономный `mini-wiki.exe` для Windows (база данных встроена в бинарник) — в [Releases](https://github.com/MrProLopstar/mini-wiki/releases/latest).

## Данные

`data/` содержит около **452 000 статей**, 843 000 связей, 334 000 фактов и 82 000 датировок. Формат — Parquet/ZSTD, без внешней СУБД.

Текущий размер базы — около **31 МБ** (лимит проекта 100 МБ). Бэкапы перед операциями пишутся в `data/backups`, который вынесен за пределы дискового лимита; старые снимки можно удалять.

Parquet сжат ZSTD уровня 19; `entities.parquet` отсортирован по категории, что даёт двукратный выигрыш без потери данных. Кэш Википедии и снимки кандидатов хранятся в gzip. После массовых правок таблицы можно перепаковать:

```bat
python pipeline\repack_data.py
```

| Файл | Содержимое |
|---|---|
| `entities.parquet` | статьи: id, название, категория, описание |
| `links.parquet` | направленные связи графа |
| `relation_types.parquet` | типы связей (прямое/обратное имя, домен) |
| `facts.parquet` | характеристики статей |
| `timeline.parquet` | датировки событий |
| `schematics.parquet` | 326 схем: ANSI-арт, SVG и компактный vector DSL |
| `process_steps.parquet` | пошаговые техпроцессы |


## Нативный просмотрщик

```bat
run.bat
```

или:

```bat
mini-wiki.exe data
```

Загрузка базы занимает около 2 секунд, дальше всё работает из памяти.

### Управление

| Клавиша | Действие |
|---|---|
| `↑` / `↓` | выбор ссылки |
| `Enter` | открыть выбранную ссылку |
| `1..N` + `Enter` | перейти по номеру ссылки |
| `Esc` / `←` | назад |
| `PageUp` / `PageDown` | прокрутка статьи |
| `Home` / `End` | начало / конец статьи |
| `/` | поиск |
| `R` | случайная статья |
| `S` | схема (если есть) |
| `T` | хронология (если есть датировка) |
| `P` | техпроцесс (если описан) |
| `W` | HTML-версия статьи в браузере |
| `H` / `F1` | экран справки (закрыть: `Esc`, `H`, `F1`, `Enter`) |
| `Q` | выход |

В статье показываются и исходящие, и входящие связи; у входящих обратное название связи помечено стрелкой `←`.

Команды работают в любой раскладке: на русской клавиатуре те же физические клавиши дают `й`→`Q`, `ы`→`S`, `е`→`T`, `з`→`P`, `ц`→`W`, `к`→`R`, `в`→`D`, `р`→`H`, а точка/запятая открывают поиск. Текст поискового запроса при этом вводится как есть, на любом языке.

### Неинтерактивные команды

```bat
mini-wiki.exe --stats
mini-wiki.exe --version
mini-wiki.exe --schematics
mini-wiki.exe --search "квант"
mini-wiki.exe --find "квантовая запутанность"
mini-wiki.exe --dump "аспирин"
mini-wiki.exe --dump 7069
mini-wiki.exe --export 36745
mini-wiki.exe --embedded --stats
```

`--dump` печатает статью, схему, техпроцесс и хронологию в консоль.
`--search` ищет до 20 статей по началу или подстроке названия.
`--find` ищет по названиям и описаниям (все слова запроса) и показывает фрагмент текста.
`--schematics` печатает список всех схем, сгруппированных по типу.
`--export` сохраняет автономную HTML-страницу в `data/graph_preview.html`.
`--embedded` в автономной сборке принудительно использует встроенную базу.
`--version` (или `-V`) печатает версию приложения.

## Обогащение контента

Скрипт `pipeline/enrich_content.py` исправляет синтетические описания вида «X — категория. Связан со статьями: …», тавтологии и заглушки.

```bat
python pipeline\enrich_content.py --mode report
python pipeline\enrich_content.py --mode fetch --max-id 300000 --delay 0.9
python pipeline\enrich_content.py --mode apply --max-id 300000
```

- `fetch` скачивает интро из русской Википедии в `data/wiki_cache.jsonl.gz` (можно прерывать и продолжать);
- `search` ищет статьи по названию, если точный заголовок не совпал;
- `apply` использует кэш Википедии, а для остальных статей собирает описание из фактов и связей;
- вики-страницы проверяются по типу статьи (фильм/персона/таксон и т.д.), чтобы не подставить одноимённый альбом вместо фильма;
- при поиске по названию имена людей сверяются по токенам, чтобы не взять родственника или однофамильца;
- перед записью создаётся бэкап в `data/backups/`;
- отчёт с примерами изменений — `data/content_report.json`, сводка — `data/content_summary.json`.

Обновить сводку и починить типовые огрехи описаний после `apply`:

```bat
python pipeline\update_content_summary.py
python pipeline\fix_redundant_summaries.py --dry-run
python pipeline\fix_redundant_summaries.py
python pipeline\fix_summary_typewords.py --dry-run
python pipeline\fix_summary_typewords.py
python pipeline\clean_synthetic_tails.py --dry-run
python pipeline\clean_synthetic_tails.py
python pipeline\prepend_missing_name.py --dry-run
python pipeline\prepend_missing_name.py
python pipeline\repack_data.py
python pipeline\enrich_short_from_facts.py --dry-run
python pipeline\enrich_short_from_facts.py
python pipeline\fix_unbalanced_parens.py --dry-run
python pipeline\fix_unbalanced_parens.py
python pipeline\fix_english_categories.py --dry-run
python pipeline\fix_english_categories.py
```

Для статей без русской вики-статьи описания собираются из Викиданных (профессия, тип, годы, гражданство):

```bat
python pipeline\enrich_wikidata_fallback.py --dry-run
python pipeline\enrich_wikidata_fallback.py --apply
python pipeline\enrich_wikidata_fallback.py --cyr --apply
python pipeline\enrich_wikidata_fallback.py --english --apply
python pipeline\enrich_wikidata_fallback.py --synthetic --apply
python pipeline\enrich_wikidata_fallback.py --templates --apply
```

Скрипт сверяет тип и год рождения/выхода с локальными фактами и пропускает неоднозначные совпадения.

Второй безопасный этап для оставшихся шаблонных описаний («объект базы знаний» и т.п.):

```bat
python pipeline\fix_templates_stage2.py --dry-run
python pipeline\fix_templates_stage2.py --apply
```

Очистка механических хвостов-списков связей («Ассоциирован со следующими статьями энциклопедии: …»):

```bat
python pipeline\strip_link_tails.py --dry-run --min-head 40
python pipeline\strip_link_tails.py --apply --min-head 40
```

## Ручная проработка

Ручные правки важных статей хранятся в `data/manual_overrides.json`: для каждой записи проверяются `id` и точное имя, затем заменяются категория и/или описание. Применение:

```bat
python pipeline\apply_manual_overrides.py --dry-run
python pipeline\apply_manual_overrides.py
```

Сейчас в файле 485 вычитанных вручную статей (государства, профессии, жанры, энциклопедии, научные и исторические понятия).

Категории можно аккуратно чинить по первому предложению описания:

```bat
python pipeline\fix_categories_from_summary.py --dry-run
python pipeline\fix_categories_from_summary.py
```

Тексты Википедии распространяются по лицензии CC BY-SA; при публикации базы сохраняйте атрибуцию.

## Схемы на vector DSL

Схемы хранятся компактно: DSL в поле `vector_dsl` (обычно 0,3–0,6 КБ), а из него компилируются ANSI-арт для терминала и SVG для веба.

```bat
python pipeline\add_schematic_batch.py --dry-run
python pipeline\add_schematic_batch.py
python pipeline\add_schematic_batch2.py
python pipeline\add_schematic_batch3.py
python pipeline\add_schematic_batch4.py
python pipeline\add_schematic_batch5.py
python pipeline\add_schematic_batch6.py
python pipeline\add_schematic_batch7.py
python pipeline\add_schematic_batch8.py
python pipeline\add_schematic_batch9.py
python pipeline\add_schematic_batch10.py
python pipeline\add_schematic_batch11.py
python pipeline\add_schematic_batch12.py
python pipeline\add_schematic_batch13.py
python pipeline\add_schematic_batch14.py
python pipeline\add_schematic_batch15.py
python pipeline\add_schematic_batch16.py
python pipeline\add_schematic_batch17.py
python pipeline\add_schematic_batch18.py
python pipeline\add_schematic_batch19.py
python pipeline\add_schematic_batch20.py
python pipeline\add_schematic_batch21.py
python pipeline\add_schematic_batch22.py
python pipeline\add_schematic_batch23.py
python pipeline\add_schematic_batch24.py
python pipeline\add_schematic_batch25.py
python pipeline\add_schematic_batch26.py
python pipeline\add_schematic_batch27.py
python pipeline\recompile_schematics.py
```

Пересобрать каталог, галерею и сводку одной командой:

```bat
python pipeline\rebuild_catalog.py
```

`recompile_schematics.py` пересобирает ANSI-арт и SVG из DSL, например после правки движка или экранирования XML.

Каталог всех схем с DSL и типами — в `SCHEMATICS.md`.

Визуальная галерея всех схем:

```bat
python gui\schematic_gallery.py --open
```

Открывается `data/schematic_gallery.html` — офлайн-страница со всеми 286 схемами, текстовым фильтром, выбором группы и раскрывающимся DSL.

Покрытие: анатомия и биология, химия и молекулы, физика и оптика, математика и алгоритмы, геология и астрономия, энергетика, транспорт, архитектура, фортификация, оружие, сети, базы данных, ОС, экономика, право, музыка и спорт.

## Python CLI и MCP

```bat
pip install -r requirements.txt
python cli.py
python cli.py "битва при каннах"
python mcp_server.py
```

Python-версия дополнительно умеет интерактивные многофазные схемы, статистику, калибровки и дозагрузку статей из Wikidata. Конфигурация MCP — в `mcp_config_example.json`.

MCP-инструменты: `search`, `search_text`, `get_entity`, `get_relations`, `get_timeline`, `get_schematic`, `list_schematics`, `get_stats`. `search_text` ищет по описаниям, `list_schematics` — по статье, заголовку или типу.

## Сборка

Обычная сборка (читает внешний `data/`):

```bat
cd src-rs
cargo build --release
copy /Y target\release\mini-wiki.exe ..\mini-wiki.exe
cargo test
```

Автономная сборка со встроенной базой:

```bat
python pipeline\build_standalone.py
```

Получается `mini-wiki-standalone.exe` (~33 МБ): работает без каталога `data/`, при наличии внешней `data/` по умолчанию читает её, а `--embedded` заставляет использовать встроенную копию. После изменения данных автономный exe нужно пересобрать.

Проверка целостности данных и схем:

```bat
python pipeline\health_check.py
```
