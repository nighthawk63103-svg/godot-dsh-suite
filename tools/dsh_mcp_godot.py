#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dsh_mcp_godot.py - локальный MCP-сервер (stdio JSON-RPC) и CLI-утилита
статического аудита Godot-проекта DeepSeek Harness (DSH).

Режимы:
  * CLI:  --audit [path] | --bugs | --search "запрос" | --fix <file.gd> |
          --lesson "текст" | --selftest | --mcp
  * MCP:  stdio JSON-RPC 2.0 (newline-delimited), инструменты:
          godot_static_audit, read_latest_game_bugs, search_lore_and_kb

Правила: 03_TECHNICAL_ARCHITECTURE/KNOWLEDGE_BASE/01_GODOT4_PITFALLS.md (п.4, п.7),
04_LESSONS_LEARNED.md (TASK-037-fix1/fix2, TASK-033-fix4).
Покрытие пакета: копируется в каждый новый проект (05_DEVELOPMENT_BLUEPRINT.md, п.3).
Оптимизация: один проход по каждому файлу (чтение .gd один раз), ~0.1 c на GAME/.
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
from typing import Any, Dict, List, Optional, Tuple


def _godot_headless_cmd(project_root):
    """Команда реального парсера движка (опционально; только если движок доступен в системе)."""
    godot = shutil.which("godot")
    if godot:
        return [godot, "--headless", "--path", str(project_root), "--quit"]
    flatpak = shutil.which("flatpak")
    if flatpak:
        return [flatpak, "run", "org.godotengine.Godot", "--headless", "--path", str(project_root), "--quit"]
    return None


_RE_ENGINE_PARSE = re.compile(r"(?i:parse error|parse error|script error)")
_RE_ENGINE_FILELINE = re.compile(r"res://([^:]+):(\d+)")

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
    cands = list(here.parents[:6]) + [Path.cwd()] + list(Path.cwd().parents[:4])
    for cand in cands:
        if isinstance(cand, Path) and (cand / "GAME").is_dir() and (cand / "03_TECHNICAL_ARCHITECTURE").is_dir():
            return cand
    return here.parents[2]


ROOT = resolve_project_root()
GAME_DIR = ROOT / "GAME"
LOG_DIR = ROOT / "06_PRODUCTION" / "orchestrator" / "logs"
LORE_DIRS = [
    ROOT / "02_WORLD_DESIGN",
    ROOT / "03_TECHNICAL_ARCHITECTURE" / "KNOWLEDGE_BASE",
]
LESSONS_FILE = ROOT / "03_TECHNICAL_ARCHITECTURE" / "KNOWLEDGE_BASE" / "04_LESSONS_LEARNED.md"

RULES = {
    "VAR_INFERRED": "var x := из нетипизированного Variant (INFERRED_DECLARATION 4.8): заменить на 'var x = ...' или явный тип (01_GODOT4_PITFALLS п.4)",
    "DEPRECATED_API": "устаревший API Godot 4.8 (has_tree / billboard_mode / initial_speed_min/max / initial_scale_min/max)",
    "DUPLICATE_CLASS_NAME": "class_name объявлен более чем в одном файле (глобальная регистрация дублируется)",
    "SPACE_INDENT": "пробельный отступ вместо табуляции (ведущая группа из 4+ пробелов)",
    "MIXED_INDENT": "смешанный отступ (табы + пробелы) в начале строки",
    "BRACKET_BALANCE": "несбалансированные скобки () [] {} вне строк и комментариев",
    "LOAD_STEPS_MISMATCH": "load_steps в .tscn != 1 + ext_resource + sub_resource",
    "LOAD_STEPS_MISSING": "в .tscn отсутствует load_steps",
    "MODULATE_ON_NODE3D": "свойство modulate есть только у CanvasItem (2D/Control); у Node3D/CharacterBody3D его нет - обращение даёт Parse Error в Godot 4.8",
    "LABEL3D_FONT_COLOR": "присваивание font_color у Label3D невалидно - в Godot 4 цвет текста задаётся через modulate (свойства font_color нет; клик по узлу даёт Invalid set index 'font_color'); пиши modulate = Color(...) (01_GODOT4_PITFALLS п.8, урок TASK-048-label3d)",

    "MISSING_PRELOAD_CONST": "class_name из другого .gd упомянут в теле файла без локального const X = preload(\"res://...X.gd\") в начале файла (глобальная регистрация может не успеть при загрузке скрипта; preload парсится в один проход, до class_name)",
    "ENGINE_PARSE_ERROR": "реальный парсер движка (godot --headless --path . --quit / flatpak) сообщил Parse Error / SCRIPT ERROR в .gd/.tscn/.tres - синтаксис сломан правкой строками (урок TASK-046-parse)",
    "AUDIOSERVER_GET_BUS_MUTE": "AudioServer.get_bus_mute() не существует в Godot 4.8 - используй AudioServer.is_bus_mute()",
    "TRES_MISSING_EXT_RESOURCE": "в .tres-ресурсе со script_class отсутствует секция [ext_resource] со ссылкой на скрипт (урок: байки bylichka_group_b/c - Parse Error Unexpected end of file после патча заголовка; нужен живой путь скрипта + [resource] без лишней строки uid=)",
    "TRES_MISSING_RESOURCE": "в .tres отсутствует секция [resource] с полями ресурса",
    "TRES_STRAY_UID_LINE": "в .tres лишняя строка uid= после заголовка [gd_resource] - Godot 4.8 даёт Parse Error Unexpected end of file; uid пишется только внутри заголовка",
    "TSCN_NODE_AS_SUBRESOURCE": "[sub_resource type=\"ТипУзла\"] в .tscn невалиден: NavigationAgent3D/Node3D/MeshInstance3D/CollisionShape3D и другие типы УЗЛОВ нельзя создать как sub_resource (это не ресурсы - Godot: 'Can't create sub resource of type ... as it's not a resource type'); объяви тип секцией [node name=\"...\" type=\"ТипУзла\" parent=\".\"] и пересчитай load_steps = 1 + ext_resource + sub_resource (урок TASK-047)",
    "EXTENDS_UNPRELOADED_CLASS": "extends ИмяКласса (голый идентификатор) в .gd вместо пути к скрипту: class_name ИмяКласса из другого файла может не успеть зарегистрироваться при парсинге - Godot даёт 'Could not find base class' (EnemyBoss.gd:1); пиши extends \"res://путь/ИмяКласса.gd\" или добавь const ИмяКласса = preload(\"res://путь/ИмяКласса.gd\") в начало файла (урок TASK-047)",
    "DEDENT_TO_ZERO": "строка кода на колонке 0 внутри тела func/for/if (dedent-to-zero): тело блока обязано начинаться с табуляции; после программной вставки строки в тело проверять grep -n '^[a-z]' (на колонке 0 только extends/const/var/func/@onready/class_name/signal/enum/static) - Godot показывает только первый сбой отступа, post_write_guard (changed=False) этот класс не ловит (урок TASK-053/054)",
    "FOREIGN_SYNTAX": "чужеродный синтаксис в .gd: nil вместо null (GDScript: только null), C-функции cosf()/sinf()/fabs() вместо cos()/sin()/absf() - Parse Error \"Function not found\" (урок TASK-054: player.gd:326 cosf(deg_to_rad(...)))",
    "FOR_VAR_SHADOW": "повторное объявление var x внутри тела цикла for x in ... - for-var объявляет переменную сам, дубликат даёт Parse Error \"duplicate variable\" (урок TASK-054: player.gd:98 var _seen после for-var seen); лишнюю строку var x удалить, не переименовывать цикл",
    "STATIC_ON_PRELOAD": "OwnClassName.new() внутри файла с class_name OwnClassName и Const.has_method(...) на preload-константе GDScript-класса: конструктор/методы класса не резолвятся на самом классе при парсинге - Parse Error \"Function not found\" (урок TASK-052: ChancelleryStyleScript.has_method(\"new\"), EnemyConfig.gd:100); new()/has_method() вызывать на экземпляре (preload(...).new()), не на классе/константе",
    "SCENETREE_PROCESS_BOOL": "в скриптах extends SceneTree метод _process обязан быть объявлен с возвращаемым типом -> bool (урок TASK-052: auto_smoke.gd:29 func _process(delta: float) -> bool); без -> bool - Parse Error в авто-дыме SceneTree без .tscn",
}

