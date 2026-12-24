# godot-dsh-suite — плагин DeepSeek Harness для Godot 4.8

Отдельный самостоятельный репозиторий плагина DSH (не зависит от папки игры
`<PROJECT_ROOT>`). Содержит инструментарий аудита/авто-фикса кода и сцен
Godot 4.8, мост сборки `.glb` через Blender, три скилла, четыре слэш-команды и эталонные
справочники по Godot 4.8 из базы знаний проекта.

## Состав

| Путь | Что это |
|---|---|
| `plugin.json` | Манифест плагина (имя, версия, скиллы, слэш-команды, MCP-сервер). Все пути относительные — `${PLUGIN_ROOT}` указывает на каталог установленного плагина. |
| `.dsh-plugin/index.json` | Самодокументированный индекс плагина (метаданные для маркетплейс-витрины DSH). Для локальной установки не обязателен — DSH читает `plugin.json`. |
| `tools/dsh_mcp_godot.py` | Локальный MCP-сервер (stdio JSON-RPC 2.0) + CLI: `--audit / --bugs / --search / --fix / --lesson / --fix-load-steps / --selftest / --mcp`. |
| `tools/post_write_guard.py` | Пост-хук авто-исправления `.gd`: ведущие 4 пробела → таб, `var x :=` вне const → `var x =`, затем аудит файла. |
| `tools/dsh_mcp_blender.py` | Мост DSH ↔ Blender: `--check` (наличие Blender), `--scaffold <slug>` (заготовка генератора в `GAME/assets/models/<slug>_gen.py`), `--script <gen.py> --out <name>.glb`. |
| `tools/__init__.py`, `tools/README.md` | Пакетный маркер и краткая справка. |
| `commands/audit-game.md` … `make-3d.md` | Слэш-команды `/audit-game`, `/fix-log`, `/next-task`, `/make-3d`. |
| `skills/*/SKILL.md` | Скиллы `godot-static-guard`, `godot-runtime-debugger`, `blender-3d-generator`. |
| `knowledge/*.md` | Эталонные справочники Godot 4.8 из `03_TECHNICAL_ARCHITECTURE/KNOWLEDGE_BASE/` (01_GODOT4_PITFALLS, 02_GAME_SYSTEMS_API, 03_ORCHESTRATOR_AND_HARNESS, 04_LESSONS_LEARNED, 05_DEVELOPMENT_BLUEPRINT). |

## Возможности

1. **Статический аудит Godot 4.8** (10 правил, ~0.1 c на `GAME/`):
   `var x :=` из нетипизированного Variant (INFERRED_DECLARATION); устаревший API
   (`has_tree()`, `billboard_mode`, `initial_speed_min/max`, `initial_scale_min/max`);
   дубликаты `class_name`; ведущие 4+ пробела вместо табов; смешанные отступы; баланс скобок
   `() [] {}` вне строк и комментариев; `load_steps` в `.tscn`/`.tres` = `1 + ext_resource + sub_resource`.
2. **Сверка ресурсов** боссов `GAME/resources/enemies/*.tres` и байки `GAME/resources/bylichki/*.tres`
   (файлы существуют, `load_steps` корректен).
3. **Авто-фикс `load_steps`** (`--fix-load-steps [PATH]`) и пост-хук `post_write_guard.py`.
4. **Разбор свежих багов** последней сессии из `game_runtime.log` / `last_godot_run.log`
   (только ERROR / SCRIPT ERROR / [WARN_DEAD_FEATURE] после последнего [BOOT]).
5. **Поиск по лору и базе знаний** (`--search "запрос"`).
6. **Сборка `.glb`** через Blender (без Blender печатает инструкцию по установке).
7. **MCP-режим**: stdio JSON-RPC 2.0, инструменты `godot_static_audit`, `read_latest_game_bugs`, `search_lore_and_kb`.

## Слэш-команды

| Команда | Действие |
|---|---|
| `/audit-game` | Целостность проекта: `python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --audit` (по умолчанию `GAME`, или `--audit <PATH>`). |
| `/fix-log` | Разобрать свежие баги последней сессии: `--bugs` → исправить → `post_write_guard.py` → повторный `--audit` → урок в `04_LESSONS_LEARNED.md`. |
| `/next-task` | Взять следующую READY-задачу из `00_PROJECT_MANAGEMENT/TASK_REGISTRY.md`, выполнить строго в её `write_paths`, прогнать `--audit`, обновить статус. |
| `/make-3d <описание>` | `--scaffold <slug>` → дописать геометрию → `--script … --out ….glb` в `GAME/assets/models/`. |

