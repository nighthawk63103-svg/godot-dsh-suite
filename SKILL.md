# godot4-ai-toolkit (единый SKILL, 4 модуля)

Единый скилл DSH-пакета godot4-ai-toolkit: статический аудит Godot 4.8 + пост-хук .gd + аудит UI/сцен + пилот оркестратора + мастер-раннер готовности. Применяется к задачам правки .gd/.tscn/.tres, аудита GAME/, проверки свежих логов/дыма и сборки .glb.

## Модули

1. **godot-static-guard** (tools/dsh_mcp_godot.py, CLI + stdio MCP `godot-dsh-tools`). 15 базовых правил + 5 TASK-057: DEDENT_TO_ZERO (строка кода на колонке 0 внутри тела func/for/if - исключая extends/const/var/func/@onready/class_name/signal/enum/static), FOREIGN_SYNTAX (`nil` -> `null`; `cosf()`/`sinf()`/`fabs()` -> `cos()`/`sin()`/`absf()`), FOR_VAR_SHADOW (повторный `var x` внутри `for x in ...`), STATIC_ON_PRELOAD (`OwnClassName.new()` внутри файла с class_name OwnClassName; `Const.has_method()` на preload-константе GDScript-класса -> экземпляр `preload(...).new()`), SCENETREE_PROCESS_BOOL (в `extends SceneTree` метод `_process` обязан быть `-> bool`). Аудит: `--audit <путь>` (один путь за вызов); фикс: `--fix <f.gd>`; уроки: `--lesson`; `--bugs` (после последнего [BOOT]); `--fix-load-steps`.
2. **godot-ui-layout-guard** (tools/godot_ui_and_flow_audit.py, MCP `godot-scene-ui-audit`): 4.1 живые пути ресурсов (RES_PATH_MISSING), 4.1 UI-вёрстка, 4.2-4.3 ввод/сигналы/жизненный цикл, 4.5 структурный линтинг (два оператора на строке, тело на колонке 0 внутри func).
3. **orchestrator-budget-guardrails** (tools/dsh_workflow_pilot.py, MCP `dsh-workflow-pilot`): 4.6 пинг маршрутов + бюджет, 4.8 проверка write_paths роли до старта задачи, 4.9 BLOCKED->READY в реестре, 4.10 вердикт probe/real по [WARN_DEAD_FEATURE].
4. **godot-readiness-runner** (tools/godot_readiness_runner.py): `--project GAME` -> последовательно (1) пре-компилятор .gd, (2) аудит .tscn/.tres, (3) свежий лог без SCRIPT ERROR после последнего [BOOT] (LOGS/latest_runtime.log, фолбэк 06_PRODUCTION/orchestrator/logs/game_runtime.log), (4) свежий LOGS/latest_smoke_report.txt -> таблица PASS/WARN/FAIL и балл 0-100/100 (веса 40/25/20/15; PASS=вес, WARN=половина, FAIL=0; выход 0 при >= 95).

## Протокол правки .gd (строго)

- После любой правки .gd: post_write_guard.py <файл> (ровно один .gd в argv[1]) -> `--audit <файл>` до 0 находок; не гонять аудит всего GAME при точечной правке.
- После программной замены .get( проверять `(?<!\w)(\w+)\(\1\.get\(` -> 0.
- После вставки строки в тело func: grep -n '^[a-z]' внутри func (колонка 0 только extends/const/var/func/@onready/class_name/signal/enum/static) + окно ошибки offset=max(1,line-40) limit~81; Godot headless в песочнице недоступен (TASK-022).
- 5 новых правил TASK-057 гоняются одним аудитом (не отдельными прогонами); не дублировать run_code и bash/grep для одной проверки (максимум 2 проверочных вызова после правки).
- Урок: 1-3 строки в 04_LESSONS_LEARNED.md §6 (+ идентичное зеркало 03_TECHNICAL_ARCHITECTURE/KNOWLEDGE_BASE/04_LESSONS_LEARNED.md), без повествования.

## Ограничения

- Не трогать .env, 00_PROJECT_MANAGEMENT/, 08_AI_ORCHESTRATION/ (вне write_paths пакета).
- Логи: только последняя сессия после последнего [BOOT]; [WARN_DEAD_FEATURE] рядом с [MENU_AUDIT]/[EVENT]/[OK] в окне 1500 мс - probe-артефакт, код не править.
- .dsh/plugins/godot4-ai-toolkit - копия пакета (канон правил - 06_PRODUCTION/dsh_tools/dsh_mcp_godot.py; правки пакета - в обе инсталляции одной записью).
