---
name: godot-static-guard
description: Статический аудит и авто-фикс кода/сцен Godot 4.8 через 06_PRODUCTION/dsh_tools/dsh_mcp_godot.py и post_write_guard.py + запись уроков в 03_TECHNICAL_ARCHITECTURE/KNOWLEDGE_BASE/04_LESSONS_LEARNED.md. Проверяет var := из Variant, устаревший API (has_tree/billboard_mode/initial_speed_min/max/initial_scale_min/max), дубликаты class_name, пробельные/смешанные отступы, баланс скобок, load_steps в .tscn и .tres (1 + ext_resource + sub_resource), сверяет ресурсы боссов GAME/resources/enemies/*.tres и байки GAME/resources/bylichki/*.tres.
---
Канонический полный текст этого скилла (правила 1-10, порядок аудита, пост-хук, урок TASK-015/041/046/047/048/049/051): .dsh/skills/godot-static-guard/SKILL.md (тот же пакет, активная копия каталога сессии). Эта копия в .dsh/plugins/godot-dsh-suite/skills/ — упаковочная; правки вносятся в каноническую копию и дублируются сюда только при пересборке пакета.