_DEPRECATED_PATTERNS = [
    "has_tree(",
    "billboard_mode",
    "initial_speed_min",
    "initial_speed_max",
    "initial_scale_min",
    "initial_scale_max",
]

_RE_VAR_INFERRED = re.compile(r"^[ \t]*var\s+[A-Za-z_][A-Za-z0-9_]*\s*:=")
_RE_CLASS_NAME = re.compile(r"^[ \t]*class_name\s+([A-Za-z_][A-Za-z0-9_]*)")
_RE_LOAD_STEPS = re.compile(r"load_steps=([0-9]+)")
_RE_EXT_RES = re.compile(r"^\s*\[ext_resource", re.MULTILINE)
_RE_SUB_RES = re.compile(r"^\s*\[sub_resource", re.MULTILINE)
_RE_GD_SCENE = re.compile(r"^\[gd_scene", re.MULTILINE)
_RE_GD_RESOURCE = re.compile(r"^\[gd_resource", re.MULTILINE)
_RE_RES_HEADER = re.compile(r"^\[gd_(scene|resource)[^\n]*", re.MULTILINE)

RULES["TRES_MISSING_HEADER"] = "в .tres отсутствует заголовок [gd_resource ...] (формат Godot 4.4: uid= отдельной строкой не заменяет заголовок; нужен [gd_resource type=... load_steps=N])"
RULES["DUPLICATE_FUNC_NAME"] = "дубликат func name( в одном .gd: Godot 4 даёт Parse Error «has the same name as a previously declared function» — объединить тела или переименовать дубликат (урок TASK-042-dupfunc)"
RULES["PACKED_STRING_ARRAY_VARIADIC"] = "PackedStringArray со строковыми аргументами без [] - конструктор Godot 4 принимает Array, а не variadic-строки; писать PackedStringArray с массивом в квадратных скобках (урок TASK-042-packed)"
RULES['OBJECT_GET_TWO_ARGS'] = ".get(ключ, значение_по_умолчанию) с двумя аргументами на не-словаре (объект/узел/ресурс): в Godot 4.8 у Object.get() максимум 1 аргумент (Too many arguments for function get()); на Dictionary.get(key, default) два аргумента валидны - проверь тип приёмника (01_GODOT4_PITFALLS п.4, урок TASK-049-get2args)"


def _collect_tres_files(root: Path, target: Optional[Path]) -> List[Path]:
    if target is not None:
        if target.is_file() and target.suffix == ".tres":
            return [target]
        if target.is_dir():
            out: List[Path] = []
            for r, _d, fs in os.walk(target):
                for fn in fs:
                    p = Path(r) / fn
                    if p.suffix == ".tres":
                        out.append(p)
            return out
        return []
    out = []
    for r, dirs, fs in os.walk(root / "GAME"):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", ".godot")]
        for fn in fs:
            p = Path(r) / fn
            if p.suffix == ".tres":
                out.append(p)
    return out


def _detect_script_class(text: str) -> str:
    m = re.search(r'script_class="([^"]+)"', text)
    return m.group(1) if m else ""


def _uid_value(text: str) -> str:
    m = re.search(r'^uid="([^"]+)"', text, re.MULTILINE)
    return m.group(1) if m else ""


def fix_load_steps_file(path: str, write_back: bool = True) -> Dict[str, Any]:
    """Пересчитывает load_steps = 1 + ext_resource + sub_resource в .tscn/.tres.
    Для .tres без заголовка [gd_resource] и первой строкой uid=... собирает корректный
    заголовок [gd_resource type="Resource" script_class="..." load_steps=N format=3 uid="..."]."""
    p = Path(path).resolve() if os.path.isabs(path) else (ROOT / path).resolve()
    if p.suffix not in (".tscn", ".tres"):
        return {"ok": False, "error": "файл не .tscn/.tres: " + str(p)}
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return {"ok": False, "error": "не читается: " + str(e)}
    ext_n = len(_RE_EXT_RES.findall(text))
    sub_n = len(_RE_SUB_RES.findall(text))
    expected = 1 + ext_n + sub_n
    lines = text.splitlines()
    changed = False
    rule = None
    detail = None
    header_idx = -1
    for i, ln in enumerate(lines):
        if ln.startswith("[gd_scene") or ln.startswith("[gd_resource"):
            header_idx = i
            break
    if header_idx >= 0:
        ln = lines[header_idx]
        m = _RE_LOAD_STEPS.search(ln)
        if m:
            actual = int(m.group(1))
            if actual != expected:
                lines[header_idx] = _RE_LOAD_STEPS.sub("load_steps=%d" % expected, ln)
                changed = True
                rule = "LOAD_STEPS_MISMATCH"
                detail = "load_steps=%d -> %d" % (actual, expected)
        else:
            tag = "[gd_scene" if ln.startswith("[gd_scene") else "[gd_resource"
            lines[header_idx] = ln.rstrip() + " load_steps=%d" % expected
            changed = True
            rule = "LOAD_STEPS_MISSING"
            detail = "добавлен load_steps=%d в %s" % (expected, tag)
    elif p.suffix == ".tres" and lines and lines[0].startswith('uid="'):
        script_class = _detect_script_class(text)
        uid = _uid_value(text)
        header = '[gd_resource type="Resource"'
        if script_class:
            header += ' script_class="%s"' % script_class
        header += ' load_steps=%d format=3' % expected
        if uid:
            header += ' uid="%s"' % uid
        header += "]"
        lines.insert(0, header)
        changed = True
        rule = "LOAD_STEPS_MISSING"
        detail = "добавлен заголовок [gd_resource ... load_steps=%d] (tres без заголовка)" % expected
    if not changed:
        return {"ok": True, "file": _rel(p), "changed": False, "rule": None, "detail": None}
    if write_back:
        try:
            p.write_text("\n".join(lines), encoding="utf-8")
        except OSError as e:
            return {"ok": False, "error": "не записывается: " + str(e)}
    audit = godot_static_audit(target=str(p))
    return {"ok": True, "file": _rel(p), "changed": True, "rule": rule, "detail": detail,
            "audit_findings": audit["findings_count"], "audit": audit}


def fix_load_steps(project_root: Optional[str] = None, target: Optional[str] = None) -> Dict[str, Any]:
    root = Path(project_root).resolve() if project_root else ROOT
    p = Path(target).resolve() if target and os.path.isabs(target) else (root / target) if target else (root / "GAME")
    files = _collect_tscn_files(root, p) + _collect_tres_files(root, p)
    results: List[Dict[str, Any]] = []
    changed = 0
    for fp in files:
        res = fix_load_steps_file(str(fp), write_back=True)
        results.append(res)
        if res.get("changed"):
            changed += 1
    return {"ok": True, "tool": "fix_load_steps", "root": str(root), "target": str(p),
            "files": len(results), "changed": changed, "results": results}
