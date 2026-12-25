[English](README.md) | [Русский](README.ru.md)

# godot-dsh-suite

Версия пакета: **1.1.0** (2026-12-25).

Плагин DeepSeek Harness, который проверяет и чинит проекты Godot 4.8.
Он лежит в своей собственной папке и работает в любом проекте: читает и
правит только скрипты, сцены и ресурсы игры, больше ничего не трогает.

## Что он делает

- Проверяет скрипты .gd, сцены .tscn и ресурсы .tres на типичные ошибки
  Godot 4.8: пробелы вместо табов в начале строк, смешанные отступы,
  повторяющиеся class_name, забытый const X = preload(...), старые имена
  API (has_tree(), billboard_mode, initial_speed_min/max,
  initial_scale_min/max), несбалансированные скобки () [] {}, неверный
  load_steps, повторные func с одним именем, неправильные вызовы
  PackedStringArray(...).
- Сверяет ресурсы боссов (GAME/resources/enemies/*.tres) и байки
  (GAME/resources/bylichki/*.tres): файлы на месте, ссылка на скрипт есть,
  секция [resource] на месте, load_steps верный.
- Сам чинит часть проблем: load_steps в сценах и ресурсах, а после правки
  скрипта переводит ведущие 4 пробела в табы и приводит var x := вне
  const к виду var x =.
- Читает последнюю игровую сессию из game_runtime.log /
  last_godot_run.log и показывает только свежие ошибки: ERROR,
  SCRIPT ERROR и [WARN_DEAD_FEATURE] после последнего [BOOT].
- Ищет по лору и базе знаний проекта (--search "запрос").
- Собирает модели .glb через Blender. Если Blender не установлен, вместо
  ошибки печатает, как его поставить.
- Умеет работать как MCP-сервер (stdio JSON-RPC 2.0) - DeepSeek Harness
  запускает его сам из plugin.json.

## Установка за одну минуту

1. Откройте страницу Plugins в DeepSeek Harness (боковая панель, плагины
   профиля).
2. Нажмите + Добавить плагин.
3. В поле "пакет или адрес" введите путь к локальной папке плагина:
   ~/godot-dsh-suite
4. Подтвердите установку. DeepSeek Harness копирует папку в профиль и
   читает plugin.json:
   - skills - три скилла из списка ниже;
   - commands - четыре слэш-команды из списка ниже;
   - mcpServers.godot-dsh-tools - MCP-сервер через stdio
     (python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --mcp).
5. Откройте страницу плагина и проверьте, что появились скиллы
   (godot-static-guard, godot-runtime-debugger, blender-3d-generator)
   и команды (audit-game, fix-log, next-task, make-3d).

Для локальной установки файл .dsh-plugin/index.json не нужен - он только
для витрины/маркетплейса.

## Какие есть команды и скиллы

### Слэш-команды

| Команда | Что делает |
|---|---|
| /audit-game | Проверяет проект: python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --audit (по умолчанию папка GAME, или --audit <путь>). |
| /fix-log | Разбирает свежие баги последней сессии, чинит их, прогоняет пост-хук, снова аудитит и дописывает урок в базу знаний. |
| /next-task | Берёт следующую READY-задачу из 00_PROJECT_MANAGEMENT/TASK_REGISTRY.md, работает строго внутри её write_paths, аудитит изменённые файлы, обновляет статус задачи. |
| /make-3d <описание> | Создаёт заготовку генератора для Blender, вы дописываете геометрию, потом он собирает <name>.glb в GAME/assets/models/. |

### Скиллы

- godot-static-guard - статический аудит и авто-фикс кода и сцен Godot 4.8
  (пробелы вместо табов, var :=, повторяющиеся имена, скобки, load_steps).
- godot-runtime-debugger - работа с логом игрового рантайма и свежими
  багами последней сессии.
- blender-3d-generator - заготовка Blender-скриптов и сборка моделей .glb.

MCP-сервер godot-dsh-tools даёт три инструмента: godot_static_audit,
read_latest_game_bugs, search_lore_and_kb.

## Примеры запуска

```bash
# 1. Аудит всего проекта (корень проекта = папка, в которой лежит GAME/)
cd <PROJECT_ROOT>
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --audit
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --audit GAME/scenes

# 2. Починить load_steps после правки сцены, потом пост-хук для скрипта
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

# 6. MCP-режим (stdio JSON-RPC 2.0) - DeepSeek Harness поднимает его из plugin.json
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --mcp
```

Корень потребляющего проекта плагин находит так: DSH_PROJECT_ROOT, затем
поиск вверх от текущей папки каталога с GAME/, затем текущая папка.

## Ограничения

- Не трогает .env, 00_PROJECT_MANAGEMENT/, 08_AI_ORCHESTRATION/.
- Чтение логов - только последняя сессия после последнего [BOOT];
  last_godot_run.log может отсутствовать - это нормально.
- --fix и пост-хук пишут только в .gd-файлы проекта.
- --scaffold не перезаписывает существующий генератор; мост пишет только
  в GAME/assets/models/.

## Как устроен репозиторий

```
godot-dsh-suite/
|-- plugin.json   # манифест (пути относительные, ${PLUGIN_ROOT})
|-- README.md     # этот файл, английская версия
|-- README.ru.md  # русская версия
|-- LICENSE       # MIT
|-- commands/     # /audit-game /fix-log /next-task /make-3d
|-- skills/       # godot-static-guard, godot-runtime-debugger, blender-3d-generator
|-- tools/        # dsh_mcp_godot.py, post_write_guard.py, dsh_mcp_blender.py
`-- knowledge/    # справочники Godot 4.8 из базы знаний проекта
```
