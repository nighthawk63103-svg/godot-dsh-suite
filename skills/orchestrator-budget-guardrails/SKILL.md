---
name: orchestrator-budget-guardrails
description: 4.6 защита бюджета и маршрутов оркестратора через ${PLUGIN_ROOT}/tools/dsh_workflow_pilot.py: --ping (пинг настроенных LLM-эндпоинтов из routing_config.json/.env коротким таймаутом 5-8 c до старта задачи, ключи API не выводятся - только факт наличия переменной по имени) и --budget-report (разбор api_usage.jsonl: общий расход и отдельно потери на невалидный JSON, HTTP 402 и таймауты; рекомендуемый безопасный cap попыток на задачу).
---
# orchestrator-budget-guardrails — бюджет и пинг маршрутов (п.4.6)
Инструмент: python3 ${PLUGIN_ROOT}/tools/dsh_workflow_pilot.py (пакет ${PLUGIN_ROOT}/tools/, относительно корня проекта: --project-root или cwd).
Когда: до старта задачи с платным маршрутом (живы ли эндпоинты из routing_config.json/.env, прежде чем жечь бюджет на таймауты); при разборе перерасхода; по /pilot-check.
Что делает: --ping — по каждому провайдеру/модели из routing_config.json GET base_url/auth_url с таймаутом (по умолч. 6.5с, диапазон 5-8с) до авторизации; вывод ok, host (без пути/ключей), latency_ms, http_status, error-класс; credentials_env_set — только булев факт наличия переменной окружения, значение не читается и не выводится. --budget-report — разбор api_usage.jsonl: общий расход + отдельно потери (невалидный JSON, HTTP 402, таймауты) + рекомендуемый безопасный cap попыток на задачу.
Урок: прямой платный DeepSeek API отключён — весь пайплайн на единственной бесплатной модели GigaChat-4-708B-A41 через Cloud.ru (0 RUB); окно 4.6 не даёт сжечь бюджет на мёртвый маршрут.
