#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
godot_readiness_runner.py - «Мастер-раннер» готовности Godot-проекта (TASK-057).

Единый раннер пакета dsh_tools: последовательно прогоняет 4 стадии готовности и
выводит сводную таблицу PASS/WARN/FAIL + итоговый балл 0-100/100.

Запуск (из корня workspace):
  python3 06_PRODUCTION/dsh_tools/godot_readiness_runner.py --project GAME

Стадии:
  1. пре-компилятор .gd      -> godot_static_audit (dsh_mcp_godot.py) по GAME/**/*.gd
  2. аудит .tscn/.tres       -> тот же аудит по GAME/**/*.tscn + GAME/**/*.tres
  3. свежий игровой лог      -> LOGS/latest_runtime.log (фолбэк
     06_PRODUCTION/orchestrator/logs/game_runtime.log): отсутствие SCRIPT ERROR
     после последнего [BOOT] (тот же сканер, что read_latest_game_bugs)
  4. свежий отчёт дыма       -> LOGS/latest_smoke_report.txt: существует/не пуст,
     содержит "OK" -> PASS; содержит "FAIL"/"Parse Error" -> FAIL; иначе WARN

Балл: веса стадий 40/25/20/15. PASS = полный вес, WARN = половина, FAIL = 0.
Код выхода 0 при балле >= 95, иначе 1.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from dsh_mcp_godot import godot_static_audit, resolve_project_root  # noqa: E402

_STAGE_WEIGHTS = {"gd": 40, "tscn": 25, "log": 20, "smoke": 15}

_RE_SCRIPT_ERROR = re.compile(r"SCRIPT ERROR", re.IGNORECASE)
_RE_FAIL = re.compile(r"FAIL|Parse Error", re.IGNORECASE)
_RE_OK = re.compile(r"\bOK\b")


def _resolve_root(project_root: str | None) -> Path:
    if project_root:
        return Path(project_root).resolve()
    return resolve_project_root()


def _find_log(root: Path) -> Path | None:
    cands = [root / "LOGS" / "latest_runtime.log", root / "06_PRODUCTION" / "orchestrator" / "logs" / "game_runtime.log"]
    for c in cands:
        if c.is_file():
            return c
    return None


def _tail_after_last_boot(text: str) -> list[str]:
    lines = text.splitlines()
    last = -1
    for i, ln in enumerate(lines):
        if "[BOOT]" in ln:
            last = i
    return lines[last + 1:] if last >= 0 else lines


def _stage_gd(root: Path, game: Path) -> tuple[str, str]:
    res = godot_static_audit(target=str(game))
    gd = [f for f in (res.get("findings") or []) if f.get("file", "").endswith(".gd")]
    if res.get("scanned", {}).get("gd", 0) == 0:
        return "WARN", f"0 .gd файлов просканировано ({res.get('elapsed_ms')} ms)"
    if gd:
        return "FAIL", f"{len(gd)} находок пре-компилятора .gd (первые: " + "; ".join(f"{f['rule']}@{f.get('file')}:{f.get('line')}" for f in gd[:5]) + ")"
    return "PASS", f"0 находок в {res['scanned']['gd']} .gd ({round(res.get('elapsed_ms') or 0, 1)} ms)"


def _stage_tscn(root: Path, game: Path) -> tuple[str, str]:
    res = godot_static_audit(target=str(game))
    rr = [f for f in (res.get("findings") or []) if f.get("file", "").endswith((".tscn", ".tres"))]
    if res.get("scanned", {}).get("tscn", 0) == 0 and res.get("scanned", {}).get("tres", 0) == 0:
        return "WARN", "0 .tscn/.tres файлов просканировано"
    if rr:
        return "FAIL", f"{len(rr)} находок в .tscn/.tres (первые: " + "; ".join(f"{f['rule']}@{f.get('file')}:{f.get('line')}" for f in rr[:5]) + ")"
    return "PASS", f"0 находок в {res['scanned']['tscn']} .tscn + {res['scanned']['tres']} .tres"