_RE_LEADING_SPACES = re.compile(r"^( {4,})")
_RE_MIXED_INDENT = re.compile(r"^(\t+)( +)")
_RE_STRING_OR_COMMENT = re.compile(r'''#.*$|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|\$(?:"[^"]*"|'[^']*')''', re.MULTILINE)
_RE_FIX_VAR = re.compile(r"^(\s*var\s+[A-Za-z_][A-Za-z0-9_]*)\s*:=\s*")
_RE_EXTENDS = re.compile(r"^[ \t]*extends\s+([A-Za-z_][A-Za-z0-9_]*)", re.MULTILINE)
_RE_SUB_RES_TYPE = re.compile(r"^\s*\[sub_resource\s+type=\"([^\"]+)\"", re.MULTILINE)
# Типы, которые являются УЗЛАМИ (Node), а не ресурсами: их нельзя писать в [sub_resource type="..."]
# (урок TASK-047: NavigationAgent3D внутри [sub_resource] даёт 'Can't create sub resource of type ... as it's not a resource type')
_NODE_TYPE_NAMES = {
    "Node", "Node2D", "Node3D", "CanvasItem", "Control", "BaseButton", "Button", "Label", "Panel",
    "PanelContainer", "VBoxContainer", "HBoxContainer", "CenterContainer", "MarginContainer", "ScrollContainer",
    "TextureRect", "ColorRect", "LineEdit", "TextEdit", "Tree", "ItemList", "Slider", "SpinBox", "ProgressBar",
    "CheckBox", "CheckButton", "RadioButton", "MenuButton", "PopupMenu", "Window", "SubViewport", "Viewport",
    "CharacterBody3D", "CharacterBody2D", "StaticBody3D", "StaticBody2D", "RigidBody3D", "RigidBody2D",
    "Area3D", "Area2D", "CollisionShape3D", "CollisionShape2D", "CollisionPolygon3D", "CollisionPolygon2D",
    "MeshInstance3D", "MeshInstance2D", "Sprite3D", "Sprite2D", "Label3D", "Camera3D", "Camera2D",
    "DirectionalLight3D", "OmniLight3D", "SpotLight3D", "WorldEnvironment", "GridMap",
    "Path3D", "Path2D", "NavigationAgent3D", "NavigationAgent2D", "NavigationRegion3D", "NavigationRegion2D",
    "NavigationObstacle3D", "NavigationObstacle2D", "AnimationPlayer", "AnimationTree", "AnimationPlayer2D",
    "AnimationTree2D", "Timer", "AudioStreamPlayer", "AudioStreamPlayer2D", "AudioStreamPlayer3D",
    "RayCast3D", "RayCast2D", "VisibilityNotifier3D", "VisibilityNotifier2D", "GPUParticles3D", "GPUParticles2D",
    "CPUParticles3D", "CPUParticles2D", "VehicleBody3D", "Wheel3D", "Skeleton3D", "BoneAttachment3D",
    "MultiMeshInstance3D", "MultiMeshInstance2D", "ReflectionProbe", "Decal", "LightmapGI", "LightmapProbe",
    "OccluderInstance3D", "NoiseGenerator2D", "PhysicsBody3D", "PhysicsBody2D",
    "CollisionObject3D", "CollisionObject2D", "GeometryInstance3D", "VisualInstance3D", "Node3DShadow",
}
# Базовые классы движка, которые можно писать голым идентификатором в `extends` (без пути к скрипту)
_ENGINE_BASE_CLASSES = {
    "Node", "Node2D", "Node3D", "CanvasItem", "Control", "BaseButton", "Button", "Label", "Panel",
    "PanelContainer", "VBoxContainer", "HBoxContainer", "CenterContainer", "MarginContainer", "ScrollContainer",
    "TextureRect", "ColorRect", "LineEdit", "TextEdit", "Tree", "ItemList", "Slider", "SpinBox", "ProgressBar",
    "CheckBox", "CheckButton", "RadioButton", "MenuButton", "PopupMenu", "Window", "SubViewport", "Viewport",
    "CharacterBody3D", "CharacterBody2D", "StaticBody3D", "StaticBody2D", "RigidBody3D", "RigidBody2D",
    "Area3D", "Area2D", "CollisionShape3D", "CollisionShape2D", "CollisionPolygon3D", "CollisionPolygon2D",
    "MeshInstance3D", "MeshInstance2D", "Sprite3D", "Sprite2D", "Label3D", "Camera3D", "Camera2D",
    "DirectionalLight3D", "OmniLight3D", "SpotLight3D", "WorldEnvironment", "Environment", "GridMap",
    "Path3D", "Path2D", "NavigationAgent3D", "NavigationAgent2D", "NavigationRegion3D", "NavigationRegion2D",
    "AnimationPlayer", "AnimationTree", "Timer", "AudioStreamPlayer", "AudioStreamPlayer2D", "AudioStreamPlayer3D",
    "RayCast3D", "RayCast2D", "VisibilityNotifier3D", "VisibilityNotifier2D",
    "GPUParticles3D", "GPUParticles2D", "CPUParticles3D", "CPUParticles2D",
    "VehicleBody3D", "Skeleton3D", "BoneAttachment3D", "MultiMeshInstance3D", "MultiMeshInstance2D",
    "ReflectionProbe", "Decal", "LightmapGI", "OccluderInstance3D",
    "Resource", "RefCounted", "Object", "Variant", "String", "int", "float", "bool", "Array", "Dictionary",
    "PackedStringArray", "PackedInt32Array", "PackedFloat32Array", "PackedVector3Array", "PackedByteArray",
    "PhysicsBody3D", "PhysicsBody2D", "CollisionObject3D", "CollisionObject2D", "GeometryInstance3D",
    "VisualInstance3D", "Shape3D", "Shape2D", "Mesh", "Material", "Texture2D", "Texture", "Shader",
    "Curve", "Gradient", "AudioStream", "Theme", "StyleBox", "Font", "InputEvent", "InputEventKey",
    "CanvasLayer", "Node2DShadow", "TileMap", "TileMapLayer", "YSort", "Camera2DShadow",
    "SceneTree", "EditorPlugin", "EditorScript", "GLTFDocument", "GLTFState", "PackedScene",
}
_ENGINE_BASE_CLASSES |= {"Node3DShadow"}