## Установка через «+ Добавить плагин» в DeepSeek Harness

1. Откройте боковую панель **Plugins** (страница плагинов профиля).
2. Нажмите **«+ Добавить плагин»**.
3. В поле «пакет или адрес» введите путь к локальному каталогу плагина:
   `~/godot-dsh-suite`
   (формат: локальный каталог; DSH копирует его в `~/.dsh/profiles/<профиль>/plugins/godot-dsh-suite/`).
4. Подтвердите установку. DSH читает корневой `plugin.json`:
   - `skills` → регистрирует скиллы из `skills/<имя>/SKILL.md`;
   - `commands` → регистрирует слэш-команды из `commands/<имя>.md`;
   - `mcpServers.godot-dsh-tools` → поднимает stdio MCP-сервер
   `python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --mcp`.
5. Проверьте, что на странице плагина появились скиллы (`godot-static-guard`,
   `godot-runtime-debugger`, `blender-3d-generator`) и команды (`audit-game`, `fix-log`,
   `next-task`, `make-3d`).

Замечания по совместимости манифеста:
- формат точно повторяет установленный плагин-образец `~/.dsh/profiles/desktop/plugins/godot-dsh-suite/plugin.json` (ключи `name`, `version`, `description`, `skills`, `commands`, `mcpServers`);
- пути в `mcpServers` относительные (`${PLUGIN_ROOT}`), чтобы плагин работал в любом проекте после копирования в `plugins/<имя>/`;
- `.dsh-plugin/index.json` — самодокументированный индекс для витрины/маркетплейса; для локальной установки каталога DSH его не требует (рабочий установленный образец его не содержит).

## Примеры использования

```bash
# 1. Аудит всего проекта (корень проекта = каталог с GAME/)
cd <PROJECT_ROOT>
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --audit
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --audit GAME/scenes

# 2. Авто-фикс load_steps и пост-хук после программной правки .gd
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --fix-load-steps GAME/scenes/room.tscn
python3 ${PLUGIN_ROOT}/tools/post_write_guard.py GAME/scripts/ui/tactical_hud.gd

# 3. Свежие баги последней сессии + урок в базе знаний
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --bugs
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --lesson "сигналы с разным числом аргументов -> лямбда func(_src: Variant = null)"

# 4. Поиск по лору и базе знаний
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --search "пауза"

# 5. Blender: проверка, заготовка, сборка .glb
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_blender.py --check
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_blender.py --scaffold barrel
# дописать геометрию в GAME/assets/models/barrel_gen.py
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_blender.py --script GAME/assets/models/barrel_gen.py --out barrel.glb

# 6. MCP-режим (stdio JSON-RPC 2.0) — DSH поднимает его из plugin.json сам:
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --mcp
```

Путь к корню потребляющего проекта инструменты определяют так:
`DSH_PROJECT_ROOT` → поиск каталога с `GAME/` вверх от CWD → `.`. Проектные пути
(`GAME/`, `00_PROJECT_MANAGEMENT/`, `06_PRODUCTION/orchestrator/logs/`) — это раскладка
потребляющего проекта, а не плагина.

## Ограничения

- Не трогает `.env`, `00_PROJECT_MANAGEMENT/`, `08_AI_ORCHESTRATION/` (вне write_paths пакета).
- Чтение логов ограничено последней сессией после последнего `[BOOT]`; `last_godot_run.log` может отсутствовать (это норма).
- `--fix` / пост-хук пишут только в `.gd`-файлы проекта.
- `--scaffold` не перезаписывает существующий генератор; мост пишет только в `GAME/assets/models/`.

## Структура репозитория

```
godot-dsh-suite/
├── plugin.json                  # манифест (относительные пути)
├── README.md                    # этот файл
├── .dsh-plugin/index.json       # маркетплейс-индекс (не обязателен для локальной установки)
├── commands/                    # /audit-game /fix-log /next-task /make-3d
├── skills/                      # godot-static-guard, godot-runtime-debugger, blender-3d-generator
├── tools/                       # dsh_mcp_godot.py, post_write_guard.py, dsh_mcp_blender.py
└── knowledge/                   # справочники Godot 4.8 (KNOWLEDGE_BASE)
```
