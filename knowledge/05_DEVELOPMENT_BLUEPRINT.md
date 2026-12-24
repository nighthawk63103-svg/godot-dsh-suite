# Эталонный путь разработки и архитектура для следующих проектов
## 1. Структура репозитория
00_PROJECT_MANAGEMENT/ (DECISION_LOG.md, TASK_REGISTRY.md), 01_GAME_DESIGN/ (GDD_CORE_LOOP.md, GDD_SYSTEMS_DETAIL.md), 02_WORLD_DESIGN/ (LORE_INDEX.md, cards/), 03_TECHNICAL_ARCHITECTURE/KNOWLEDGE_BASE/, 06_PRODUCTION/orchestrator/, 08_AI_ORCHESTRATION/, GAME/.
## 2. Пошаговый цикл (Этапы 0 -> 6)
- Этап 0: Инициализация папок, реестров, .env в .gitignore и бесплатного маршрута LLM (КТ-0).
- Этап 1: Индексация лора в компактные карточки (3-5 КБ), Core Loop и математика систем (КТ-1).
- Этап 2: Архитектура Godot 4, шины EventBus/GameState (КТ-2).
- Этап 3: Технологический прототип — project.godot, игрок, камера, базовая механика, тестовая арена (КТ-3: запуск окна игры без ошибок).
- Этап 4: Процедурная генерация, ИИ врагов, инвентарь, переходы между уровнями и хаб (КТ-4).
- Этап 5: Контент пачками по 5-8 файлов, процедурная 3D-стилизация, процедурный звук (КТ-5).
- Этап 6: Канцелярский UI, именные боссы, главное меню, баланс и экспорт билдов Linux/Windows в 09_RELEASE/ (КТ-6).
## 3. Старт нового проекта за 15 минут
Скопировать 06_PRODUCTION/dsh_tools/ (пакет расширений: dsh_mcp_godot.py, post_write_guard.py, dsh_mcp_blender.py — переносится в новый проект наравне с оркестратором), 06_PRODUCTION/orchestrator/, 08_AI_ORCHESTRATION/, 03_TECHNICAL_ARCHITECTURE/KNOWLEDGE_BASE/, AGENTS.md, HARNESS.md, .dsh/ и .gitignore; очистить logs/ и обнулить DECISION_LOG.md / TASK_REGISTRY.md под новую игру.
`.dsh/` — нативный пакет расширений DeepSeek Harness (обязателен для копирования в каждый новый проект, п.6-7 03_ORCHESTRATOR_AND_HARNESS.md): `mcp.json` (регистрация stdio MCP-сервера `godot-dsh-tools`: command "python3", args ["06_PRODUCTION/dsh_tools/dsh_mcp_godot.py","--mcp"]), `commands/` (слэш-команды audit-game.md, fix-log.md, next-task.md, make-3d.md), `skills/` (godot-static-guard, godot-runtime-debugger, blender-3d-generator — SKILL.md с YAML-шапкой name/description). Глобальный каталог `~/.deepseek-harness/` используется клиентом только при его наличии; профильный каталог DSH (`$DSH_PROFILE_DIR`, по умолчанию `~/.dsh/profiles/<profile>`) живёт вне проекта и не копируется.
## 4. Повторяющиеся дефекты пайплайна (уроки 04_LESSONS_LEARNED.md, TASK-038/039)
- Сигналы с разным числом аргументов (GuardDummy.case_closed 0-аргументный vs EnemyBase.case_closed 1-аргументный) ломают связывание через .bind(): подключать лямбдой с дефолтным параметром `func(_src: Variant = null)`.
- Разблокировка прогресса только по подтверждённому состоянию (Patience/HP <= 0 / is_case_closed), а не по факту сигнала или ошибке спавна; сбой спавна не должен «открывать» путь.
- Глобальные горячие клавиши (Esc/Space) обрабатывать в _unhandled_input у корня сцены с запасным «ленивым созданием слоя + явный метод», а не только в _input CanvasLayer: probe-логгер помечает отсутствие эффекта (WARN_DEAD_FEATURE), если ни один путь не подействовал в течение 1500 мс.
- Враги с закрытым делом исключаются из выбора цели (видимость/состояние/статы), а закрытие дела даёт визуальный уход (modulate + hide-таймер), иначе HUD продолжает выбирать закрытого врага.
- TASK-039-defect4: одного флага на узле мало — легаси-цели (и GuardDummy с несработавшим _close_case) не имеют is_case_closed/patience свойств и остаются в прицеле бесконечно (лог 19:05:52: remaining=0 без target_case_closed, клики повторяются). Надёжное исключение — реестр закрытых имён целей в тактическом HUD (имя узла + display_name, наполняется из EventBus.target_case_closed / remaining<=0 / прошлого клика), фильтр в цикле выбора ПЕРВЫМ, мгновенное visible=false + set_meta("case_closed") + close_case_force() при наличии метода; на самом GuardDummy — гвардия «patience<=0 and not is_case_closed → _close_case», case_closed.emit(self) и двойное скрытие (таймер 1.5 с + call_deferred hide), чтобы цель исчезала и при паузе/выходе из дерева.