_RE_MODULATE_SELF = re.compile(r"^[ \t]*\bmodulate\b\s*[=.]")
_RE_FONT_COLOR = re.compile("font_color[ =]+")
_RE_AUDIO_GET_MUTE = re.compile(r"AudioServer\.get_bus_mute\s*\(")
_RE_CONST_ENUM_LINE = re.compile(r"^[ \t]*(const|enum)\b")
_RE_PRELOAD_CONST_NAME = re.compile(r"const\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*preload\s*\(")
_RE_FUNC_DECL = re.compile(r"^[ \t]*(?:static\s+)?func\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")
# TASK-057: 5 новых проверок пре-компилятора
_RE_TOP_LEVEL_DECL = re.compile(r"^[ \t]*(extends|const|var|func|@onready|class_name|signal|enum|static|class)\b")
_RE_BLOCK_OPENER = re.compile(r"^[ \t]*(?:static\s+)?(?:func|for|if|elif|else|while|match|class)\b")
_RE_FOR_VAR = re.compile(r"^[ \t]*for\s+([A-Za-z_][A-Za-z0-9_]*)\s+in\b")
_RE_VAR_DECL = re.compile(r"^[ \t]*var\s+([A-Za-z_][A-Za-z0-9_]*)\b")
_RE_NIL = re.compile(r"\bnil\b")
_FOREIGN_FUNC_NAMES = ("cosf", "sinf", "fabs")
_RE_HAS_METHOD_CALL = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\.has_method\s*\(")
_RE_PACKED_VARIADIC = re.compile(r"PackedStringArray\s*\(\s*[\"\']")
_CANVAS_ITEM_EXTENDS = {"CanvasItem", "Control", "Node2D", "Label3D", "Sprite2D", "Line2D", "Polygon2D", "TouchScreenButton", "CenterContainer", "PanelContainer", "VBoxContainer", "HBoxContainer", "MarginContainer", "ScrollContainer", "TextureRect", "ColorRect", "Label", "Button", "Panel"}

_RE_OBJECT_GET_LINE = '.get('

def _count_get_args_text(code, start):
    depth, args, i, n = 0, 1, start, len(code)
    while i < n:
        c = code[i]
        if c == '(':
            depth += 1
        elif c == ')':
            if depth == 0:
                return args
            depth -= 1
        elif c == ',' and depth == 0:
            args += 1
        i += 1
    return None

def _dict_names_on_line(line):
    names = set()
    var_name = None
    if 'var ' in line:
        rest = line.split('var ', 1)[1].lstrip()
        cand = rest.split(None, 1)[0] if rest else ''
        cand = cand.strip(':= ,')
        if cand.isidentifier():
            var_name = cand
    if ': Dictionary' in line and var_name:
        names.add(var_name)
    if '= Dictionary()' in line and var_name:
        names.add(var_name)
    if ' as Dictionary' in line:
        if var_name:
            names.add(var_name)
        cand = line.split(' as Dictionary', 1)[0].split()
        if cand:
            nm = cand[-1].strip('= ,')
            if nm.isidentifier():
                names.add(nm)
    if ' is Dictionary' in line:
        for _d in re.findall(r'(\w+)\s+is\s+Dictionary', line):
            if _d.isidentifier():
                names.add(_d)
        if var_name:
            names.add(var_name)
    if '= {' in line and var_name:
        names.add(var_name)
    # Именованные параметры функций/аргументы с явной аннотацией : Dictionary (func f(x: Dictionary, ...)).
    for _p in re.findall(r'(\w+)\s*:\s*Dictionary', line):
        names.add(_p)
    # Переменные цикла for x in Y: считаем словарём, только если тело guard'а `x is Dictionary` встречается в файле (обрабатывается построчно до .get) или итерируемое имя уже известно как словарь.
    _fl = re.match(r'^[ \t]*for[ \t]+(\w+)[ \t]+in[ \t]+(\w+)', line)
    if _fl and _fl.group(1).isidentifier() and _fl.group(2) in names:
        names.add(_fl.group(1))
    return names



def _strip_code(s: str) -> str:
    """Убирает комментарии и строковые литералы для проверки баланса скобок."""
    return _RE_STRING_OR_COMMENT.sub(" ", s)


def _rel(p: Path) -> str:
    try:
        return str(p.relative_to(ROOT))
    except ValueError:
        return str(p)


def _res_path(rel: str) -> str:
    """GAME/scripts/x.gd -> res://scripts/x.gd (путь для preload в GDScript)."""
    if rel.startswith("GAME/"):
        return "res://" + rel[len("GAME/"):]
    return "res://" + rel


def _collect_gd_files(root: Path, target: Optional[Path]) -> List[Path]:
    if target is not None:
        if target.is_file() and target.suffix == ".gd":
            return [target]
        if target.is_dir():
            out: List[Path] = []
            for r, _d, fs in os.walk(target):
                for fn in fs:
                    p = Path(r) / fn
                    if p.suffix == ".gd":
                        out.append(p)
            return out
        return []
    out = []
    for r, dirs, fs in os.walk(root / "GAME"):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", ".godot")]
        for fn in fs:
            p = Path(r) / fn
            if p.suffix == ".gd":
                out.append(p)
    return out


def _collect_tscn_files(root: Path, target: Optional[Path]) -> List[Path]:
    if target is not None:
        if target.is_file() and target.suffix == ".tscn":
            return [target]
        if target.is_dir():
            out: List[Path] = []
            for r, _d, fs in os.walk(target):
                for fn in fs:
                    p = Path(r) / fn
                    if p.suffix == ".tscn":
                        out.append(p)
            return out
        return []
    out = []
    for r, dirs, fs in os.walk(root / "GAME"):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", ".godot")]
        for fn in fs:
            p = Path(r) / fn
            if p.suffix == ".tscn":
                out.append(p)
    return out


# --------------------------------------------------------------------------
# Аудит (один проход на файл)
# --------------------------------------------------------------------------

def godot_static_audit(project_root: Optional[str] = None, target: Optional[str] = None, engine_parse: bool = False) -> Dict[str, Any]:
    t0 = time.perf_counter()
    root = Path(project_root).resolve() if project_root else ROOT
    findings: List[Dict[str, Any]] = []
    emitted_dup_names: set = set()
    scanned = {"gd": 0, "tscn": 0, "tres": 0}

    files_gd = _collect_gd_files(root, Path(target).resolve() if target and os.path.isabs(target) else (root / target) if target else None)
    files_tscn = _collect_tscn_files(root, Path(target).resolve() if target and os.path.isabs(target) else (root / target) if target else None)
    files_tres = _collect_tres_files(root, Path(target).resolve() if target and os.path.isabs(target) else (root / target) if target else None)

    # 1) .gd - один проход: class_name реестр + построчные проверки + баланс скобок
    class_names: Dict[str, List[str]] = {}
    for p in files_gd:
        rel = _rel(p)
        scanned["gd"] += 1
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            findings.append({"file": rel, "line": 0, "rule": "BRACKET_BALANCE",
                             "message": "не удалось прочитать файл", "fix": None})
            continue
        own_class = ""
        for m in _RE_CLASS_NAME.finditer(text):
            name = m.group(1)
            class_names.setdefault(name, []).append(rel)
            own_class = name
        extends_class = ""
        mext = _RE_EXTENDS.search(text)
        if mext:
            extends_class = mext.group(1)
        local_preloads = set(_RE_PRELOAD_CONST_NAME.findall(text))
        lines = text.splitlines()
        extends_line = 0
        for _li, _ln in enumerate(lines, start=1):
            if _RE_EXTENDS.match(_ln):
                extends_line = _li
                break
        # Антипаттерн 4: extends ИмяКласса (голый идентификатор) вместо пути к скрипту -
        # class_name из другого файла может не успеть зарегистрироваться при парсинге ('Could not find base class').
        if extends_class and extends_class not in _ENGINE_BASE_CLASSES and extends_class != own_class:
            _decl = class_names.get(extends_class, ["неизвестный файл"])[0]
            findings.append({"file": rel, "line": extends_line or 1, "rule": "EXTENDS_UNPRELOADED_CLASS",
                             "message": RULES["EXTENDS_UNPRELOADED_CLASS"] + f": '{extends_class}' (class_name объявлен в {_decl})",
                             "fix": 'заменить на extends "' + _res_path(_decl) + '" ИЛИ добавить const ' + extends_class + ' = preload("' + _res_path(_decl) + '") в начало файла'})
        in_const_block = False
        func_names: Dict[str, int] = {}
        dict_names = set()
        # TASK-057: стеки тел (DEDENT_TO_ZERO) и for-var (FOR_VAR_SHADOW) + _process (SCENETREE_PROCESS_BOOL)
        body_stack: List[int] = []
        loop_stack: List[Tuple[int, str]] = []
        process_decl_line: Optional[str] = None
        process_decl_lineno = 0
        for i, line in enumerate(lines, start=1):
            dict_names |= _dict_names_on_line(line)
            stripped = line.strip()
            indent = len(line) - len(line.lstrip("\t"))
            if indent > 0:
                while body_stack and indent < body_stack[-1]:
                    body_stack.pop()
                while loop_stack and indent < loop_stack[-1][0]:
                    loop_stack.pop()
            elif stripped and not stripped.startswith("#") and not _RE_TOP_LEVEL_DECL.match(line):
                pass  # колонка 0 внутри открытого тела: тело НЕ закрываем (строка принадлежит сломанному телу), DEDENT_TO_ZERO ниже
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
            if stripped.startswith("const ") and "=" in stripped:
                in_const_block = True
            if not in_const_block and _RE_VAR_INFERRED.match(line):
                findings.append({"file": rel, "line": i, "rule": "VAR_INFERRED",
                                 "message": RULES["VAR_INFERRED"],
                                 "fix": "var x = ... или явный тип var x: Type = ..."})
            for pat in _DEPRECATED_PATTERNS:
                if pat in line:
                    findings.append({"file": rel, "line": i, "rule": "DEPRECATED_API",
                                     "message": f"{RULES['DEPRECATED_API']}: '{pat}'",
                                     "fix": "см. 01_GODOT4_PITFALLS п.7 (billboard = BaseMaterial3D.BILLBOARD_ENABLED; initial_velocity_min/max; scale_min/max)"})
                    break
            msp = _RE_LEADING_SPACES.match(line)
            if msp:
                findings.append({"file": rel, "line": i, "rule": "SPACE_INDENT",
                                 "message": f"ведущий отступ из {len(msp.group(1))} пробелов вместо табуляции",
                                 "fix": "заменить каждые 4 пробела на табуляцию (post_write_guard.py)"})
            mmx = _RE_MIXED_INDENT.match(line)
            if mmx:
                findings.append({"file": rel, "line": i, "rule": "MIXED_INDENT",
                                 "message": "смешанный отступ (табы + пробелы)",
                                 "fix": "оставить только табуляцию"})
            mfn = _RE_FUNC_DECL.match(line)
            if mfn:
                fname = mfn.group(1)
                if fname in func_names:
                    findings.append({"file": rel, "line": i, "rule": "DUPLICATE_FUNC_NAME",
                                     "message": RULES["DUPLICATE_FUNC_NAME"] + f": 'func {fname}(' повторное объявление (первое на строке {func_names[fname]})",
                                     "fix": f"объединить тела или переименовать дубликат func {fname}()"})
                else:
                    func_names[fname] = i
                if fname == "_process":
                    process_decl_line = line
                    process_decl_lineno = i
            # TASK-057: 5 новых проверок пре-компилятора
            # 1) DEDENT_TO_ZERO: строка кода без табуляции внутри тела func/for/if
            if body_stack and stripped and not line[0].isspace() and not stripped.startswith("#") and not _RE_TOP_LEVEL_DECL.match(line):
                findings.append({"file": rel, "line": i, "rule": "DEDENT_TO_ZERO",
                                 "message": RULES["DEDENT_TO_ZERO"] + f": '{stripped[:80]}' (тело блока открыто на табуляции, строка на колонке 0)",
                                 "fix": "сдвинуть строку на 1 таб вправо (после программной вставки проверять grep -n '^[a-z]' внутри func)"})
            # 3) FOR_VAR_SHADOW: повторный var x внутри for x in ...
            mv = _RE_VAR_DECL.match(line)
            if mv and any(v == mv.group(1) for _, v in loop_stack):
                findings.append({"file": rel, "line": i, "rule": "FOR_VAR_SHADOW",
                                 "message": RULES["FOR_VAR_SHADOW"] + f": 'var {mv.group(1)}' внутри 'for {mv.group(1)} in' (уровень {loop_stack[-1][0]})",
                                 "fix": f"удалить строку 'var {mv.group(1)}' - for-var объявляет переменную сам, не переименовывать цикл"})
            # 2) FOREIGN_SYNTAX: nil (вместо null), cosf()/sinf()/fabs() (вместо cos()/sin()/absf())
            if not stripped.startswith("#"):
                if _RE_NIL.search(line):
                    findings.append({"file": rel, "line": i, "rule": "FOREIGN_SYNTAX",
                                     "message": RULES["FOREIGN_SYNTAX"] + f": '{stripped[:90]}'",
                                     "fix": "nil -> null; cosf()/sinf() -> cos()/sin(); fabs() -> absf() (GDScript, не C)"})
                for _fn in _FOREIGN_FUNC_NAMES:
                    if re.search(r"\b" + _fn + r"\s*\(", line):
                        findings.append({"file": rel, "line": i, "rule": "FOREIGN_SYNTAX",
                                         "message": RULES["FOREIGN_SYNTAX"] + f": '{_fn}(' - используй {'cos' if _fn == 'cosf' else 'sin' if _fn == 'sinf' else 'absf'}()",
                                         "fix": f"{_fn}() -> {'cos()' if _fn == 'cosf' else 'sin()' if _fn == 'sinf' else 'absf()'} (Godot 4: C-функций нет)"})
            # 4) STATIC_ON_PRELOAD: OwnClassName.new() в собственном файле / Const.has_method() на preload-константе
            if own_class and ".new(" in line:
                _own_new = re.search(r"\b" + re.escape(own_class) + r"\.new\s*\(", line)
                if _own_new:
                    findings.append({"file": rel, "line": i, "rule": "STATIC_ON_PRELOAD",
                                     "message": RULES["STATIC_ON_PRELOAD"] + f": '{own_class}.new()' внутри файла с class_name {own_class}",
                                     "fix": f"использовать preload('res://...{own_class}.gd').new() (экземпляр, не класс)"})
            if local_preloads and ".has_method(" in line:
                for _nm in sorted(local_preloads):
                    if re.search(r"\b" + re.escape(_nm) + r"\.has_method\s*\(", line):
                        findings.append({"file": rel, "line": i, "rule": "STATIC_ON_PRELOAD",
                                         "message": RULES["STATIC_ON_PRELOAD"] + f": '{_nm}.has_method()' на preload-константе GDScript-класса",
                                         "fix": f"has_method() вызывать на экземпляре: var {_nm}_inst = {_nm}.new(); {_nm}_inst.has_method(...)"})
                        break
            if _RE_PACKED_VARIADIC.search(line):
                findings.append({"file": rel, "line": i, "rule": "PACKED_STRING_ARRAY_VARIADIC",
                                 "message": RULES["PACKED_STRING_ARRAY_VARIADIC"] + f": '{line.strip()}'",
                                 "fix": "обернуть аргументы в квадратные скобки: PackedStringArray([\"...\"]) (урок TASK-042-packed)"})
            # Антипаттерн: font_color у Label3D - в Godot 4 цвет задаётся modulate (свойства font_color нет).
            if _RE_FONT_COLOR.search(line):
                findings.append({"file": rel, "line": i, "rule": "LABEL3D_FONT_COLOR",
                                 "message": RULES["LABEL3D_FONT_COLOR"],
                                 "fix": "заменить _label.font_color = ... на _label.modulate = ... (01_GODOT4_PITFALLS п.8)"})

            # Антипаттерн 5: .get(ключ, умолчание) с двумя аргументами на не-словаре -
            # у Object.get() в Godot 4.8 максимум 1 аргумент; Dictionary.get(key, default) валиден.
            _code_get = _strip_code(line)
            if ' is Dictionary' in _code_get:
                _gi = -1
            else:
                _gi = _code_get.find('.get(')
            while _gi >= 0:
                _before = _code_get[:_gi].rstrip()
                _toks = _before.replace('(', ' ').replace('[', ' ').replace(',', ' ').split()
                _recv = _toks[-1].rstrip('.') if _toks else ''
                _nargs = _count_get_args_text(_code_get, _gi + 5)
                if _nargs is not None and _nargs >= 2 and _recv and _recv not in ('Dictionary', 'self', 'super') and not _recv.isupper() and _recv not in dict_names and not _before.endswith('{'):
                    findings.append({'file': rel, 'line': i, 'rule': 'OBJECT_GET_TWO_ARGS',
                                     'message': RULES['OBJECT_GET_TWO_ARGS'] + f' (receiver {_recv!r}: {_code_get[_gi:_gi + 60].strip()})',
                                     'fix': 'для Dictionary оставь .get(key, default); для объектов/узлов/ресурсов - obj.get(key) или (obj.get(key) if key in obj else default) / obj.key (урок TASK-049-get2args)'})
                _gi = _code_get.find('.get(', _gi + 1)

            # Антипаттерн 1: modulate у Node3D/CharacterBody3D (есть только у CanvasItem)
            if extends_class and extends_class not in _CANVAS_ITEM_EXTENDS and _RE_MODULATE_SELF.match(line):
                findings.append({"file": rel, "line": i, "rule": "MODULATE_ON_NODE3D",
                                 "message": RULES["MODULATE_ON_NODE3D"] + f" (extends {extends_class})",
                                 "fix": "удалить присваивание modulate; скрытие - visible = false (урок TASK-038-godot48)"})
            # Антипаттерн 3: AudioServer.get_bus_mute() не существует в Godot 4.8
            if _RE_AUDIO_GET_MUTE.search(line):
                findings.append({"file": rel, "line": i, "rule": "AUDIOSERVER_GET_BUS_MUTE",
                                 "message": RULES["AUDIOSERVER_GET_BUS_MUTE"],
                                 "fix": "AudioServer.is_bus_mute(idx)"})
        # TASK-057: SCENETREE_PROCESS_BOOL - в extends SceneTree метод _process обязан быть -> bool
        if extends_class == "SceneTree" and process_decl_line is not None and "-> bool" not in process_decl_line:
            findings.append({"file": rel, "line": process_decl_lineno, "rule": "SCENETREE_PROCESS_BOOL",
                             "message": RULES["SCENETREE_PROCESS_BOOL"] + f": '{process_decl_line.strip()}' (extends SceneTree требует -> bool)",
                             "fix": "func _process(delta: float) -> bool:"})
        # Антипаттерн 2 (расширен на весь файл): class_name из другого .gd упомянут в ЛЮБОМ месте тела файла
        # без локального const X = preload("res://...X.gd") в начале файла (не только в const-инициализаторе).
        for i2, line2 in enumerate(lines, start=1):
            stripped2 = line2.strip()
            if stripped2.startswith("class_name "):
                continue
            if "preload(" in line2 or "load(" in line2:
                continue
            code2 = _strip_code(line2)
            for name, locs in class_names.items():
                if own_class and name == own_class:
                    continue
                if name in local_preloads or not locs:
                    continue
                import re as _re
                if _re.search(r"\b" + _re.escape(name) + r"\b", code2):
                    first_loc = locs[0]
                    findings.append({"file": rel, "line": i2, "rule": "MISSING_PRELOAD_CONST",
                                     "message": RULES["MISSING_PRELOAD_CONST"] + f": '{name}' (объявлен в {first_loc})",
                                     "fix": 'добавить в начало файла: const ' + name + ' = preload("' + _res_path(first_loc) + '")'})
                    break
        dup_names = {n: locs for n, locs in class_names.items() if len(locs) > 1}
        for name, locs in dup_names.items():
            if name not in emitted_dup_names and rel in locs:
                emitted_dup_names.add(name)
                findings.append({"file": rel, "line": 0, "rule": "DUPLICATE_CLASS_NAME",
                                 "message": f"class_name {name} объявлен в нескольких файлах: {locs}",
                                 "fix": "оставить class_name только в одном файле, в остальных - const X = preload(...)"})
        code = _strip_code(text)
        opens = code.count("(") + code.count("[") + code.count("{")
        closes = code.count(")") + code.count("]") + code.count("}")
        if opens != closes:
            findings.append({"file": rel, "line": 0, "rule": "BRACKET_BALANCE",
                             "message": f"открыто {opens}, закрыто {closes}",
                             "fix": "проверить незакрытую скобку в последней правленной функции"})

    # 2) .tscn - load_steps
    for p in files_tscn:
        rel = _rel(p)
        scanned["tscn"] += 1
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            findings.append({"file": rel, "line": 0, "rule": "LOAD_STEPS_MISSING",
                             "message": "не удалось прочитать файл", "fix": None})
            continue
        _check_load_steps(text, rel, findings)
        # Антипаттерн: тип УЗЛА внутри [sub_resource type="..."] (NavigationAgent3D и т.п.) - не ресурс, Godot: 'Can't create sub resource of type ... as it's not a resource type'
        for _m in _RE_SUB_RES_TYPE.finditer(text):
            _t = _m.group(1)
            if _t in _NODE_TYPE_NAMES:
                findings.append({"file": rel, "line": text[:_m.start()].count("\n") + 1, "rule": "TSCN_NODE_AS_SUBRESOURCE",
                                 "message": RULES["TSCN_NODE_AS_SUBRESOURCE"] + f": [sub_resource type=\"{_t}\"]",
                                 "fix": 'удалить секцию [sub_resource] и объявить [node name="..." type="' + _t + '" parent="."]; пересчитать load_steps = 1 + ext_resource + sub_resource'})

    # 3) .tres - load_steps (ресурсы боссов и баек, 01_GODOT4_PITFALLS / урок TASK-015)
    for p in files_tres:
        rel = _rel(p)
        scanned["tres"] += 1
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            findings.append({"file": rel, "line": 0, "rule": "LOAD_STEPS_MISSING",
                             "message": "не удалось прочитать файл", "fix": None})
            continue
        _check_load_steps(text, rel, findings)
        _check_tres_sections(text, rel, findings)

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    if engine_parse:
        cmd = _godot_headless_cmd(root)
        if cmd:
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=420, cwd=str(root))
                out = (proc.stdout or "") + "\n" + (proc.stderr or "")
                parsed = 0
                for ln in out.splitlines():
                    if _RE_ENGINE_PARSE.search(ln):
                        fm = _RE_ENGINE_FILELINE.search(ln)
                        findings.append({"file": fm.group(1) if fm else "project", "line": int(fm.group(2)) if fm else 0, "rule": "ENGINE_PARSE_ERROR",
                                         "message": "движок: " + ln.strip()[:300], "fix": "править строку из вывода движка (запуск: godot --headless --path PROJECT --quit)"})
                        parsed += 1
                engine_note = "engine_parse: ran " + " ".join(cmd) + ", parse_findings=" + str(parsed)
            except Exception as e:
                engine_note = "engine_parse: run failed: " + str(e)
        else:
            engine_note = "engine_parse: godot/flatpak org.godotengine.Godot not available - real parser run skipped"
    return {
        "ok": True,
        "tool": "godot_static_audit",
        "project_root": str(root),
        "scanned": scanned,
        "findings_count": len(findings),
        "findings": findings,
        "elapsed_ms": round(elapsed_ms, 1),
    }


