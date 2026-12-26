# /pilot-check - прогон пилота рабочего процесса (4.6-4.10)

Прогнать пакет ${PLUGIN_ROOT}/tools/ в четыре шага: пинг маршрутов, синхронизация реестра,
отчёт по бюджету и классификация лога:

```bash
python3 ${PLUGIN_ROOT}/tools/dsh_workflow_pilot.py --ping
python3 ${PLUGIN_ROOT}/tools/dsh_workflow_pilot.py --sync-registry
python3 ${PLUGIN_ROOT}/tools/dsh_workflow_pilot.py --budget-report
python3 ${PLUGIN_ROOT}/tools/dsh_workflow_pilot.py --classify-log
```

Порядок и что смотреть (правила 4.6-4.10 ретроспективы):

1. --ping (4.6): доступность LLM-эндпоинтов из routing_config.json/.env коротким таймаутом
   (5-8 c) до старта задачи. Ключи API не выводятся. Эндпоинт с ok:false - не стартовать на нём.
2. --sync-registry (4.9): BLOCKED-задачи с полностью COMPLETED-зависимостями -> READY (строка
   «Статус», строка сводной таблицы, frontmatter changelog + version bump), атомарная запись.
3. --budget-report (4.6): total_spend_rub и отдельно потери (невалидный JSON, HTTP 402,
   таймауты) + рекомендуемый cap попыток; советы про первый 402 и ранний останов по streak.
4. --classify-log (4.10): [WARN_DEAD_FEATURE] последней сессии после [BOOT] -> PROBE_ARTIFACT
   (в окне +/-1500 мс был [EVENT...]/[MENU_AUDIT]/[OK]) или REAL_BUG (эффекта не было).

Самопроверка пакета: python3 ${PLUGIN_ROOT}/tools/dsh_workflow_pilot.py --selftest

Ограничения: не трогать .env, 00_PROJECT_MANAGEMENT/ и 08_AI_ORCHESTRATION/ (вне области
пакета); правка кода по вердикту 4.10 - пост-хуки проекта, пакет только читает. Пакет не знает
конкретного проекта: пути относительные (${PLUGIN_ROOT} / --project-root).
