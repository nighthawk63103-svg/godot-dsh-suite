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
  3. 5 проверок пре-компилятора (TASK-057): DEDENT_TO_ZERO / FOREIGN_SYNTAX /
     FOR_VAR_SHADOW / STATIC_ON_PRELOAD / SCENETREE_PROCESS_BOOL (см. _five_checks).
  4. Запускает godot_static_audit() из dsh_mcp_godot.py для изменённого файла.

Не трогает .env, 00_PROJECT_MANAGEMENT/, 08_AI_ORCHESTRATION/ - вне write_paths пакета.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from dsh_mcp_godot import fix_gd_file, godot_static_audit, resolve_project_root  # noqa: E402

_RE_TOP_LEVEL_DECL = re.compile(r"^[ \t]*(extends|const|var|func|@onready|class_name|signal|enum|static|class)\b")
_RE_BLOCK_OPENER = re.compile(r"^[ \t]*(?:static\s+)?(?:func|for|if|elif|else|while|match|class)\b")
_RE_FOR_VAR = re.compile(r"^[ \t]*for\s+([A-Za-z_][A-Za-z0-9_]*)\s+in\b")
_RE_VAR_DECL = re.compile(r"^[ \t]*var\s+([A-Za-z_][A-Za-z0-9_]*)\b")
_RE_NIL = re.compile(r"\bnil\b")
_FOREIGN_FUNC_NAMES = ("cosf", "sinf", "fabs")
_RE_FUNC_DECL = re.compile(r"^[ \t]*(?:static\s+)?func\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")


def _five_checks(text: str, rel: str) -> list:
    """5 проверок пре-компилятора TASK-057 (самодостаточно; дубль правил dsh_mcp_godot.py)."""
    findings = []
    lines = text.splitlines()
    own_class = ""
    for m in re.finditer(r"^[ \t]*class_name\s+([A-Za-z_][A-Za-z0-9_]*)", text, re.MULTILINE):
        own_class = m.group(1)
    local_preloads = set(re.findall(r"const\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*preload\s*\(", text))
    extends_class = ""
    mext = re.search(r"^[ \t]*extends\s+([A-Za-z_][A-Za-z0-9_]*)", text, re.MULTILINE)
    if mext:
        extends_class = mext.group(1)
    body_stack: list = []
    loop_stack: list = []
    process_decl_line = None
    process_decl_lineno = 0
    for i, line in enumerate(lines, start=1):
        stripped = line.strip()
        indent = len(line) - len(line.lstrip("\t"))
        if indent > 0:
            while body_stack and indent < body_stack[-1]:
                body_stack.pop()
            while loop_stack and indent < loop_stack[-1][0]:
                loop_stack.pop()
        elif stripped and not stripped.startswith("#") and not _RE_TOP_LEVEL_DECL.match(line):
            pass  # колонка 0 внутри открытого тела: тело не закрываем, DEDENT_TO_ZERO ниже
        else:
            while body_stack:
                body_stack.pop()
            while loop_stack:
                loop_stack.pop()
        if _RE_BLOCK_OPENER.match(line) and line.rstrip().endswith(":"):
            body_stack.append(indent + 1)
        mf = _RE_FOR_VAR.match(line)
        if mf:
            loop_stack.append((indent + 1, mf.group(1)))
        # DEDENT_TO_ZERO
        if body_stack and stripped and not line[0].isspace() and not stripped.startswith("#") and not _RE_TOP_LEVEL_DECL.match(line):
            findings.append({"file": rel, "line": i, "rule": "DEDENT_TO_ZERO",
                             "message": "строка кода на колонке 0 внутри тела func/for/if (dedent-to-zero): тело блока обязано начинаться с табуляции",
                             "fix": "сдвинуть строку на 1 таб вправо; после программной вставки проверять grep -n '^[a-z]'" })
        # FOR_VAR_SHADOW
        mv = _RE_VAR_DECL.match(line)
        if mv and any(v == mv.group(1) for _, v in loop_stack):
            findings.append({"file": rel, "line": i, "rule": "FOR_VAR_SHADOW",
                             "message": f"повторный 'var {mv.group(1)}' внутри тела 'for {mv.group(1)} in' (уровень {loop_stack[-1][0]})",
                             "fix": f"удалить строку 'var {mv.group(1)}' - for-var объявляет переменную сам"})
        # FOREIGN_SYNTAX
        if not stripped.startswith("#"):
            if _RE_NIL.search(line):
                findings.append({"file": rel, "line": i, "rule": "FOREIGN_SYNTAX",
                                 "message": "nil вместо null в GDScript (допустим только null)",
                                 "fix": "nil -> null"})
            for fn in _FOREIGN_FUNC_NAMES:
                if re.search(r"\b" + fn + r"\s*\(", line):
                    target = "cos()" if fn == "cosf" else "sin()" if fn == "sinf" else "absf()"
                    findings.append({"file": rel, "line": i, "rule": "FOREIGN_SYNTAX",
                                     "message": f"C-функция '{fn}()' вместо GDScript {target}",
                                     "fix": f"{fn}() -> {target} (Godot 4: C-функций нет)"})
        # STATIC_ON_PRELOAD: OwnClassName.new() в собственном файле / Const.has_method() на preload-константе
        if own_class and ".new(" in line and re.search(r"\b" + re.escape(own_class) + r"\.new\s*\(", line):
            findings.append({"file": rel, "line": i, "rule": "STATIC_ON_PRELOAD",
                             "message": f"'{own_class}.new()' внутри файла с class_name {own_class}",
                             "fix": f"preload('res://...{own_class}.gd').new() - экземпляр, не класс"})
        if local_preloads and ".has_method(" in line:
            for nm in sorted(local_preloads):
                if re.search(r"\b" + re.escape(nm) + r"\.has_method\s*\(", line):
                    findings.append({"file": rel, "line": i, "rule": "STATIC_ON_PRELOAD",
                                     "message": f"'{nm}.has_method()' на preload-константе GDScript-класса",
                                     "fix": f"has_method() на экземпляре: var {nm}_inst = {nm}.new(); {nm}_inst.has_method(...)"})
                    break
        mfn = _RE_FUNC_DECL.match(line)
        if mfn and mfn.group(1) == "_process":
            process_decl_line = line
            process_decl_lineno = i
    # SCENETREE_PROCESS_BOOL
    if extends_class == "SceneTree" and process_decl_line is not None and "-> bool" not in process_decl_line:
        findings.append({"file": rel, "line": process_decl_lineno, "rule": "SCENETREE_PROCESS_BOOL",
                         "message": "в extends SceneTree метод _process объявлен без '-> bool'",
                         "fix": "func _process(delta: float) -> bool:"})
    return findings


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
    rel = str(Path(path).resolve().relative_to(resolve_project_root())) if Path(path).resolve().is_relative_to(resolve_project_root()) else path
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""
    five = _five_checks(text, rel)
    print(f"  five-rule findings (TASK-057): {len(five)}")
    for f in five[:15]:
        print(f"    [{f['rule']}] {f['file']}:{f['line']} {f['message']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