def _check_tres_sections(text: str, rel: str, findings: List[Dict[str, Any]]) -> None:
    """Сверяет структуру .tres: наличие [ext_resource] (для script_class-ресурсов),
    секции [resource] и отсутствие лишней строки uid= после заголовка."""
    lines = text.splitlines()
    has_resource = any(l.strip() == '[resource]' for l in lines)
    has_ext = bool(_RE_EXT_RES.search(text))
    header_script_class = bool(_RE_RES_HEADER.search(text)) and 'script_class=' in lines[0] if lines else False
    stray_uid = any(l.startswith('uid=') for l in lines[1:])
    if not has_resource:
        findings.append({'file': rel, 'line': 0, 'rule': 'TRES_MISSING_RESOURCE',
                         'message': RULES['TRES_MISSING_RESOURCE'],
                         'fix': 'добавить секцию [resource] со всеми полями ресурса'})
    if header_script_class and not has_ext:
        findings.append({'file': rel, 'line': 0, 'rule': 'TRES_MISSING_EXT_RESOURCE',
                         'message': RULES['TRES_MISSING_EXT_RESOURCE'],
                         'fix': 'добавить [ext_resource type="Script" path="res://scripts/.../<script>.gd" id="1"] с реальным путём скрипта'})
    if stray_uid:
        findings.append({'file': rel, 'line': 2, 'rule': 'TRES_STRAY_UID_LINE',
                         'message': RULES['TRES_STRAY_UID_LINE'],
                         'fix': 'удалить строку uid= (оставить uid только в заголовке [gd_resource ... uid=...] при необходимости)'})


