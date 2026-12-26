---
name: runtime-probe-classifier
description: 4.10 автовердикт по [WARN_DEAD_FEATURE] через ${PLUGIN_ROOT}/tools/dsh_workflow_pilot.py --classify-log [PATH]: разбор последней сессии после [BOOT] в game_runtime.log, окно +/-1500 мс вокруг каждого [WARN_DEAD_FEATURE] - PROBE_ARTIFACT, если в окне зафиксирован реальный [EVENT...]/[MENU_AUDIT]/[OK], иначе REAL_BUG.
---
# runtime-probe-classifier — автовердикт по [WARN_DEAD_FEATURE] (п.4.10)
Инструмент: python3 ${PLUGIN_ROOT}/tools/dsh_workflow_pilot.py --classify-log [PATH] (по умолчанию 06_PRODUCTION/orchestrator/logs/game_runtime.log, --runtime-log для другого пути, --project-root для другого корня).
Когда: после сессии с 59 предупреждениями (ручная классификация в уроках 20:06/20:14 закрывала только глазами — автовердикт отделяет шум от бага); после правок классов «нажатие без эффекта» (TASK-033/038/039/042); по /pilot-check.
Что делает: берёт только строки после последнего [BOOT] (after_last_boot_only=true); для каждого [WARN_DEAD_FEATURE] с меткой времени сканирует [EVENT...]/[MENU_AUDIT]/[OK] в окне +/-1500 мс (window_ms 1500): PROBE_ARTIFACT — в окне был реальный эффект (урон HP/Patience, смена паузы/яруса, меню-аудит, явный [OK]) → «код не трогать, урок»; REAL_BUG — эффекта в окне не было → править.
Связка: [WARN_DEAD_FEATURE] без эффекта в окне 1500мс — единственный критерий реального бага (урок 20:06/20:14: 5-7 предупреждений оказались probe-артефактами).
