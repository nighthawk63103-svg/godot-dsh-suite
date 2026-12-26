# /smoke-test - автономный E2E-дымовой тест яруса -7

Прогнать GAME/tests/auto_smoke.gd (extends SceneTree, без .tscn): загружает
res://scenes/main.tscn (ярус -7), ждёт 1.0 с и проверяет - TacticalHUD загружен,
пергаментные панели (Parchment*/ChancelleryBg) и Hotbar видимы и не выходят за экран
(rect.end.x <= viewport_size.x), ни один полноэкранный затемнитель (Dim/PauseDim) не
перекрывает экран при старте; имитирует Space (пауза), слот 1 (байка), Q (быстрая
фляжка), E (взаимодействие); контрольный скриншот в
06_PRODUCTION/orchestrator/logs/last_smoke.png; выход 0 (успех) / 1 (любая ошибка).

Движковый прогон (headless, если доступен flatpak; прецедент TASK-022 - в песочнице
flatpak недоступен, тогда только статический аудит + post_write_guard):

    flatpak run org.godotengine.Godot --path GAME --script res://tests/auto_smoke.gd 2>&1 | tee LOGS/latest_smoke_terminal.log

Точечная проверка по протоколу экономии токенов (один .gd за вызов, не весь GAME):

    python3 06_PRODUCTION/dsh_tools/post_write_guard.py GAME/tests/auto_smoke.gd
    python3 06_PRODUCTION/dsh_tools/dsh_mcp_godot.py --audit GAME/tests/auto_smoke.gd

Порядок: post_write_guard (4 пробела->таб, var x:= вне const) -> --audit до 0 находок ->
урок одной строкой в 04_LESSONS_LEARNED.md §6. Не гонять --audit всего GAME при точечной правке.

Копия команды: ~/godot-dsh-suite/commands/smoke-test.md (канон пакета - .dsh/plugins/godot-dsh-suite/commands/).