def _stage_log(root: Path) -> tuple[str, str]:
    log = _find_log(root)
    if log is None:
        return "FAIL", "нет свежего лога: LOGS/latest_runtime.log и 06_PRODUCTION/orchestrator/logs/game_runtime.log отсутствуют"
    try:
        text = log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "FAIL", f"лог не читается: {log.name}"
    if not text.strip():
        return "WARN", f"лог пуст: {log.name}"
    age_h = (time.time() - log.stat().st_mtime) / 3600.0
    session = _tail_after_last_boot(text)
    errs = [ln for ln in session if _RE_SCRIPT_ERROR.search(ln)]
    if errs:
        return "FAIL", f"{len(errs)} SCRIPT ERROR после последнего [BOOT] в {log.name}"
    if age_h > 24.0:
        return "WARN", f"лог старше 24 ч ({round(age_h, 1)} ч), SCRIPT ERROR нет: {log.name}"
    return "PASS", f"SCRIPT ERROR нет после последнего [BOOT] ({log.name}, {len(session)} строк сессии)"


def _stage_smoke(root: Path) -> tuple[str, str]:
    rep = root / "LOGS" / "latest_smoke_report.txt"
    if not rep.is_file():
        return "FAIL", "нет отчёта дыма LOGS/latest_smoke_report.txt"
    try:
        text = rep.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return "FAIL", "отчёт дыма не читается"
    if not text:
        return "WARN", "отчёт дыма пуст"
    if _RE_FAIL.search(text):
        return "FAIL", "в отчёте дыма есть FAIL/Parse Error"
    if _RE_OK.search(text):
        return "PASS", f"отчёт дыма OK ({len(text)} симв.): " + text[:90]
    return "WARN", f"отчёт дыма без явного OK ({len(text)} симв.)"


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(prog="godot_readiness_runner",
                                     description="Мастер-раннер готовности Godot-проекта: 4 стадии -> PASS/WARN/FAIL -> балл 0-100/100 (TASK-057).")
    parser.add_argument("--project", default="GAME", metavar="GAME",
                        help="каталог проекта относительно корня workspace (по умолчанию GAME)")
    parser.add_argument("--project-root", default=None, metavar="PATH",
                        help="корень workspace (по умолчанию авто-определение)")
    args = parser.parse_args(argv)

    root = _resolve_root(args.project_root)
    game = (root / args.project).resolve()
    print(f"== godot_readiness_runner --project {args.project} ==")
    print(f"   root: {root}")
    print(f"   game: {game}")
    if not game.is_dir():
        print("   stage gd:    FAIL  каталог проекта не найден")
        print("   stage tscn:  FAIL  каталог проекта не найден")
        print("   stage log:   FAIL  каталог проекта не найден")
        print("   stage smoke: FAIL  каталог проекта не найден")
        print("READY SCORE: 0/100")
        return 1

    results = []
    st, det = _stage_gd(root, game)
    results.append(("1 pre-compiler .gd", st, det))
    st, det = _stage_tscn(root, game)
    results.append(("2 audit .tscn/.tres", st, det))
    st, det = _stage_log(root)
    results.append(("3 game log SCRIPT ERROR", st, det))
    st, det = _stage_smoke(root)
    results.append(("4 smoke report", st, det))

    print()
    print(f"{'STAGE':<26} {'STATUS':<7} DETAIL")
    score = 0
    for name, st, det in results:
        w = _STAGE_WEIGHTS[name.split()[0] if False else ("gd" if "pre-compiler" in name else "tscn" if "tscn" in name else "log" if "log" in name else "smoke")]
        if st == "PASS":
            score += w
        elif st == "WARN":
            score += w // 2
        print(f"{name:<26} {st:<7} {det}")
    score = min(score, 100)
    print()
    print(f"READY SCORE: {score}/100")
    return 0 if score >= 95 else 1


if __name__ == "__main__":
    sys.exit(main())
