---
name: blender-3d-generator
description: Генерация .glb-моделей через ${PLUGIN_ROOT}/tools/dsh_mcp_blender.py: --scaffold <slug> создаёт заготовку генератора в GAME/assets/models/<slug>_gen.py, --script <gen.py> --out <name>.glb собирает .glb в GAME/assets/models/ (без Blender печатает инструкцию по установке). Покрывает write_paths техника-артиста: GAME/assets/, GAME/scenes/, GAME/scripts/visuals/.
---

# blender-3d-generator — генерация .glb-моделей через Blender

Инструмент: `python3 ${PLUGIN_ROOT}/tools/dsh_mcp_blender.py`
(пакет `${PLUGIN_ROOT}/tools/`, мост DSH <-> Blender).

## Когда применять

- Нужна новая 3D-модель (проп, окружение, враг) в стиле «канцелярский пергамент».
- По слэш-команде `/make-3d <описание>`.

## Порядок

1. Проверить наличие Blender:
   `python3 ${PLUGIN_ROOT}/tools/dsh_mcp_blender.py --check`
   (без Blender печатает инструкцию по установке: apt / flatpak / официальный tar / Windows / macOS).
2. Создать заготовку генератора:
   `python3 ${PLUGIN_ROOT}/tools/dsh_mcp_blender.py --scaffold <slug>`
   → `GAME/assets/models/<slug>_gen.py` (UV-сфера + пергаментный материал по умолчанию;
   `--scaffold` на существующий скрипт отказывается, чтобы не затереть правки).
3. Дописать геометрию модели в `GAME/assets/models/<slug>_gen.py`
   (write_paths техника-артиста: `GAME/assets/`, `GAME/scenes/`, `GAME/scripts/visuals/`).
4. Собрать `.glb`:
   `python3 ${PLUGIN_ROOT}/tools/dsh_mcp_blender.py --script GAME/assets/models/<slug>_gen.py --out <name>.glb`
   Запуск: `blender --background --python <script> -- <out.glb>` из корня проекта,
   результат в `GAME/assets/models/` (каталог создаётся при необходимости).
5. Проверить ответ моста: `ok: true`, `glb: <путь>`, `bytes > 0`.
   При `ok: false` — читать `blender_tail`/`env_hint` (нехватка модуля в python Blender →
   `blender --background --python-expr "import sys,subprocess;..."` или системный пакет).
6. После добавления модели в сцену — прогнать `godot-static-guard` (`--audit GAME`):
   новые `.tscn`/`.tres` обязаны иметь `load_steps = 1 + ext_resource + sub_resource`.

## Ограничения

- `--scaffold` не перезаписывает существующий генератор.
- Мост не правит `.gd`/`.tscn` — только `GAME/assets/models/`.
- Таймаут запуска Blender по умолчанию 600 c (`--timeout`).