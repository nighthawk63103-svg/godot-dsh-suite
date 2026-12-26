---
name: godot-signal-input-guard
description: Правила маршрутизации ввода и контрактов сигналов Godot 4.8 через ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit: add_child внутри _ready ("Parent node is busy"), _unhandled_input для ui_cancel/KEY_SPACE/KEY_ESCAPE без set_input_as_handled(), инициализация параметров и connect после super._ready(), дубликаты func _on_*.
---
# godot-signal-input-guard — ввод/сигналы/жизненный цикл (п.4.2-4.3)
Инструмент: python3 ${PLUGIN_ROOT}/tools/godot_ui_and_flow_audit.py --audit [PATH].
Когда: после правок скриптов с _ready/_unhandled_input/_input/add_child/connect/super._ready/_on_*; при приёмке паузы (ui_cancel/Space/Esc), маршрутизации ввода, EventBus-подключений, ленивого создания узлов.
Ловит: LIFECYCLE_ADD_CHILD_IN_READY — add_child(...) в теле _ready() → "Parent node is busy setting up children"; правильно: ленивое создание при первом использовании ПОСЛЕ готовности дерева + call_deferred()/add_child.call_deferred(...). INPUT_UNHANDLED_NO_HANDLED — _unhandled_input обрабатывает глобальную клавишу паузы (ui_cancel/KEY_SPACE/KEY_ESCAPE/is_action_pressed/is_key_pressed) без set_input_as_handled() → событие доходит до других обработчиков (двойная пауза main._unhandled_input+HUD._input); ровно один обработчик помечает событие (проверка построчная — set_input_as_handled() в той же строке). SUPER_READY_ORDER — присвоение/инициализация параметра ПОСЛЕ super._ready() в _ready(). CONNECT_AFTER_SUPER — connect(...) после super._ready() внутри _ready(). DUPLICATE_HANDLER_NAME — повторное объявление func _on_*.
Порядок: --audit → правка → повторный --audit до 0; .gd-правки через post_write_guard проекта.