def _check_load_steps(text: str, rel: str, findings: List[Dict[str, Any]]) -> None:
    """Проверяет load_steps в .tscn/.tres: заголовок [gd_scene]/[gd_resource] и
    значение = 1 + ext_resource + sub_resource."""
    m = _RE_LOAD_STEPS.search(text)
    actual = int(m.group(1)) if m else None
    ext_n = len(_RE_EXT_RES.findall(text))
    sub_n = len(_RE_SUB_RES.findall(text))
    expected = 1 + ext_n + sub_n
    if actual is None:
        if not _RE_GD_SCENE.search(text) and not _RE_GD_RESOURCE.search(text):
            findings.append({"file": rel, "line": 0, "rule": "LOAD_STEPS_MISSING",
                             "message": "в файле отсутствует load_steps и заголовок [gd_scene]/[gd_resource] (tres: нужен [gd_resource ... load_steps=N])",
                             "fix": "добавить заголовок [gd_resource type=\"Resource\" script_class=\"...\" load_steps=%d format=3 uid=\"...\"]" % expected})
        else:
            findings.append({"file": rel, "line": 0, "rule": "LOAD_STEPS_MISSING",
                             "message": "в файле отсутствует load_steps (ожидалось %d = 1 + ext_resource %d + sub_resource %d)" % (expected, ext_n, sub_n),
                             "fix": "выставить load_steps = %d в заголовке [gd_scene]/[gd_resource]" % expected})
        return
    if actual != expected:
        findings.append({"file": rel, "line": 0, "rule": "LOAD_STEPS_MISMATCH",
                         "message": "load_steps=%d, ожидалось %d (1 + ext_resource %d + sub_resource %d)" % (actual, expected, ext_n, sub_n),
                         "fix": "выставить load_steps = %d в заголовке [gd_scene]/[gd_resource] (урок TASK-015)" % expected})


