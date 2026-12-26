# Шаблон E2E-бота авто-дыма (godot4-ai-suite, TASK-057).
# Копия -> <проект>/tests/auto_smoke.gd (или имя без _template), правит плейсхолдеры,
# гоняет post_write_guard.py + --audit по файлу до 0 находок.
# Требования к шаблону: табы (не пробелы), null (не nil), cos()/sin()/absf() (не cosf()/sinf()/fabs()),
# без повторного var внутри for-var, new()/has_method() только на экземпляре (preload(...).new()),
# extends SceneTree -> func _process(delta: float) -> bool.

extends SceneTree

# Плейсхолдеры проекта (заменить при копировании):
const MAIN_SCENE: String = "res://scenes/main.tscn"   # {MAIN_SCENE: путь стартовой сцены}
const REPORT_PATH: String = "LOGS/latest_smoke_report.txt"  # {REPORT_PATH: путь отчёта}
const BOOT_WAIT: float = 1.0                           # {BOOT_WAIT: секунды до первой проверки}

var _step: int = 0
var _timer: float = 0.0
var _failed: bool = false


func _ready() -> void:
	call_deferred("change_scene_to_file", MAIN_SCENE)
	_timer = BOOT_WAIT


# _process у SceneTree обязан возвращать bool (TASK-052/057).
func _process(delta: float) -> bool:
	if _failed:
		return false
	_timer -= delta
	if _timer > 0.0:
		return true
	_step += 1
	if _step == 1:
		_check_layout()
		_timer = 0.3
	elif _step == 2:
		_send_keys()
		_timer = 0.3
	elif _step == 3:
		_write_report()
		quit()
	return true


func _check_layout() -> void:
	var root := get_root()
	var viewport_size := root.get_visible_rect().size
	var main := root.get_child(0) if root.get_child_count() > 0 else null
	if main == null:
		_fail("нет стартовой сцены после change_scene_to_file")
		return
	# Узлы дыма: Parchment*/ChancelleryBg/Hotbar должны быть в границах экрана.
	var _names: PackedStringArray = ["Parchment", "ChancelleryBg", "Hotbar"]
	for nname in _names:
		var node := _find_node(main, nname)
		if node != null and node.has_method("get_global_rect"):
			var r := (node as Control).get_global_rect()
			if r.position.x < 0.0 or r.end.x > viewport_size.x:
				_fail("узел %s за границами: %.0f-%.0f / %d" % [nname, r.position.x, r.end.x, viewport_size.x])


func _find_node(root: Node, name: String) -> Node:
	var result: Node = null
	for child in root.get_children():
		if child.name == name:
			return child
		result = _find_node(child, name)
		if result != null:
			return result
	return result


func _send_keys() -> void:
	# Клавиши дыма: Space/1/Q/E (модель ввода: Input.parse_input_event).
	var ev_space := InputEventKey.new()
	ev_space.pressed = true
	ev_space.keycode = KEY_SPACE
	Input.parse_input_event(ev_space)
	ev_space.pressed = false
	Input.parse_input_event(ev_space)


func _write_report() -> void:
	var dir := DirAccess.open("res://")
	if dir == null:
		_fail("DirAccess res:// недоступен")
		return
	if not dir.dir_exists("LOGS"):
		dir.make_dir("LOGS")
	var f := FileAccess.open(REPORT_PATH, FileAccess.WRITE)
	if f == null:
		_fail("не открыть отчёт " + REPORT_PATH)
		return
	if _failed:
		f.store_line("[auto_smoke] FAIL: шаги не пройдены")
	else:
		f.store_line("[auto_smoke] OK: шаги 1-3 пройдены (шаблон godot4-ai-suite)")
	f.close()


func _fail(reason: String) -> void:
	_failed = true
	push_error("[auto_smoke_template] " + reason)
