#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dsh_mcp_blender.py - мост DSH <-> Blender для сборки .glb-моделей.

Использование:
  python3 06_PRODUCTION/dsh_tools/dsh_mcp_blender.py --script <gen.py> --out <name.glb>
  python3 06_PRODUCTION/dsh_tools/dsh_mcp_blender.py --scaffold <slug>
  python3 06_PRODUCTION/dsh_tools/dsh_mcp_blender.py --check

Что делает:
  1. Проверяет наличие blender в системе (shutil.which + известные пути).
  2. Принимает путь к Python-скрипту генерации 3D-модели и целевое имя .glb.
  3. Запускает: blender --background --python <script> -- <output.glb>
     с сохранением результата в GAME/assets/models/ (создаёт каталог при необходимости).
  4. Если Blender не установлен - печатает понятную инструкцию по установке.
  5. Проверяет, что выходной .glb создан и непустой.

Правила: 03_TECHNICAL_ARCHITECTURE/KNOWLEDGE_BASE/05_DEVELOPMENT_BLUEPRINT.md (п.3),
write_paths техника-артиста: GAME/assets/, GAME/scenes/, GAME/scripts/visuals/.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

# --------------------------------------------------------------------------
# Пути проекта
# --------------------------------------------------------------------------

def resolve_project_root() -> Path:
    env = os.environ.get("DSH_PROJECT_ROOT", "").strip()
    if env:
        root = Path(env).resolve()
        if (root / "GAME").is_dir():
            return root
    here = Path(__file__).resolve()
    for cand in [here.parents[2], here.parents[1], here.parents[0]]:
        if (cand / "GAME").is_dir() and (cand / "03_TECHNICAL_ARCHITECTURE").is_dir():
            return cand
    return here.parents[2]


ROOT = resolve_project_root()
GAME_DIR = ROOT / "GAME"
MODELS_DIR = GAME_DIR / "assets" / "models"

_BLENDER_CANDIDATES = [
    "blender",
    "/usr/bin/blender",
    "/snap/bin/blender",
    "/opt/blender/blender",
    "/usr/local/bin/blender",
]


def find_blender() -> Optional[str]:
    for cand in _BLENDER_CANDIDATES:
        if "/" in cand:
            if os.path.isfile(cand) and os.access(cand, os.X_OK):
                return cand
        else:
            p = shutil.which(cand)
            if p:
                return p
    return shutil.which("blender")


def install_hint() -> str:
    return """Blender не найден. Установка:
  Linux (Debian/Ubuntu/Mint):  sudo apt update && sudo apt install blender
  Linux (flatpak):             flatpak install flathub org.blender.Blender
  Linux (официальный tar):     https://www.blender.org/download/ -> распаковать, добавить в PATH
  Windows:                     https://www.blender.org/download/ -> установщик, отметить Add to PATH
  macOS:                       brew install --cask blender (или официальный .dmg)
После установки проверьте: blender --version"""


def check_blender() -> Dict[str, Any]:
    exe = find_blender()
    if exe:
        try:
            out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=60)
            first = (out.stdout + out.stderr).splitlines()
            version = first[0] if first else ""
        except Exception as e:
            version = "не удалось получить версию: " + str(e)
        return {"ok": True, "blender": exe, "version": version.strip()}
    return {"ok": False, "blender": None, "version": "", "install_hint": install_hint()}


def ensure_models_dir() -> Path:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    return MODELS_DIR


def _scaffold_lines(slug_safe: str) -> List[str]:
    return [
        "#!/usr/bin/env python3",
        "# -*- coding: utf-8 -*-",
        "# Генератор 3D-модели для Blender (headless). Запускается мостом dsh_mcp_blender.py.",
        "import sys",
        "",
        "try:",
        "    import bpy",
        "except ImportError:",
        '    print("[dsh_blender] bpy недоступен вне Blender - запускайте через dsh_mcp_blender.py", file=sys.stderr)',
        "    sys.exit(1)",
        "",
        "def build_model(name: str) -> None:",
        "    # TODO: собрать геометрию модели. Заготовка - UV-сфера с материалом.",
        "    if bpy.context.object is None or bpy.context.object.type != 'MESH':",
        "        bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0, location=(0, 0, 0))",
        "    mesh = bpy.context.object",
        "    mesh.name = name",
        '    mat = bpy.data.materials.new(name="M_" + name)',
        "    mat.use_nodes = True",
        '    bsdf = mat.node_tree.nodes.get("Principled BSDF")',
        "    if bsdf is not None:",
        '        bsdf.inputs["Base Color"].default_value = (0.11, 0.08, 0.06, 1.0)  # канцелярский пергамент',
        "    if mesh.data.materials:",
        "        mesh.data.materials[0] = mat",
        "    else:",
        "        mesh.data.materials.append(mat)",
        "",
        "def main() -> int:",
        "    args = [a for a in sys.argv]",
        "    out = None",
        '    if "--" in args:',
        "        idx = args.index('--')",
        "        if idx + 1 < len(args):",
        "            out = args[idx + 1]",
        "    if not out:",
        '        print("[dsh_blender] не передан выходной путь после --", file=sys.stderr)',
        "        return 2",
        '    build_model("' + slug_safe + '")',
        "    out_path = bpy.path.abspath(out)",
        '    bpy.ops.export_scene.gltf(filepath=out_path, export_format="GLB", export_texcoords=True, export_normals=True)',
        '    print("[dsh_blender] экспортировано: " + out_path)',
        "    return 0",
        "",
        'if __name__ == "__main__":',
        "    sys.exit(main())",
        "",
    ]


