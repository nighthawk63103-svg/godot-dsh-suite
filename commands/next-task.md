# /next-task — взять следующую READY-задачу и выполнить её

Порядок:

1. Прочитать `00_PROJECT_MANAGEMENT/TASK_REGISTRY.md`, найти следующую задачу со статусом `READY`.
2. Если READY-задач нет — доложить очередь без изменений (ничего не менять).
3. Выполнить задачу строго в её `write_paths` (список файлов из реестра задачи).
4. Прогнать статический аудит на изменённых файлах:
   `python3 06_PRODUCTION/dsh_tools/dsh_mcp_godot.py --audit <write_path>` (или `--audit GAME` для всей сцены).
5. При находках — исправить (правила см. в `/audit-game`), при программной правке `.gd` прогнать `post_write_guard.py`.
6. Обновить статус задачи в `00_PROJECT_MANAGEMENT/TASK_REGISTRY.md` (в `write_paths` оркестратора, не пакета dsh_tools).
7. Дописать урок в `03_TECHNICAL_ARCHITECTURE/KNOWLEDGE_BASE/04_LESSONS_LEARNED.md` при исправлении бага.

Правила: одна задача = не более 5-8 файлов и выход до 4500 токенов (регламент 03_ORCHESTRATOR_AND_HARNESS.md п.2); крупный контент дробить на подзадачи.