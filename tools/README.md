# Пакет расширений DSH — dsh_tools (в составе плагина godot-dsh-suite)

Локальный инструментарий DeepSeek Harness для Godot 4.8. Поставляется внутри плагина
`${PLUGIN_ROOT}/tools/`; исполняется относительно корня потребляющего проекта
(`DSH_PROJECT_ROOT` или авто-поиск каталога `GAME/`).


Локальный инструментарий DeepSeek Harness для проекта «Ваш проект Godot 4».
Копируется в ${PLUGIN_ROOT}/tools/ каждого нового игрового проекта
(05_DEVELOPMENT_BLUEPRINT.md, п.3; 03_ORCHESTRATOR_AND_HARNESS.md п.6-7).

## Состав

| Файл | Назначение |
|---|---|
| dsh_mcp_godot.py | Локальный MCP-сервер (stdio JSON-RPC 2.0) + CLI: --audit / --bugs / --search / --fix / --lesson / --selftest / --mcp |
| post_write_guard.py | Пост-хук авто-исправления .gd: ведущие 4 пробела -> таб, var x := вне const -> var x =, затем аудит файла |
| dsh_mcp_blender.py | Мост DSH <-> Blender: --check наличия Blender, --scaffold <slug> заготовка генератора, --script <gen.py> --out <name.glb> сборка в GAME/assets/models/ |
| __init__.py | Пакетный маркер и описание переноса |

## Быстрый старт

```bash
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --audit          # аудит GAME/**/*.gd + **/*.tscn
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --bugs           # свежие ERROR/SCRIPT ERROR/[WARN_DEAD_FEATURE] после последнего [BOOT]
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --search "пауза" # поиск 02_WORLD_DESIGN/ + KNOWLEDGE_BASE/
python3 ${PLUGIN_ROOT}/tools/post_write_guard.py GAME/scripts/ui/tactical_hud.gd   # пост-хук после правки
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_blender.py --scaffold barrel && python3 ${PLUGIN_ROOT}/tools/dsh_mcp_blender.py --script GAME/assets/models/barrel_gen.py --out barrel.glb
```

## Правила аудита (десятка проверок, ~0.1 c на GAME/)

1. var x := из нетипизированного Variant (INFERRED_DECLARATION Godot 4.8) -> var x = / var x: Type =
2. Устаревшие API: has_tree(), billboard_mode, initial_speed_min/max, initial_scale_min/max (01_GODOT4_PITFALLS п.7)
3. Дубликаты class_name в нескольких файлах (глобальная регистрация)
4. Ведущие группы из 4+ пробелов вместо табуляции
5. Смешанные отступы (табы + пробелы)
6. Баланс скобок () [] {} вне строк и комментариев
7. load_steps в .tscn != 1 + ext_resource + sub_resource; отсутствие load_steps

## Слэш-команды (в AGENTS.md / HARNESS.md)

/fix-log -> --bugs -> исправления -> post_write_guard.py -> --audit -> --lesson в 04_LESSONS_LEARNED.md
/audit-game -> --audit (+ сверка GAME/resources/enemies/*.tres и GAME/resources/bylichki/*.tres)
/next-task -> READY-задача из 00_PROJECT_MANAGEMENT/TASK_REGISTRY.md в её write_paths -> --audit -> статус
/make-3d <описание> -> --scaffold -> геометрия -> --script/--out -> .glb в GAME/assets/models/

## Ограничения

- Не трогает .env, 00_PROJECT_MANAGEMENT/, 08_AI_ORCHESTRATION/ (вне write_paths пакета).
- Чтение логов ограничено последней сессией после последнего [BOOT]; last_godot_run.log может отсутствовать (это норма).
- --fix/пост-хук пишет только в .gd файлы проекта.