def scaffold_generator(slug: str) -> Dict[str, Any]:
    ensure_models_dir()
    slug_safe = re.sub(r"[^A-Za-z0-9_-]", "_", slug)
    script_path = MODELS_DIR / (slug_safe + "_gen.py")
    if script_path.exists():
        return {"ok": False, "error": "скрипт уже существует: " + str(script_path), "script": str(script_path)}
    try:
        script_path.write_text("\n".join(_scaffold_lines(slug_safe)), encoding="utf-8")
    except OSError as e:
        return {"ok": False, "error": "не удалось записать скрипт: " + str(e)}
    rel = str(script_path.relative_to(ROOT)) if script_path.is_relative_to(ROOT) else str(script_path)
    return {"ok": True, "script": rel, "absolute": str(script_path)}


def run_blender(script: str, out_name: str, timeout_s: float = 600.0) -> Dict[str, Any]:
    exe = find_blender()
    if not exe:
        return {"ok": False, "blender": None, "install_hint": install_hint()}
    models_dir = ensure_models_dir()
    if not out_name.endswith(".glb"):
        out_name = out_name + ".glb"
    out_path = models_dir / out_name
    script_path = Path(script).resolve() if os.path.isabs(script) else (ROOT / script).resolve()
    if not script_path.is_file():
        return {"ok": False, "error": "скрипт генерации не найден: " + str(script_path)}
    if out_path.exists():
        out_path.unlink()
    cmd = [exe, "--background", "--python", str(script_path), "--", str(out_path)]
    try:
        proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "Blender превысил таймаут " + str(timeout_s) + " c", "cmd": [str(c) for c in cmd]}
    except FileNotFoundError:
        return {"ok": False, "blender": None, "error": "исполняемый файл blender исчез", "install_hint": install_hint()}
    if not out_path.is_file() or out_path.stat().st_size == 0:
        tail = (proc.stdout + proc.stderr)[-4000:]
        env_hint = None
        tail_lower = tail.lower()
        if "no module named" in tail_lower or "modulenotfounderror" in tail_lower:
            mm = re.search(r"No module named '([^']+)'", tail)
            mod = mm.group(1) if mm else "<модуль>"
            env_hint = ("В окружении Blender не хватает модуля '" + mod + "'. "
                        "Попробуйте поставить его в python Blender: blender --background --python-expr \"import sys,subprocess;proc=subprocess.run([sys.executable,'-m','pip','install','" + mod + "'],capture_output=True);print(proc.stdout.decode());print(proc.stderr.decode())\" "
                        "(или системный apt python3-" + mod + " / встроенный ensurepip Blender).")
        return {"ok": False, "error": ".glb не создан: " + str(out_path), "exit_code": proc.returncode,
                "blender_tail": tail, "env_hint": env_hint, "cmd": [str(c) for c in cmd]}
    rel = str(out_path.relative_to(ROOT)) if out_path.is_relative_to(ROOT) else str(out_path)
    return {"ok": True, "blender": exe, "glb": rel, "absolute": str(out_path),
            "bytes": out_path.stat().st_size, "exit_code": proc.returncode, "cmd": [str(c) for c in cmd]}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="dsh_mcp_blender",
                                     description="DSH: мост DSH <-> Blender, сборка .glb в GAME/assets/models/")
    parser.add_argument("--script", default=None, metavar="GEN.PY", help="путь к Python-скрипту генерации модели (запускается внутри Blender)")
    parser.add_argument("--out", default=None, metavar="NAME.glb", help="целевое имя .glb (по умолчанию <slug>.glb)")
    parser.add_argument("--scaffold", default=None, metavar="SLUG", help="сгенерировать заготовку генератора модели в GAME/assets/models/<slug>_gen.py")
    parser.add_argument("--check", action="store_true", help="проверить наличие Blender и показать версию")
    parser.add_argument("--timeout", type=float, default=600.0, help="таймаут запуска Blender, секунд")
    args = parser.parse_args(argv)

    if args.check:
        res = check_blender()
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res["ok"] else 1
    if args.scaffold is not None:
        res = scaffold_generator(args.scaffold)
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res["ok"] else 1
    if args.script is not None:
        out_name = args.out or (Path(args.script).stem + ".glb")
        res = run_blender(args.script, out_name, timeout_s=args.timeout)
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res["ok"] else 1
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