# --------------------------------------------------------------------------
# Чтение последней сессии логов
# --------------------------------------------------------------------------

def _tail_after_last_boot(text: str) -> List[str]:
    lines = text.splitlines()
    last_boot = -1
    for i, ln in enumerate(lines):
        if "[BOOT]" in ln:
            last_boot = i
    if last_boot >= 0:
        return lines[last_boot + 1:]
    return lines


def _is_bug_line(ln: str) -> bool:
    u = ln.upper()
    return ("ERROR" in u) or ("SCRIPT ERROR" in u) or ("[WARN_DEAD_FEATURE]" in u)


def read_latest_game_bugs(log_dir: Optional[str] = None) -> Dict[str, Any]:
    base = Path(log_dir).resolve() if log_dir else LOG_DIR
    sources = ["game_runtime.log", "last_godot_run.log"]
    bugs: List[Dict[str, Any]] = []
    missing: List[str] = []
    for name in sources:
        p = base / name
        if not p.is_file():
            missing.append(name)
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            missing.append(name + " (unreadable)")
            continue
        session_lines = _tail_after_last_boot(text)
        for i, ln in enumerate(session_lines, start=1):
            if _is_bug_line(ln):
                bugs.append({"source": name, "line": i, "text": ln.strip()})
    return {
        "ok": True,
        "tool": "read_latest_game_bugs",
        "log_dir": str(base),
        "bugs_count": len(bugs),
        "missing_logs": missing,
        "bugs": bugs,
    }


# --------------------------------------------------------------------------
# Поиск по лору и базе знаний
# --------------------------------------------------------------------------

_SEARCH_EXTS = {".md", ".txt", ".gd", ".json", ".jsonl", ".cfg", ".tscn", ".tres"}
_SEARCH_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".godot", ".pytest_cache", ".pydeps"}


def search_lore_and_kb(query: str, max_results: int = 50) -> Dict[str, Any]:
    q = query.lower().strip()
    words = [w for w in re.split(r"\s+", q) if w]
    results: List[Dict[str, Any]] = []
    if not words:
        return {"ok": True, "tool": "search_lore_and_kb", "query": query,
                "matches_count": 0, "matches": []}
    for base in LORE_DIRS:
        if not base.is_dir():
            continue
        for r, dirs, fs in os.walk(base):
            dirs[:] = [d for d in dirs if d not in _SEARCH_SKIP_DIRS]
            for fn in fs:
                p = Path(r) / fn
                if p.suffix.lower() not in _SEARCH_EXTS:
                    continue
                try:
                    text = p.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                rel = _rel(p)
                for i, line in enumerate(text.splitlines(), start=1):
                    low = line.lower()
                    tokens = re.findall(r"[A-Za-zА-Яа-я0-9_]+", low)

                    def _word_hit(w: str) -> bool:
                        if w in low:
                            return True
                        if len(w) >= 4:
                            return any(t.startswith(w) or t.startswith(w[:4]) for t in tokens)
                        return any(t.startswith(w) for t in tokens)

                    if words and all(_word_hit(w) for w in words):
                        results.append({"file": rel, "line": i, "snippet": line.strip()[:300]})
                        if len(results) >= max_results:
                            return {"ok": True, "tool": "search_lore_and_kb", "query": query,
                                    "matches_count": len(results), "matches": results}
    return {"ok": True, "tool": "search_lore_and_kb", "query": query,
            "matches_count": len(results), "matches": results}


# --------------------------------------------------------------------------
# Фикс .gd (используется post_write_guard.py)
# --------------------------------------------------------------------------


def _fix_packed_variadic_line(line: str) -> Tuple[str, bool]:
    """Оборачивает аргументы PackedStringArray("a", "b") в [...] (построчно,
    только когда сразу после '(' идёт строковый литерал и нет '[' верхнего уровня)."""
    m = re.search(r"PackedStringArray\s*\(", line)
    if not m:
        return line, False
    start = m.end()
    depth, i, n = 1, start, len(line)
    in_str = None
    while i < n and depth > 0:
        c = line[i]
        if in_str:
            if c == "\\":
                i += 2
                continue
            if c == in_str:
                in_str = None
            i += 1
            continue
        if c in ('"', "'"):
            in_str = c
            i += 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                break
        elif c == "[":
            return line, False
        i += 1
    if depth != 0:
        return line, False
    inner = line[start:i]
    if not re.search(r'["\']', inner):
        return line, False
    return line[:start] + "[" + inner + "]" + line[i:], True


