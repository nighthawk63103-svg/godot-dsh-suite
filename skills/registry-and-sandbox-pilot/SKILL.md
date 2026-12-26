---
name: registry-and-sandbox-pilot
description: 4.8-4.9 сверка write_paths роли до запуска задачи и синхронизация реестра задач через ${PLUGIN_ROOT}/tools/dsh_workflow_pilot.py: --check-paths <TASK_ID> (сверка файлов из «Входных данных»/«Цели» задачи с write_paths роли из permissions.json, предупреждение о рисках отказа песочницы до запуска) и --sync-registry (BLOCKED -> READY при всех COMPLETED-зависимостях, атомарно: строка «Статус», строка сводной таблицы, frontmatter changelog + version bump).
---
# registry-and-sandbox-pilot — сверка путей и синхронизация реестра (п.4.8-4.9)
Инструмент: python3 ${PLUGIN_ROOT}/tools/dsh_workflow_pilot.py (пакет ${PLUGIN_ROOT}/tools/).
Когда: перед назначением задачи (--check-paths TASK-ID — по урокам TASK-021/023/032 входные/целевые файлы вне write_paths роли уводили задачу в PARTIAL/ручной режим, сверка ДО запуска); когда реестр разошёлся со снимком оркестратора (4.9: реестры v2.14 против step_out.txt); по /pilot-check.
Что делает: --check-paths TASK-ID — парсит секцию задачи из TASK_REGISTRY.md (роль, «Входные данные», «Разрешённая область изменений (write_paths)», «Цель»), сверяет каждый файл с write_paths роли из permissions.json и с protected_paths; риски: protected_path (запись запрещена регламентом: 00_PROJECT_MANAGEMENT/08_AI_ORCHESTRATION/.env) и not_in_write_paths (файл вне write_paths — отказ песочницы до запуска). --sync-registry — BLOCKED→READY при всех COMPLETED-зависимостях, атомарно: строка «Статус», строка сводной таблицы, frontmatter changelog + version bump.
Ограничения: не трогать .env, 00_PROJECT_MANAGEMENT/, 08_AI_ORCHESTRATION/ (вне write_paths пакета дш-инструментов).
