# /fix-log — прочитать свежие баги и исправить их

Разобрать баги только последней сессии (после последнего `[BOOT]`) из логов:

```bash
python3 06_PRODUCTION/dsh_tools/dsh_mcp_godot.py --bugs
```

Источники: `06_PRODUCTION/orchestrator/logs/game_runtime.log` и `06_PRODUCTION/orchestrator/logs/last_godot_run.log` (второй может отсутствовать — это норма).

Порядок:

1. `--bugs` — вывести только `ERROR`, `SCRIPT ERROR`, `[WARN_DEAD_FEATURE]` последней сессии.
2. Исправить найденное в `.gd` строго в `write_paths` пакета (`GAME/scripts/**`, `GAME/scenes/**`).
3. После программной правки `.gd` прогнать пост-хук авто-исправления:
   `python3 06_PRODUCTION/dsh_tools/post_write_guard.py <изменённый .gd>`
   (ведущие 4 пробела → таб, `var x :=` вне const → `var x =`, затем аудит файла).
4. Повторить `--audit` на изменённых файлах до 0 находок.
5. Дописать урок в `03_TECHNICAL_ARCHITECTURE/KNOWLEDGE_BASE/04_LESSONS_LEARNED.md`:
   `python3 06_PRODUCTION/dsh_tools/dsh_mcp_godot.py --lesson "текст"`.

Транзитивные probe-артефакты (`[WARN_DEAD_FEATURE]` при наличии в логе фактического эффекта в окне 1500 мс: `[EVENT:TAVERN]`, `[EVENT:STAIRS]` и т.п.) — не править код, фиксировать в уроке как не требующие правки.

Ограничения: не трогать `.env`, `00_PROJECT_MANAGEMENT/`, `08_AI_ORCHESTRATION/`.