def fix_gd_source(text: str) -> Tuple[str, List[str]]:
    """Заменяет ведущие группы по 4 пробела на табуляцию и чистит var x := вне const."""
    applied: List[str] = []
    out: List[str] = []
    in_const_block = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("const ") and "=" in stripped:
            in_const_block = True
        # 1) ведущие 4-пробельные группы -> табы
        new_line = re.sub(r"(?m)^(?: {4})+",
                          lambda m: "\t" * (len(m.group(0)) // 4), line)
        # 1b) PackedStringArray("a", "b") -> PackedStringArray(["a", "b"])
        pv_line, pv_changed = _fix_packed_variadic_line(new_line)
        if pv_changed:
            applied.append("PackedStringArray(args) -> PackedStringArray([args])")
            new_line = pv_line
        if new_line != line:
            applied.append("space-indent->tab")
        # 2) var x := вне const -> var x =
        if not in_const_block:
            fixed = _RE_FIX_VAR.sub(r"\g<1> = ", new_line)
            if fixed != new_line:
                applied.append("var := -> var =")
                new_line = fixed
        out.append(new_line)
    return "\n".join(out), applied


def fix_gd_file(path: str, write_back: bool = True) -> Dict[str, Any]:
    p = Path(path).resolve() if os.path.isabs(path) else (ROOT / path).resolve()
    if p.suffix != ".gd":
        return {"ok": False, "error": "файл не .gd: " + str(p)}
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return {"ok": False, "error": f"не читается: {e}"}
    new_text, applied = fix_gd_source(text)
    changed = new_text != text
    if changed and write_back:
        try:
            p.write_text(new_text, encoding="utf-8")
        except OSError as e:
            return {"ok": False, "error": f"не записывается: {e}"}
    audit = godot_static_audit(target=str(p))
    return {"ok": True, "file": _rel(p), "changed": changed,
            "applied": applied, "audit_findings": audit["findings_count"],
            "audit": audit}


def append_lesson(text: str) -> Dict[str, Any]:
    p = LESSONS_FILE
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M")
        prev = p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""
        p.write_text(prev + f"\n- dsh_tools ({stamp}): {text}\n", encoding="utf-8")
    except OSError as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "lessons_file": _rel(p)}


# --------------------------------------------------------------------------
# MCP stdio (JSON-RPC 2.0, newline-delimited)
# --------------------------------------------------------------------------

_MCP_TOOLS = [
    {"name": "godot_static_audit", "description": "godot_static_audit GAME/**/*.gd , .get(ключ, умолчание) на не-словарях (OBJECT_GET_TWO_ARGS: у Object.get() максимум 1 аргумент), GAME/**/*.tscn и GAME/**/*.tres: var := из Variant, устаревшие has_tree/billboard_mode/initial_speed_min/max и initial_scale_min/max, дубликаты class_name, дубликаты func name( в одном .gd (DUPLICATE_FUNC_NAME), PackedStringArray со строковыми аргументами без квадратных скобок (PACKED_STRING_ARRAY_VARIADIC), пробельные/смешанные отступы, баланс скобок, load_steps в .tscn/.tres (1 + ext_resource + sub_resource), структура .tres (секции [ext_resource] с живым путём скрипта для script_class-ресурсов и [resource] со всеми полями, без stray-строки uid= после заголовка; TRES_MISSING_EXT_RESOURCE/TRES_MISSING_RESOURCE/TRES_STRAY_UID_LINE), modulate у Node3D (есть только у CanvasItem), font_color у Label3D (LABEL3D_FONT_COLOR: цвет задаётся modulate), class_name в const-инициализаторе без const X = preload(...), AudioServer.get_bus_mute() -> is_bus_mute(). 5 новых проверок пре-компилятора (TASK-057): DEDENT_TO_ZERO (строка кода на колонке 0 внутри тела func/for/if), FOREIGN_SYNTAX (nil вместо null; cosf()/sinf()/fabs() вместо cos()/sin()/absf()), FOR_VAR_SHADOW (повторный var x внутри for x in ...), STATIC_ON_PRELOAD (OwnClassName.new() внутри файла с class_name и Const.has_method() на preload-константе GDScript-класса), SCENETREE_PROCESS_BOOL (в extends SceneTree метод _process обязан быть -> bool).",
     "inputSchema": {"type": "object", "properties": {"project_root": {"type": "string"}, "target": {"type": "string"}},
                     "additionalProperties": True}},
    {"name": "read_latest_game_bugs", "description": "Читает только последнюю сессию (после последнего [BOOT]) из game_runtime.log и last_godot_run.log; выводит только ERROR, SCRIPT ERROR и [WARN_DEAD_FEATURE].",
     "inputSchema": {"type": "object", "properties": {"log_dir": {"type": "string"}}, "additionalProperties": True}},
    {"name": "search_lore_and_kb", "description": "Ищет совпадения по 02_WORLD_DESIGN/ и 03_TECHNICAL_ARCHITECTURE/KNOWLEDGE_BASE/.",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}, "max_results": {"type": "number"}}, "required": ["query"], "additionalProperties": True}},
]


def _rpc_response(_id: Any, result: Any) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": _id, "result": result}, ensure_ascii=False)


def _rpc_error(_id: Any, code: int, message: str) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": _id, "error": {"code": code, "message": message}}, ensure_ascii=False)


def _dispatch(req: Dict[str, Any]) -> Optional[str]:
    method = req.get("method")
    _id = req.get("id")
    params = req.get("params") or {}
    if method == "initialize":
        return _rpc_response(_id, {"protocolVersion": "2024-11-05",
                                   "capabilities": {"tools": {}},
                                   "serverInfo": {"name": "dsh-mcp-godot", "version": "1.0.0"}})
    if method == "notifications/initialized":
        return None
    if method == "tools/list":
        return _rpc_response(_id, {"tools": _MCP_TOOLS})
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        if name == "godot_static_audit":
            res = godot_static_audit(project_root=args.get("project_root"), target=args.get("target"))
        elif name == "read_latest_game_bugs":
            res = read_latest_game_bugs(log_dir=args.get("log_dir"))
        elif name == "search_lore_and_kb":
            res = search_lore_and_kb(query=args.get("query", ""), max_results=int(args.get("max_results") or 50))
        else:
            return _rpc_error(_id, -32601, "unknown tool: %s" % name)
        return _rpc_response(_id, {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}]})
    if _id is None:
        return None
    return _rpc_error(_id, -32601, "unknown method: %s" % method)


def run_mcp_stdio() -> int:
    while True:
        line = sys.stdin.readline()
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            print(_rpc_error(None, -32700, "parse error"), flush=True)
            continue
        resp = _dispatch(req)
        if resp is not None:
            print(resp, flush=True)
    return 0


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="dsh_mcp_godot",
                                     description="DSH: статический аудит Godot-проекта, чтение свежих багов из логов, поиск по лору/KB; stdio MCP-сервер.")
    parser.add_argument("--audit", nargs="?", const="GAME", default=None, metavar="PATH",
                        help="сканировать GAME/**/*.gd и **/*.tscn (или указанный путь)")
    parser.add_argument("--bugs", action="store_true", help="только свежие ERROR/SCRIPT ERROR/[WARN_DEAD_FEATURE] из последней сессии логов")
    parser.add_argument("--search", default=None, metavar="QUERY", help="поиск по 02_WORLD_DESIGN/ и KNOWLEDGE_BASE/")
    parser.add_argument("--fix", default=None, metavar="FILE.gd", help="применить пост-фикс к .gd (пробелы->табы, var := -> var =) и показать аудит файла")
    parser.add_argument("--lesson", default=None, metavar="TEXT", help="дописать урок в 04_LESSONS_LEARNED.md")
    parser.add_argument("--engine-parse", action="store_true", help="опционально прогнать реальный парсер движка (godot/flatpak --headless --path . --quit), если движок доступен в системе")
    parser.add_argument("--selftest", action="store_true", help="аудит + баги + поиск на текущем проекте")
    parser.add_argument("--mcp", action="store_true", help="принудительно запустить stdio MCP-сервер")
    parser.add_argument("--fix-load-steps", nargs="?", const="GAME", default=None, metavar="PATH",
                        help="пересчитать load_steps = 1 + ext_resource + sub_resource в .tscn/.tres (или указанный путь)")
    args = parser.parse_args(argv)

    if args.audit is not None:
        res = godot_static_audit(target=None if args.audit == "GAME" else args.audit)
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res["ok"] else 1
    if args.bugs:
        res = read_latest_game_bugs()
        print(json.dumps(res, ensure_ascii=False))
        return 0
    if args.search is not None:
        res = search_lore_and_kb(args.search)
        print(json.dumps(res, ensure_ascii=False))
        return 0
    if args.fix is not None:
        res = fix_gd_file(args.fix)
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res["ok"] else 1
    if args.lesson is not None:
        res = append_lesson(args.lesson)
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res["ok"] else 1
    if args.fix_load_steps is not None:
        res = fix_load_steps(target=None if args.fix_load_steps == "GAME" else args.fix_load_steps)
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res["ok"] else 1
    if args.engine_parse:
        res = godot_static_audit(engine_parse=True)
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res["ok"] else 1
    if args.selftest:
        out = {"audit": godot_static_audit(engine_parse=args.engine_parse), "bugs": read_latest_game_bugs(),
               "search": search_lore_and_kb("тактическая пауза", max_results=5)}
        print(json.dumps(out, ensure_ascii=False))
        return 0
    if args.mcp or not sys.stdin.isatty():
        return run_mcp_stdio()
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())