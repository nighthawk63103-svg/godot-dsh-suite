---
name: godot-runtime-debugger
description: Разбор свежих багов последней сессии из 06_PRODUCTION/orchestrator/logs/game_runtime.log (и last_godot_run.log) через ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --bugs (только ERROR, SCRIPT ERROR, [WARN_DEAD_FEATURE] после последнего [BOOT]) и их устранение: правка .gd в write_paths пакета, пост-хук post_write_guard.py, повторный --audit, запись урока в ${PLUGIN_ROOT}/knowledge/04_LESSONS_LEARNED.md.
---

# godot-runtime-debugger — разбор свежих багов последней сессии

Инструмент: `python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --bugs`
(пакет `${PLUGIN_ROOT}/tools/`, stdio MCP `godot-dsh-tools`, инструмент `read_latest_game_bugs`).

## Когда применять

- После запуска игры / headless-прогона с новыми логами.
- По слэш-команде `/fix-log`.
- После автономного прогона оркестратора, если в `game_runtime.log` появились ERROR/SCRIPT ERROR.

## Порядок

1. Прочитать баги последней сессии:
   `python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --bugs`.
   Источники: `06_PRODUCTION/orchestrator/logs/game_runtime.log`,
   `06_PRODUCTION/orchestrator/logs/last_godot_run.log` (может отсутствовать — норма).
   Рассматриваются только строки после последнего `[BOOT]`; только `ERROR`, `SCRIPT ERROR`,
   `[WARN_DEAD_FEATURE]`.
2. Классифицировать:
   - реальный баг (нет фактического эффекта в логе, повторяется, ломает механику) → править;
   - транзитивный probe-артефакт 1500 мс окна (`[WARN_DEAD_FEATURE]`, но в окне 1500 мс есть
     фактический эффект: `[EVENT:TAVERN]`, `[EVENT:STAIRS]`, `[MENU_AUDIT]` и т.п.) →
     код не править, зафиксировать в уроке как не требующий правки.
3. Править `.gd` строго в write_paths пакета (`GAME/scripts/**`, `GAME/scenes/**`).
4. После программной правки прогнать пост-хук:
   `python3 ${PLUGIN_ROOT}/tools/post_write_guard.py <изменённый .gd>`
   (ведущие 4 пробела → таб, `var x :=` вне const → `var x =`, затем аудит файла).
5. Повторить `--audit` на изменённых файлах до 0 находок.
6. Дописать урок:
   `python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --lesson "текст"`
   → `${PLUGIN_ROOT}/knowledge/04_LESSONS_LEARNED.md`.

## Известные классы (сверяться с 04_LESSONS_LEARNED.md перед правкой)

- Сигналы с разным числом аргументов → лямбда `func(_src: Variant = null)`.
- Разблокировка прогресса только по подтверждённому состоянию (Patience/HP <= 0 / is_case_closed).
- Esc/Space в `_unhandled_input` корня + ленивое создание слоя + явный метод; probe помечает WARN_DEAD_FEATURE при отсутствии эффекта за 1500 мс.
- Закрытые враги исключаются из выбора цели (видимость/состояние/статы) + визуальный уход (modulate + hide-таймер, реестр `_closed_enemy_names` первым фильтром).

## Ограничения

- Не трогать `.env`, `00_PROJECT_MANAGEMENT/`, `08_AI_ORCHESTRATION/`.
- Чтение логов ограничено последней сессией после последнего `[BOOT]`.
- `.gd`-правки только через пост-хук, затем повторный аудит.