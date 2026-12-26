[English](README.md) | [Русский](README.ru.md)

# godot4-ai-toolkit

Единый DSH-пакет, объединяющий три пакета и добавляющий мастер-раннер готовности (TASK-057):

- **godot4-ai-toolkit** - статический аудит и автосборка (`tools/dsh_mcp_godot.py`, `tools/post_write_guard.py`, `tools/dsh_mcp_blender.py`).
- **godot-scene-and-ui-guard** - UI-вёрстка / ввод / сигналы / жизненный цикл / живые пути ресурсов / линтинг `.tscn`/.tres (`tools/godot_ui_and_flow_audit.py`).
- **dsh-orchestrator-pilot** - защита бюджета и пинг маршрутов, проверка write_paths роли, синхронизация реестра, вердикт по `[WARN_DEAD_FEATURE]` (`tools/dsh_workflow_pilot.py`).
- **godot-readiness-runner (новый, TASK-057)** - `tools/godot_readiness_runner.py --project GAME`: 4 стадии (.gd пре-компилятор, аудит .tscn/.tres, свежий игровой лог без SCRIPT ERROR после последнего [BOOT], свежий отчёт дыма) -> PASS/WARN/FAIL -> балл 0-100/100 (цель >= 95).

Пакет инвариантен к проекту: все пути относительные (cwd/`$PLUGIN_ROOT`), читает скрипты/сцены/ресурсы/логи и не правит игру (пишут только post_write_guard по явному .gd, --fix-load-steps по .tscn/.tres, --lesson, и чтение логов раннером).

## Модули (один SKILL.md)

| # | Модуль | Драйвер | Покрытие |
|---|---|---|---|
| 1 | godot-static-guard | `tools/dsh_mcp_godot.py` | 15 правил + 5 TASK-057 (DEDENT_TO_ZERO: строка кода на колонке 0 внутри тела func/for/if; FOREIGN_SYNTAX: `nil` (нужно `null`), `cosf()`/`sinf()`/`fabs()` (нужно `cos()`/`sin()`/`absf()`); FOR_VAR_SHADOW: повторный `var x` внутри `for x in ...`; STATIC_ON_PRELOAD: `OwnClassName.new()` в файле с `class_name` и `Const.has_method()` на preload-константе GDScript-класса; SCENETREE_PROCESS_BOOL: скрипты `extends SceneTree` обязаны объявлять `_process(...) -> bool`); `--audit`/`--bugs`/`--search`/`--fix`/`--lesson`/`--fix-load-steps`/`--engine-parse`/`--selftest`/`--mcp`; MCP godot-dsh-tools (stdio JSON-RPC 2.0). |
| 2 | godot-ui-layout-guard | `tools/godot_ui_and_flow_audit.py` | 4.1-4.5: живые пути ресурсов, UI-вёрстка Control/PanelContainer/ColorRect/ProgressBar/CanvasLayer, add_child в `_ready`, пауз-клавиши `_unhandled_input`, дубликаты `_on_*`, два оператора на строке, тело блока на нулевом отступе. |
| 3 | orchestrator-budget-guardrails | `tools/dsh_workflow_pilot.py` | 4.6-4.10: пинг маршрутов + отчёт бюджета, write_paths роли vs write_paths задачи до старта, BLOCKED->READY в реестре, вердикт probe/real по `[WARN_DEAD_FEATURE]`. |
| 4 | godot-readiness-runner | `tools/godot_readiness_runner.py` | 4 стадии -> веса 40/25/20/15 -> балл; выход 0 при >= 95 иначе 1. |

## Установка за минуту

1. Страница Plugins в DeepSeek Harness (боковая панель, плагины профиля) -> + Add plugin -> выбрать `.dsh/plugins/godot4-ai-toolkit` (или скопировать папку в `<проект>/.dsh/plugins/godot4-ai-toolkit`).
2. Команды - `commands/*.md`, скиллы - `skills/*/SKILL.md`; MCP-серверы объявлены в `plugin.json` (`mcpServers`, пути `${PLUGIN_ROOT}`).

## Быстрый старт (из корня проекта-потребителя)

```bash
python3 .dsh/plugins/godot4-ai-toolkit/tools/dsh_mcp_godot.py --audit GAME
python3 .dsh/plugins/godot4-ai-toolkit/tools/post_write_guard.py GAME/scripts/ui/x.gd
python3 .dsh/plugins/godot4-ai-toolkit/tools/godot_readiness_runner.py --project GAME
python3 .dsh/plugins/godot4-ai-toolkit/tools/dsh_mcp_godot.py --bugs
```

## Балл готовности (TASK-057)

Веса: 1. пре-компилятор .gd 40, 2. аудит .tscn/.tres 25, 3. игровой лог (нет SCRIPT ERROR после последнего [BOOT], `LOGS/latest_runtime.log` или `06_PRODUCTION/orchestrator/logs/game_runtime.log`) 20, 4. отчёт дыма (`LOGS/latest_smoke_report.txt` не пуст + OK) 15. PASS = полный вес, WARN = половина, FAIL = 0. Порог приёмки >= 95/100 (наблюдение: GAME 100/100).

## Ограничения

- Не трогает `.env`, `00_PROJECT_MANAGEMENT/`, `08_AI_ORCHESTRATION/` (вне write_paths пакета).
- Godot headless в песочнице недоступен (TASK-022) - движковый парсер пропускается, гейт = `--audit` (один путь за вызов) + `post_write_guard.py` (ровно один .gd в argv[1]) + сканер колонки 0.
- Логи: сканируется только сессия после последнего `[BOOT]`.
