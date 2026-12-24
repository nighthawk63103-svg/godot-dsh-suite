#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
post_write_guard.py - пост-хук авто-исправления .gd файлов (DSH dsh_tools).

Использование:
  python3 06_PRODUCTION/dsh_tools/post_write_guard.py <path/to/file.gd>

Что делает:
  1. Заменяет ведущие группы по 4 пробела на табуляцию (правило 01_GODOT4_PITFALLS п.4,
     урок TASK-033-fix4 "Unexpected for in class body" из-за потерянных табов).
  2. Чистит случайные "var x :=" вне const -> "var x =" (TASK-037-fix1, INFERRED_DECLARATION).
  3. Запускает godot_static_audit() из dsh_mcp_godot.py для изменённого файла.

Не трогает .env, 00_PROJECT_MANAGEMENT/, 08_AI_ORCHESTRATION/ - вне write_paths пакета.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from dsh_mcp_godot import fix_gd_file, godot_static_audit, resolve_project_root  # noqa: E402


def main(argv: list) -> int:
    if len(argv) < 2:
        print("usage: python3 post_write_guard.py <file.gd>", file=sys.stderr)
        return 2
    path = argv[1]
    res = fix_gd_file(path, write_back=True)
    print("post_write_guard: " + ("OK" if res.get("ok") else "FAILED"))
    if not res.get("ok"):
        print("  error: " + str(res.get("error")), file=sys.stderr)
        return 1
    print(f"  file: {res.get('file')}")
    print(f"  changed: {res.get('changed')}")
    print(f"  applied: {res.get('applied')}")
    audit = res.get("audit") or {}
    print(f"  audit findings: {audit.get('findings_count', 0)} (scanned gd={audit.get('scanned', {}).get('gd', 0)} tscn={audit.get('scanned', {}).get('tscn', 0)})")
    for f in (audit.get("findings") or [])[:15]:
        print(f"    [{f.get('rule')}] {f.get('file')}:{f.get('line')} {f.get('message')}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
