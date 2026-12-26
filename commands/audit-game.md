# /audit-game — проверка целостности проекта

Проверить целостность Godot-проекта через пакет `06_PRODUCTION/dsh_tools/`:

```bash
python3 06_PRODUCTION/dsh_tools/dsh_mcp_godot.py --audit
```

Что проверяет аудит (десять правил, ~0.1 c на `GAME/`):

1. `var x :=` из нетипизированного Variant (INFERRED_DECLARATION Godot 4.8) → `var x =` / явный тип.
2. Устаревший API Godot 4.8: `has_tree()`, `billboard_mode`, `initial_speed_min/max`, `initial_scale_min/max`.
3. Дубликаты `class_name` в нескольких файлах (глобальная регистрация).
4. Ведущие группы из 4+ пробелов вместо табуляции.
5. Смешанные отступы (табы + пробелы) в начале строки.
6. Баланс скобок `() [] {}` вне строк и комментариев.
7. `load_steps` в `.tscn` и `.tres` != `1 + ext_resource + sub_resource`; отсутствие `load_steps`.
8. `.tres`-структура: наличие `[ext_resource]` (для ресурсов со script_class — ссылка на скрипт живым путём, не на несуществующий `res://scripts/data/bylichka_data.gd`, реальный путь `res://scripts/inventory/BylichkaData.gd`) и `[resource]` (все поля), отсутствие лишней строки `uid=` после заголовка (Parse Error: Unexpected end of file на строке 2). Коды правил: TRES_MISSING_EXT_RESOURCE / TRES_MISSING_RESOURCE / TRES_STRAY_UID_LINE.
9. Ресурсы боссов `GAME/resources/enemies/*.tres` и байки `GAME/resources/bylichki/*.tres`: файлы существуют, `load_steps = 1 + ext_resource + sub_resource`.

Порядок:

1. Запустить `--audit` (путь по умолчанию `GAME`, или `--audit <PATH>` для точечной проверки).
2. При находках `LOAD_STEPS_MISMATCH` / `LOAD_STEPS_MISSING` — пересчитать `load_steps = 1 + ext_resource + sub_resource` и поправить заголовок `[gd_scene ...]` / `[gd_resource ...]` (авто-фикс: `--fix-load-steps [PATH]`).
3. Прогнать пост-хук `post_write_guard.py` только для изменённых `.gd`.
4. Повторить `--audit` до 0 находок.
5. Дописать урок в `03_TECHNICAL_ARCHITECTURE/KNOWLEDGE_BASE/04_LESSONS_LEARNED.md` (`--lesson "..."`).

Ограничения: не трогать `.env`, `00_PROJECT_MANAGEMENT/`, `08_AI_ORCHESTRATION/` (вне write_paths пакета).