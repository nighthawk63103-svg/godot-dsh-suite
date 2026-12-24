---
name: godot-static-guard
description: Статический аудит и авто-фикс кода/сцен Godot 4.8 через ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py и post_write_guard.py + запись уроков в ${PLUGIN_ROOT}/knowledge/04_LESSONS_LEARNED.md. Проверяет var := из Variant, устаревший API (has_tree/billboard_mode/initial_speed_min/max/initial_scale_min/max), дубликаты class_name, пробельные/смешанные отступы, баланс скобок, load_steps в .tscn и .tres (1 + ext_resource + sub_resource), сверяет ресурсы боссов GAME/resources/enemies/*.tres и байки GAME/resources/bylichki/*.tres.
---

# godot-static-guard — статический аудит и авто-фикс Godot 4.8

Инструмент: `python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py` (пакет `${PLUGIN_ROOT}/tools/`,
нативный stdio MCP-сервер `godot-dsh-tools` из `.dsh/mcp.json`, инструменты `godot_static_audit`,
`read_latest_game_bugs`, `search_lore_and_kb`).

## Когда применять

- После программной правки `.gd`/`.tscn`/`.tres` (оркестратор, `/next-task`, ручные правки).
- При приёмке задачи владельцем (`--audit` на изменённых файлах).
- После автономного прогона очереди (`--audit GAME`).
- По слэш-команде `/audit-game`.

## Порядок

1. Аудит:
   `python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --audit` (весь `GAME/`)
   или `--audit <PATH>` (каталог/файл). Сканируются `**/*.gd`, `**/*.tscn`, `**/*.tres`.
2. Десять правил: `var x :=` из нетипизированного Variant (INFERRED_DECLARATION, Godot 4.8);
   устаревший API (`has_tree()`, `billboard_mode`, `initial_speed_min/max`, `initial_scale_min/max`);
   дубликаты `class_name`; ведущие 4+ пробела вместо табов; смешанные отступы; баланс скобок;
   `load_steps` в `.tscn`/`.tres` != `1 + ext_resource + sub_resource`; отсутствие `load_steps`.
3. Авто-фикс `load_steps`:
   `python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --fix-load-steps [PATH]`
   (по умолчанию `GAME`). Правит заголовок `[gd_scene ...]`/`[gd_resource ...]`
   (для `.tres` без заголовка `gd_resource` и первой строкой `uid=...` собирает корректный
   `[gd_resource type="Resource" script_class="..." load_steps=N format=3 uid="..."]`).
4. Пост-хук после программной правки `.gd`:
   `python3 ${PLUGIN_ROOT}/tools/post_write_guard.py <изменённый .gd>`
   (ведущие 4 пробела → таб, `var x :=` вне const → `var x =`, затем аудит файла).
5. Повторить `--audit` до 0 находок.
6. Записать урок:
   `python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --lesson "текст"`
   → `${PLUGIN_ROOT}/knowledge/04_LESSONS_LEARNED.md`.

## Ресурсы боссов и баек (отдельная сверка, входит в --audit)

- `GAME/resources/enemies/*.tres` (beast, bureaucrat, drunkard, zealot, boss_tier_-1..-7) — файлы существуют.
- `GAME/resources/bylichki/*.tres` (group_a_01..08, group_b_01..08, group_c_01..08) — файлы существуют.
- `load_steps` каждого `.tres` = `1 + ext_resource + sub_resource`.

## Ограничения

- Не трогать `.env`, `00_PROJECT_MANAGEMENT/`, `08_AI_ORCHESTRATION/` (вне write_paths пакета).
- `.gd`-правки — только через `fix_gd_file`/`post_write_guard.py`, затем повторный аудит.
- После программной правки `.tscn` всегда пересчитывать `load_steps = 1 + ext + sub` (урок TASK-015).