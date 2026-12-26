# /make-3d <описание> — генерация .glb-модели через Blender

Сгенерировать Python-скрипт генерации 3D-модели для Blender и собрать `.glb`:

```bash
python3 06_PRODUCTION/dsh_tools/dsh_mcp_blender.py --scaffold <slug>
```

Заготовка пишется в `GAME/assets/models/<slug>_gen.py`.

Порядок:

1. `--scaffold <slug>` — создать заготовку генератора (канцелярский пергамент-материал по умолчанию).
2. Дописать геометрию модели в `GAME/assets/models/<slug>_gen.py` (write_paths техника-артиста: `GAME/assets/`, `GAME/scenes/`, `GAME/scripts/visuals/`).
3. Собрать `.glb`:
   `python3 06_PRODUCTION/dsh_tools/dsh_mcp_blender.py --script GAME/assets/models/<slug>_gen.py --out <name>.glb`
   Результат — в `GAME/assets/models/`.
4. Если Blender не установлен — мост печатает инструкцию по установке (apt / flatpak / официальный tar / Windows / macOS); без Blender сборка не выполняется.
5. Проверить, что выходной `.glb` создан и непустой (поле `bytes > 0` в ответе моста).

Проверка наличия Blender: `python3 06_PRODUCTION/dsh_tools/dsh_mcp_blender.py --check`.