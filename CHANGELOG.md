# CHANGELOG

## [1.1.0] — 2026-12-25

Новые правила аудита (godot_static_audit / dsh_mcp_godot.py, обе копии: tools/ и 06_PRODUCTION/dsh_tools/):

- `OBJECT_GET_TWO_ARGS` - two-argument `.get(key, default)` on non-Dictionary objects
- `LABEL3D_FONT_COLOR` — присваивание `font_color` у `Label3D` невалидно: в Godot 4 цвет текста `Label3D` задаётся только через `modulate` (свойства `font_color` нет; клик по узлу даёт `Invalid set index 'font_color'` / SCRIPT ERROR). Правило ловит `*.font_color = ...` в .gd; фикс — `modulate = Color(...)`. Урок TASK-048-label3d, 01_GODOT4_PITFALLS п.8.
- `TSCN_NODE_AS_SUBRESOURCE` — `[sub_resource type="ТипУзла"]` в .tscn невалиден: типы УЗЛОВ (NavigationAgent3D/Node3D/MeshInstance3D/CollisionShape3D и др.) нельзя создавать как sub_resource (это не ресурсы — Godot: «Can't create sub resource of type ... as it's not a resource type»). Объяви тип секцией `[node name="..." type="ТипУзла" parent="."]` и пересчитай `load_steps = 1 + ext_resource + sub_resource`. Урок TASK-047.
- `EXTENDS_UNPRELOADED_CLASS` — `extends ИмяКласса` (голый идентификатор) в .gd вместо пути к скрипту: `class_name ИмяКласса` из другого файла может не успеть зарегистрироваться при парсинге — Godot даёт «Could not find base class» (EnemyBoss.gd:1). Пиши `extends "res://путь/ИмяКласса.gd"` или добавь `const ИмяКласса = preload("res://путь/ИмяКласса.gd")` в начало файла. Урок TASK-047.
- `DUPLICATE_FUNC_NAME` — дубликат `func name(` в одном .gd: Godot 4 даёт Parse Error «has the same name as a previously declared function» — объединить тела или переименовать дубликат. Урок TASK-042-dupfunc.
- `PACKED_STRING_ARRAY_VARIADIC` — `PackedStringArray` со строковыми аргументами без `[]`: конструктор Godot 4 принимает Array, а не variadic-строки; писать `PackedStringArray(["..."])` с массивом в квадратных скобках. Урок TASK-042-packed.

Версия пакета: 1.1.0.

## [1.0.0] — 2026-12-24

Первый релиз пакета: godot_static_audit (var := из Variant, устаревший API Godot 4.8 (has_tree/billboard_mode/initial_speed_min/max и initial_scale_min/max), дубликаты class_name, пробельные/смешанные отступы, баланс скобок, load_steps в .tscn/.tres (1 + ext_resource + sub_resource), структура .tres (TRES_MISSING_EXT_RESOURCE/TRES_MISSING_RESOURCE/TRES_STRAY_UID_LINE), modulate у Node3D (есть только у CanvasItem), class_name в const-инициализаторе без const X = preload(...), AudioServer.get_bus_mute() -> is_bus_mute()), read_latest_game_bugs, search_lore_and_kb, post_write_guard, dsh_mcp_blender, слэш-команды /audit-game, /fix-log, /next-task, /make-3d.
