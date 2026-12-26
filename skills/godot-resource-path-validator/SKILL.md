---
name: godot-resource-path-validator
description: Проверка живых путей ресурсов Godot-проекта (п.4.4) через ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit: preload/load("res://...") в .gd и path="res://..." (и script="res://...") в [ext_resource] .tscn/.tres существуют на диске относительно каталога с project.godot.
---
# godot-resource-path-validator (п.4.4)
Инструмент: python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit [PATH] (корень проекта = каталог с project.godot, поиск вверх до 8 уровней).
Когда: после программных правок .gd/.tscn/.tres (перенос скриптов, переименования ресурсов, правка заголовков сцен/ресурсов); при приёмке задач с preload/load/[ext_resource], ресурсов боссов GAME/resources/enemies/*.tres и баек GAME/resources/bylichki/*.tres (сверка наличия — в RES_PATH_MISSING).
Ловит: RES_PATH_MISSING (severity error) — путь из preload("res://...")/load("res://...") в .gd или path="res://..." / script="res://..." в [ext_resource] .tscn/.tres не существует на диске относительно корня.
Не покрыто статически (ручная сверка при приёмке): соответствие script_class в .tres реальному class_name скрипта по пути; уникальность id и содержимое полей ресурсов (group_tag, vulnerable_tags) — grep по месту в потребляющем проекте.
Порядок: 1) --audit; 2) править пути/заголовки при RES_PATH_MISSING (в .tres пересобрать [gd_resource]+[ext_resource] с ЖИВЫМ путём — см. 04_LESSONS_LEARNED.md §0); 3) повтор до 0.
