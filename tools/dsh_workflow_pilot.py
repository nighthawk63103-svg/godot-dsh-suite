#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dsh_workflow_pilot.py - пилот рабочего процесса DSH (п.4.6-4.10 ретроспективы).

Режимы:
  * CLI:  --ping | --sync-registry | --check-paths <TASK_ID> | --classify-log [PATH]
          --budget-report | --selftest | --mcp
  * MCP:  stdio JSON-RPC 2.0 (newline-delimited); инструменты: ping_routes,
          sync_registry, check_paths, classify_log, budget_report, selftest

Пакет поставляется внутри плагина tools/ и вызывается относительно корня
потребляющего проекта (--project-root, по умолчанию cwd). Пути по умолчанию
соответствуют стандартному проекту с оркестратором (TASK_REGISTRY.md,
06_PRODUCTION/orchestrator/config/routing_config.json, permissions.json,
06_PRODUCTION/orchestrator/logs/api_usage.jsonl и logs/game_runtime.log, .env);
каждый путь переопределяется отдельным флагом. Пакет не знает конкретного
проекта и не содержит абсолютных путей.

Читает только, кроме: --sync-registry (атомарно обновляет TASK_REGISTRY.md:
строка «Статус», строка сводной таблицы, запись в frontmatter changelog через
tempfile + os.replace) и --selftest (временные фикстуры во tempfile). Ключи API
из .env никогда не читаются и не выводятся - проверяется лишь факт наличия
переменной окружения по имени.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_REL = {
    "registry": "00_PROJECT_MANAGEMENT/TASK_REGISTRY.md",
    "routing_config": "06_PRODUCTION/orchestrator/config/routing_config.json",
    "permissions": "06_PRODUCTION/orchestrator/config/permissions.json",
    "usage_log": "06_PRODUCTION/orchestrator/logs/api_usage.jsonl",
    "runtime_log": "06_PRODUCTION/orchestrator/logs/game_runtime.log",
    "env_file": ".env",
}

KNOWN_STATUSES = ("COMPLETED", "READY", "BLOCKED", "NEEDS_REVIEW", "IN_PROGRESS", "PENDING")
_STATUS_WORDS = "(COMPLETED|READY|BLOCKED|NEEDS_REVIEW|IN_PROGRESS|PENDING)"

_RE_SECTION = re.compile(r"^### (TASK-\d+):")
_RE_ID_LINE = re.compile(r"^- \*\*ID:\*\* (TASK-\d+)")
_RE_STATUS_WORD = re.compile(_STATUS_WORDS)
_RE_TABLE_ROW = re.compile(r"^\s*\|\s*\*\*(TASK-\d+)\*\*\s*\|")
_RE_VERSION_FIELD = re.compile(r"^version: v(\d+)\.(\d+)\s*$")
_RE_CHLOG_ENTRY = re.compile(r"^(\s*)- v\d+\.\d+:")
_RE_ROLE_HEAD = re.compile(r"^- \*\*Роль:\*\*")
_RE_UPPER_WORD = re.compile(r"\b[A-Z][A-Z0-9_]+\b")
_RE_DEPS_HEAD = re.compile(r"^- \*\*Зависимости:\*\*")
_RE_INPUTS_HEAD = re.compile(r"^- \*\*Входные данные:\*\*")
_RE_WRITEPATHS_HEAD = re.compile(r"^- \*\*Разрешённая область изменений")
_RE_GOAL_HEAD = re.compile(r"^- \*\*Цель:\*\*")
_RE_LOG_TS = re.compile(r"^\[(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?)\]")
_RE_LOG_MARKER = re.compile(r"\[(BOOT|WARN_DEAD_FEATURE|EVENT[^\]]*|MENU_AUDIT|OK)\]")


def resolve_path(root: Path, override: Optional[str], default_key: str) -> Path:
    if override:
        p = Path(override)
        return p if p.is_absolute() else (root / p)
    return root / DEFAULT_REL[default_key]


def load_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def read_lines(path: Path) -> Optional[List[str]]:
    if not path.exists():
        return None
    try:
        return path.read_text(encoding="utf-8").splitlines(keepends=True)
    except Exception:
        return None


def iso_from_log_ts(m: re.Match) -> Optional[datetime]:
    s = m.group(1)
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _j(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False)


def _clean_token(token: str) -> str:
    return token.strip().strip(chr(96)).strip("«»").strip().lstrip("*").strip()


def _parse_deps(text: str) -> List[str]:
    deps: List[str] = []
    if ":" in text:
        text = text.split(":", 1)[1]
    for part in re.split(r"[,;]", text):
        part = _clean_token(part)
        if part and part.upper() not in ("НЕТ", "NONE", "NO", "-"):
            deps.append(part)
    return deps


def _status_of_line(line: str) -> Optional[str]:
    m = _RE_STATUS_WORD.search(line)
    if m:
        return m.group(1)
    return None


def _table_row_index(lines: List[str]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for i, line in enumerate(lines):
        m = _RE_TABLE_ROW.match(line)
        if m and m.group(1) not in out:
            out[m.group(1)] = i
    return out


def parse_registry(lines: List[str]) -> Dict[str, Any]:
    tasks: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    cur: Optional[str] = None
    field: Optional[str] = None
    frontmatter: Dict[str, Any] = {"changelog_lines": [], "version_line": None, "version": None}
    in_fm = False
    fm_end = -1
    table_rows = _table_row_index(lines)
    for i, line in enumerate(lines):
        s = line.strip()
        if i == 0 and s == "---":
            in_fm = True
            continue
        if in_fm and s == "---":
            in_fm = False
            fm_end = i
            continue
        if in_fm:
            m = _RE_VERSION_FIELD.match(line)
            if m:
                frontmatter["version_line"] = i
                frontmatter["version"] = "v%s.%s" % (m.group(1), m.group(2))
                continue
            if _RE_CHLOG_ENTRY.match(line):
                frontmatter["changelog_lines"].append(i)
            continue
        m = _RE_SECTION.match(line)
        if m:
            cur = m.group(1)
            field = None
            if cur not in tasks:
                tasks[cur] = {"id": cur, "status": None, "deps": [], "role": None, "inputs": [],
                              "write_paths": [], "goal_text": "", "status_line": None,
                              "table_row": table_rows.get(cur), "start": i, "deps_text": ""}
                order.append(cur)
            else:
                tasks[cur]["start"] = i
            continue
        if cur is None:
            continue
        if _RE_ID_LINE.match(line):
            continue
        if _RE_ROLE_HEAD.match(line):
            m = _RE_UPPER_WORD.search(line)
            if m:
                tasks[cur]["role"] = m.group(0)
            field = None
            continue
        if _RE_DEPS_HEAD.match(line):
            tasks[cur]["deps"] = _parse_deps(line)
            field = None
            continue
        if _RE_INPUTS_HEAD.match(line):
            field = "inputs"
            continue
        if _RE_WRITEPATHS_HEAD.match(line):
            field = "write_paths"
            continue
        if _RE_GOAL_HEAD.match(line):
            field = "goal"
            continue
        if field in ("inputs", "write_paths") and s.startswith("- "):
            token = _clean_token(s[2:])
            if token:
                tasks[cur][field].append(token)
            continue
        if s.startswith("- ") and "|" not in line:
            st = _status_of_line(line)
            if st:
                tasks[cur]["status"] = st
                tasks[cur]["status_line"] = i
            continue
        if field in ("inputs", "write_paths") and s.startswith("- "):
            token = _clean_token(s[2:])
            if token:
                tasks[cur][field].append(token)
            continue
        if field == "goal":
            tasks[cur]["goal_text"] += line
            for bt in re.findall(chr(96) + r"([^" + chr(96) + r"]+)" + chr(96), line):
                if "/" in bt or "." in bt:
                    tasks[cur]["inputs"].append(bt.strip())
            continue
        if tasks[cur]["table_row"] is not None and tasks[cur]["status"] is None and "| **%s** " % cur in line:
            cells = [re.sub(r"[^\w]", "", c) for c in line.split("|")]
            cells = [c for c in cells if c]
            if cells and cells[-1] in KNOWN_STATUSES:
                tasks[cur]["status"] = cells[-1]
    return {"tasks": tasks, "order": order, "frontmatter": frontmatter, "fm_end": fm_end, "lines": lines}


def cmd_sync_registry(args: argparse.Namespace) -> Dict[str, Any]:
    path = resolve_path(args.project_root, args.registry, "registry")
    lines = read_lines(path)
    if lines is None:
        return {"mode": "sync_registry", "ok": False, "registry": str(path),
                "error": "registry not found: " + str(path), "transitions": [], "changed": False}
    data = parse_registry(lines)
    tasks = data["tasks"]
    transitions: List[Dict[str, Any]] = []
    for tid, t in tasks.items():
        if t["status"] != "BLOCKED":
            continue
        deps_ok = True
        for d in t["deps"]:
            if d not in tasks or tasks[d]["status"] != "COMPLETED":
                deps_ok = False
                break
        if deps_ok:
            transitions.append({"task_id": tid, "from": "BLOCKED", "to": "READY",
                                "reason": "all dependencies COMPLETED"})
    if not transitions:
        return {"mode": "sync_registry", "ok": True, "registry": str(path),
                "transitions": [], "changelog_added": None, "changed": False}
    # сначала правки тела (индексы строк не сдвинуты), затем frontmatter
    for tr in transitions:
        tid = tr["task_id"]
        t = tasks[tid]
        if t["status_line"] is not None:
            lines[t["status_line"]] = _RE_STATUS_WORD.sub("READY", lines[t["status_line"]], count=1)
        if t["table_row"] is not None:
            lines[t["table_row"]] = _RE_STATUS_WORD.sub("READY", lines[t["table_row"]], count=1)
    now = datetime.now().strftime("%Y-%m-%d")
    last_v = "v0.0"
    for i in data["frontmatter"].get("changelog_lines", []):
        m = re.match(r"^\s*- (v\d+\.\d+)", lines[i])
        if m and m.group(1) > last_v:
            last_v = m.group(1)
    try:
        maj, minor = last_v.lstrip("v").split(".")
        next_v = "v%s.%d" % (maj, int(minor) + 1)
    except Exception:
        next_v = "v2.15"
    joined = ", ".join(tr["task_id"] for tr in transitions)
    entry = "  - %s: %s (auto, dsh-workflow-pilot --sync-registry): %s переведены из BLOCKED в READY: все зависимости COMPLETED." % (next_v, now, joined)
    cl_lines = data["frontmatter"].get("changelog_lines", [])
    if cl_lines:
        lines.insert(max(cl_lines) + 1, entry + "\n")
    else:
        for i, line in enumerate(lines):
            if line.strip().startswith("changelog:"):
                lines.insert(i + 1, entry + "\n")
                break
    if data["frontmatter"]["version_line"] is not None:
        lines[data["frontmatter"]["version_line"]] = re.sub(r"v\d+\.\d+", next_v, lines[data["frontmatter"]["version_line"]], count=1)
    tmp = path.parent / (path.name + ".tmp")
    try:
        tmp.write_text("".join(lines), encoding="utf-8")
        os.replace(str(tmp), str(path))
    except Exception as exc:
        return {"mode": "sync_registry", "ok": False, "registry": str(path),
                "error": "atomic write failed: " + type(exc).__name__, "transitions": transitions, "changed": False}
    return {"mode": "sync_registry", "ok": True, "registry": str(path), "transitions": transitions,
            "changelog_added": entry.strip(), "version": next_v, "changed": True}


def _norm(p: str) -> str:
    return p.replace("\\", "/").strip().strip(chr(96)).strip("«»").strip().rstrip("/")


def _prefix_covered(path: str, allowed: List[str]) -> bool:
    p = _norm(path)
    if not p:
        return True
    for wp in allowed:
        w = _norm(wp)
        if p == w or p.startswith(w + "/") or w == "":
            return True
    return False


def cmd_check_paths(args: argparse.Namespace) -> Dict[str, Any]:
    path = resolve_path(args.project_root, args.registry, "registry")
    lines = read_lines(path)
    if lines is None:
        return {"mode": "check_paths", "ok": False, "task_id": args.check_paths,
                "error": "registry not found: " + str(path)}
    data = parse_registry(lines)
    t = data["tasks"].get(args.check_paths)
    if not t:
        return {"mode": "check_paths", "ok": False, "task_id": args.check_paths,
                "error": "task not found in registry"}
    perm_path = resolve_path(args.project_root, args.permissions, "permissions")
    cfg = load_json(perm_path)
    if cfg is None:
        return {"mode": "check_paths", "ok": False, "task_id": args.check_paths,
                "error": "permissions not found: " + str(perm_path)}
    role = t["role"] or "DEVELOPER"
    role_cfg = (cfg.get("roles", {}) or {}).get(role, {}) or {}
    write_paths: List[str] = list(role_cfg.get("write_paths", []) or [])
    protected: List[str] = list(cfg.get("protected_paths", []) or [])
    inputs = list(dict.fromkeys(t["inputs"]))
    out_paths = list(dict.fromkeys(t["write_paths"]))
    risks: List[Dict[str, str]] = []
    covered: List[str] = []
    for p in inputs:
        if _prefix_covered(p, protected):
            risks.append({"path": p, "risk": "protected_path: запись запрещена регламентом (00_PROJECT_MANAGEMENT/08_AI_ORCHESTRATION/.env)"})
            continue
        if _prefix_covered(p, write_paths):
            covered.append(p)
        else:
            risks.append({"path": p, "risk": "not_in_write_paths: файл не входит в write_paths роли " + role + " - вероятен отказ песочницы до запуска"})
    for p in out_paths:
        if _prefix_covered(p, protected) and not _prefix_covered(p, write_paths):
            risks.append({"path": p, "risk": "protected_path: объявленная область изменений пересекается с защищённым путём"})
    return {"mode": "check_paths", "ok": not risks, "task_id": args.check_paths, "role": role,
            "inputs": inputs, "covered": covered, "write_paths_declared": out_paths,
            "role_write_paths": write_paths, "protected_paths": protected, "risks": risks,
            "hint": "до запуска расширить write_paths роли (или переназначить роль), иначе задача уйдёт в PARTIAL/ручной режим"}


def cmd_classify_log(args: argparse.Namespace) -> Dict[str, Any]:
    if args.classify_log and args.classify_log not in (".", ""):
        path = Path(args.classify_log) if Path(args.classify_log).is_absolute() else (args.project_root / args.classify_log)
    else:
        path = resolve_path(args.project_root, args.runtime_log, "runtime_log")
    text = ""
    if path.exists():
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            text = ""
    lines = text.splitlines()
    events: List[Tuple[datetime, str, str]] = []
    warns: List[Tuple[datetime, str]] = []
    session_start: Optional[str] = None
    after_boot = False
    for line in lines:
        mm = _RE_LOG_MARKER.search(line)
        if not mm:
            continue
        ts_m = _RE_LOG_TS.match(line)
        ts = iso_from_log_ts(ts_m) if ts_m else None
        marker = mm.group(1)
        if marker == "BOOT":
            after_boot = True
            if ts:
                session_start = ts.isoformat()
            continue
        if not after_boot:
            continue
        if marker == "WARN_DEAD_FEATURE":
            if ts:
                warns.append((ts, line.strip()))
        elif marker == "OK" or marker == "MENU_AUDIT" or marker.startswith("EVENT"):
            if ts:
                events.append((ts, marker, line.strip()))
    window_ms = 1500
    items: List[Dict[str, Any]] = []
    for wt, wline in warns:
        evid: List[Dict[str, Any]] = []
        for et, em, eline in events:
            delta = (et - wt).total_seconds() * 1000
            if abs(delta) <= window_ms:
                evid.append({"marker": em, "delta_ms": int(delta), "line": eline[:160]})
        verdict = "PROBE_ARTIFACT" if evid else "REAL_BUG"
        items.append({"timestamp": wt.isoformat(), "line": wline[:200], "verdict": verdict,
                      "evidence_count": len(evid), "evidence": evid[:6]})
    by_verdict: Dict[str, int] = {}
    for it in items:
        by_verdict[it["verdict"]] = by_verdict.get(it["verdict"], 0) + 1
    return {"mode": "classify_log", "ok": True, "file": str(path), "session_start": session_start,
            "window_ms": window_ms, "after_last_boot_only": True, "total_warns": len(items),
            "by_verdict": by_verdict, "items": items}


def _probe(kind: str, name: str, url: str, cred_env: str, timeout: float) -> Dict[str, Any]:
    t0 = time.monotonic()
    status = None
    err = None
    ok = False
    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "dsh-workflow-pilot/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.status
        ok = True
    except Exception as exc:
        err = type(exc).__name__
    host = url.split("://", 1)[-1].split("/", 1)[0] if "://" in url else url
    return {kind: name, "ok": ok, "host": host,
            "latency_ms": int((time.monotonic() - t0) * 1000), "http_status": status, "error": err,
            "credentials_env": cred_env, "credentials_env_set": os.getenv(cred_env) is not None}


def cmd_ping(args: argparse.Namespace) -> Dict[str, Any]:
    cfg = load_json(resolve_path(args.project_root, args.routing_config, "routing_config")) or {}
    providers = cfg.get("providers", {}) or {}
    models = cfg.get("models", {}) or {}
    out: List[Dict[str, Any]] = []
    seen: set = set()
    for pname, p in providers.items():
        if not isinstance(p, dict):
            continue
        url = (p.get("base_url") or p.get("auth_url") or "").strip()
        cred_env = str(p.get("credentials_env") or "")
        if not url:
            out.append({"provider": pname, "ok": False, "host": None, "latency_ms": None,
                        "http_status": None, "error": "no base_url/auth_url in routing config",
                        "credentials_env": cred_env, "credentials_env_set": None})
            continue
        key = ("provider", pname, url)
        if key in seen:
            continue
        seen.add(key)
        out.append(_probe("provider", pname, url, cred_env, args.ping_timeout))
    for mname, m in models.items():
        if not isinstance(m, dict):
            continue
        prov = providers.get(m.get("provider", ""))
        url = (prov.get("base_url") or prov.get("auth_url") or "").strip() if isinstance(prov, dict) else ""
        if not url:
            continue
        key = ("model", mname, url)
        if key in seen:
            continue
        seen.add(key)
        cred_env = str(prov.get("credentials_env") or "") if isinstance(prov, dict) else ""
        out.append(_probe("model", mname, url, cred_env, args.ping_timeout))
    env_file = resolve_path(args.project_root, args.env_file, "env_file")
    return {"mode": "ping", "ok": any(r.get("ok") for r in out),
            "ping_timeout_s": round(float(args.ping_timeout), 2), "routes": out,
            "env_file_exists": env_file.exists()}


def cmd_budget_report(args: argparse.Namespace) -> Dict[str, Any]:
    path = resolve_path(args.project_root, args.usage_log, "usage_log")
    lines_raw: List[str] = []
    if path.exists():
        try:
            lines_raw = path.read_text(encoding="utf-8").splitlines()
        except Exception:
            lines_raw = []
    total = 0
    parseable: List[Dict[str, Any]] = []
    invalid_json = 0
    for ln in lines_raw:
        if not ln.strip():
            continue
        total += 1
        try:
            parseable.append(json.loads(ln))
        except Exception:
            invalid_json += 1
    ok_count = 0
    status_count: Dict[str, int] = {}
    status_cost: Dict[str, float] = {}
    cost_sum = 0.0
    fail_streak = 0
    max_fail_streak = 0
    for o in parseable:
        cost = float(o.get("cost") or 0)
        cost_sum += cost
        st = str(o.get("status") or "OK")
        status_count[st] = status_count.get(st, 0) + 1
        status_cost[st] = status_cost.get(st, 0.0) + cost
        if st == "OK":
            ok_count += 1
            fail_streak = 0
        else:
            fail_streak += 1
            max_fail_streak = max(max_fail_streak, fail_streak)
    mean_cost = cost_sum / len(parseable) if parseable else 0.0
    count_402 = sum(v for k, v in status_count.items() if "402" in str(k))
    cost_402 = sum(v for k, v in status_cost.items() if "402" in str(k))
    count_timeout = sum(v for k, v in status_count.items() if "timeout" in str(k).lower())
    cost_timeout = sum(v for k, v in status_cost.items() if "timeout" in str(k).lower())
    cfg = load_json(resolve_path(args.project_root, args.routing_config, "routing_config")) or {}
    retry = cfg.get("retry_policy", {}) or {}
    max_retries = int(retry.get("max_api_retries") or 3)
    parseable_n = len(parseable)
    ok_rate = (ok_count / parseable_n) if parseable_n else 0.0
    cap = max(1, min(max_retries, max(1, int(max_retries * ok_rate)))) if parseable_n else max_retries
    advice: List[str] = []
    if count_402:
        advice.append("первый HTTP 402 на платном маршруте -> сразу бесплатный маршрут, без повторных платных попыток")
    if count_timeout:
        advice.append("ранний останов: %d подряд таймаутов/402 -> пропускать маршрут до конца задачи, а не повторять попытки" % max_fail_streak)
    if invalid_json:
        advice.append("невалидный JSON: %d строк (~%.2f RUB оценочно) - валидировать схему ответа ДО списания/принятия" % (invalid_json, invalid_json * mean_cost))
    if parseable_n and ok_rate < 0.8:
        advice.append("доля успешных вызовов %.1f%% ниже 80%% - безопасный cap попыток: %d" % (ok_rate * 100, cap))
    return {"mode": "budget_report", "ok": True, "file": str(path), "total_lines": total,
            "parseable_lines": parseable_n, "ok_calls": ok_count,
            "invalid_json_lines": invalid_json, "invalid_json_est_loss_rub": round(invalid_json * mean_cost, 4),
            "http_402": {"count": count_402, "cost_rub": round(cost_402, 4)},
            "timeouts": {"count": count_timeout, "cost_rub": round(cost_timeout, 4)},
            "total_spend_rub": round(cost_sum, 4), "currency": (cfg.get("budget") or {}).get("currency", "RUB"),
            "mean_call_cost_rub": round(mean_cost, 4), "failure_rate": round(1 - ok_rate, 4),
            "max_consecutive_failures": max_fail_streak,
            "retry_policy": {"max_api_retries": max_retries, "backoff_seconds": retry.get("backoff_seconds")},
            "recommended_cap_attempts": cap, "advice": advice}


def _fixture_registry(tmp: Path) -> Path:
    p = tmp / "TASK_REGISTRY.md"
    p.write_text("""---
doc_id: DOC-00-04
version: v2.14
changelog:
  - v2.14: предыдущая запись.
---

# Реестр задач

## 1. Сводная таблица задач

| ID | Название | Статус |
| :--- | :--- | :---: |
| **TASK-900** | Опора | COMPLETED |
| **TASK-901** | Зависимая | BLOCKED |
| **TASK-902** | Вечно заблокированная | BLOCKED |

---

### TASK-900: Опора
- **ID:** TASK-900
- **Роль:** DEVELOPER
- **Статус:** COMPLETED
- **Зависимости:** Нет
- **Входные данные:**
  - GAME/scripts/main.gd
- **Разрешённая область изменений (write_paths):**
  - GAME/scripts/
- **Цель:** Опора для теста.

---

### TASK-901: Зависимая
- **ID:** TASK-901
- **Роль:** DEVELOPER
- **Статус:** BLOCKED
- **Зависимости:** TASK-900
- **Входные данные:**
  - 05_GAME_SYSTEMS/ai/path.gd
  - GAME/scripts/player/player.gd
- **Разрешённая область изменений (write_paths):**
  - 05_GAME_SYSTEMS/
  - 03_TECHNICAL_ARCHITECTURE/
- **Цель:** Перейти в READY, когда TASK-900 COMPLETED.

---

### TASK-902: Вечно заблокированная
- **ID:** TASK-902
- **Роль:** QA_TESTER
- **Статус:** BLOCKED
- **Зависимости:** TASK-999
- **Входные данные:**
  - 00_PROJECT_MANAGEMENT/DECISION_LOG.md
- **Разрешённая область изменений (write_paths):**
  - 07_QUALITY_ASSURANCE/
- **Цель:** Остаться BLOCKED: зависимость не COMPLETED; входной файл вне write_paths роли.
""", encoding="utf-8")
    return p


def _fixture_usage(tmp: Path) -> Path:
    p = tmp / "api_usage.jsonl"
    p.write_text("""{"timestamp":"2026-12-22T23:11:23Z","task_id":"TASK-009","provider":"deepseek","status":"OK","cost":1.0}
это не JSON совсем
{"timestamp":"2026-12-22T23:12:01Z","task_id":"TASK-010","provider":"deepseek","status":"402","cost":1.23}
{"timestamp":"2026-12-22T23:13:02Z","task_id":"TASK-031","provider":"gigachat","status":"TIMEOUT","cost":0.5}
{"timestamp":"2026-12-22T23:14:03Z","task_id":"TASK-031","provider":"gigachat","status":"OK","cost":0.0}
""", encoding="utf-8")
    return p


def _fixture_runtime(tmp: Path) -> Path:
    p = tmp / "game_runtime.log"
    p.write_text("""[2026-12-24T17:53:04] [BOOT] DebugLogger запущен.
[2026-12-24T17:53:05] [EVENT] EventBus подключён
[2026-12-24T17:53:10] [WARN_DEAD_FEATURE] UI_BUTTON Кнопка: эффекта не было 1500 мс
[2026-12-24T17:53:10.400] [MENU_AUDIT] menu=MainMenu children=4
[2026-12-24T17:53:30] [WARN_DEAD_FEATURE] HOTKEY E: эффекта не было 1500 мс
[2026-12-24T17:53:40] [EVENT] реальный эффект после предупреждения
[2026-12-24T17:54:00] [WARN_DEAD_FEATURE] HOTKEY Esc: эффекта не было 1500 мс
[2026-12-24T17:56:21] [SHUTDOWN] конец
""", encoding="utf-8")
    return p


def _fixture_routing(tmp: Path) -> Path:
    p = tmp / "routing_config.json"
    p.write_text(json.dumps({"providers": {"fake": {"base_url": "http://127.0.0.1:1", "credentials_env": "DSH_PILOT_FAKE_KEY"}},
                             "models": {}, "retry_policy": {"max_api_retries": 3, "backoff_seconds": [5, 15, 30]}},
                            ensure_ascii=False), encoding="utf-8")
    return p


def _fixture_permissions(tmp: Path) -> Path:
    p = tmp / "permissions.json"
    p.write_text(json.dumps({"protected_paths": ["00_PROJECT_MANAGEMENT/MASTER_PROMPT.md",
                                                 "00_PROJECT_MANAGEMENT/PROJECT_CHARTER.md",
                                                 "08_AI_ORCHESTRATION/", "02_WORLD_DESIGN/BOOK/",
                                                 "02_WORLD_DESIGN/WORLD_BIBLE/", ".env"],
                             "roles": {"DEVELOPER": {"write_paths": ["05_GAME_SYSTEMS/", "GAME/scripts/",
                                                                     "03_TECHNICAL_ARCHITECTURE/",
                                                                     "06_PRODUCTION/reports/"]},
                                       "QA_TESTER": {"write_paths": ["07_QUALITY_ASSURANCE/", "GAME/tests/",
                                                                    "06_PRODUCTION/reports/"]}}},
                            ensure_ascii=False), encoding="utf-8")
    return p


def run_selftest(args: argparse.Namespace) -> Dict[str, Any]:
    tmp = Path(tempfile.mkdtemp(prefix="dsh_workflow_pilot_selftest_"))
    checks: Dict[str, Any] = {}
    saved = {"registry": args.registry, "usage_log": args.usage_log, "runtime_log": args.runtime_log,
             "routing_config": args.routing_config, "check_paths": args.check_paths}
    try:
        reg = _fixture_registry(tmp)
        args.registry = str(reg)
        res = cmd_sync_registry(args)
        joined = reg.read_text(encoding="utf-8")
        after_tasks = parse_registry(joined.splitlines(True))["tasks"]
        checks["sync_registry"] = {"ok": bool(res.get("changed")) and res.get("ok") is True,
                                   "transitions": res.get("transitions"),
                                   "task901_ready": after_tasks.get("TASK-901", {}).get("status") == "READY",
                                   "task902_blocked": after_tasks.get("TASK-902", {}).get("status") == "BLOCKED",
                                   "changelog_added": bool(res.get("changelog_added")),
                                   "version_bumped": "version: v2.15" in joined}

        usage = _fixture_usage(tmp)
        args.usage_log = str(usage)
        res = cmd_budget_report(args)
        checks["budget_report"] = {"ok": res["ok"] is True, "invalid_json_lines": res["invalid_json_lines"],
                                   "http_402_count": res["http_402"]["count"],
                                   "timeouts_count": res["timeouts"]["count"],
                                   "invalid_json_est_loss_rub": res["invalid_json_est_loss_rub"],
                                   "recommended_cap_attempts": res["recommended_cap_attempts"],
                                   "advice_count": len(res["advice"])}

        rt = _fixture_runtime(tmp)
        args.runtime_log = str(rt)
        args.classify_log = None
        res = cmd_classify_log(args)
        items = res["items"]
        checks["classify_log"] = {"ok": res["ok"] is True, "total_warns": len(items),
                                  "artifact": sum(1 for i in items if i["verdict"] == "PROBE_ARTIFACT"),
                                  "real_bug": sum(1 for i in items if i["verdict"] == "REAL_BUG"),
                                  "first_warn_evidence": items[0]["evidence_count"] if items else 0}

        leak_sentinel = "DSH-PILOT-LEAK-CANARY-12345"
        os.environ["DSH_PILOT_FAKE_KEY"] = leak_sentinel
        rc = _fixture_routing(tmp)
        args.routing_config = str(rc)
        res = cmd_ping(args)
        dump = _j(res)
        checks["ping"] = {"ok": res.get("routes") is not None and leak_sentinel not in dump,
                           "routes_count": len(res.get("routes", [])),
                           "no_key_leak": leak_sentinel not in dump}
        if "DSH_PILOT_FAKE_KEY" in os.environ:
            del os.environ["DSH_PILOT_FAKE_KEY"]

        perms = _fixture_permissions(tmp)
        args.permissions = str(perms)
        args.registry = str(reg)
        args.check_paths = "TASK-901"
        clean = cmd_check_paths(args)
        args.check_paths = "TASK-902"
        risky = cmd_check_paths(args)
        checks["check_paths"] = {"ok": clean.get("ok") is True and len(clean.get("risks", [])) == 0
                                 and risky.get("ok") is False and len(risky.get("risks", [])) >= 1,
                                 "clean_covered": clean.get("covered", []),
                                 "task902_risks": risky.get("risks", []),
                                 "task902_role": risky.get("role")}
    finally:
        for k, v in saved.items():
            setattr(args, k, v)
        shutil.rmtree(tmp, ignore_errors=True)
    failed = [k for k, v in checks.items() if isinstance(v, dict) and not v.get("ok")]
    all_ok = not failed
    msg = ("selftest OK: 4.6 пинг+бюджет, 4.8 сверка путей, 4.9 реестр, 4.10 классификация лога"
           if all_ok else "selftest FAILED: " + ", ".join(failed))
    return {"mode": "selftest", "ok": all_ok, "checks": checks, "message": msg}


_MCP_TOOLS = [
    {"name": "ping_routes", "description": "4.6: проверить доступность настроенных LLM-эндпоинтов из routing_config.json/.env коротким таймаутом (5-8 c) до старта задачи; ключи API не выводятся.",
     "inputSchema": {"type": "object", "properties": {"project_root": {"type": "string"}, "ping_timeout": {"type": "number"}}, "additionalProperties": True}},
    {"name": "sync_registry", "description": "4.9: сканировать TASK_REGISTRY.md, перевести в READY все BLOCKED-задачи с полностью COMPLETED-зависимостями (строка «Статус», строка сводной таблицы, frontmatter changelog); атомарная запись.",
     "inputSchema": {"type": "object", "properties": {"project_root": {"type": "string"}, "registry": {"type": "string"}}, "additionalProperties": True}},
    {"name": "check_paths", "description": "4.8: сверить файлы из «Входных данных»/«Цели» задачи с write_paths роли из permissions.json и предупредить о рисках отказа песочницы до запуска.",
     "inputSchema": {"type": "object", "properties": {"project_root": {"type": "string"}, "task_id": {"type": "string"}, "registry": {"type": "string"}, "permissions": {"type": "string"}}, "additionalProperties": True}},
    {"name": "classify_log", "description": "4.10: разобрать последнюю сессию после [BOOT] в game_runtime.log, классифицировать каждый [WARN_DEAD_FEATURE] как PROBE_ARTIFACT (в окне +/-1500 мс был [EVENT...]/[MENU_AUDIT]/[OK]) или REAL_BUG.",
     "inputSchema": {"type": "object", "properties": {"project_root": {"type": "string"}, "path": {"type": "string"}}, "additionalProperties": True}},
    {"name": "budget_report", "description": "4.6: разобрать api_usage.jsonl - общий расход и отдельно потери на невалидный JSON, HTTP 402 и таймауты; рекомендовать безопасный cap попыток.",
     "inputSchema": {"type": "object", "properties": {"project_root": {"type": "string"}, "usage_log": {"type": "string"}}, "additionalProperties": True}},
    {"name": "selftest", "description": "Прогнать 4.6-4.10 на временных фикстурах: переход BLOCKED->READY, счёт потерь, окно 1500 мс, пинг без утечки ключей API.",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": True}},
]


def _rpc_response(_id: Any, result: Any) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": _id, "result": result}, ensure_ascii=False)


def _rpc_error(_id: Any, code: int, message: str) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": _id, "error": {"code": code, "message": message}}, ensure_ascii=False)


def _dispatch(req: Dict[str, Any], args: argparse.Namespace) -> Optional[str]:
    method = req.get("method")
    _id = req.get("id")
    params = req.get("params") or {}
    if method == "initialize":
        return _rpc_response(_id, {"protocolVersion": "2024-11-05",
                                   "capabilities": {"tools": {}},
                                   "serverInfo": {"name": "dsh-workflow-pilot", "version": "1.0.0"}})
    if method == "notifications/initialized":
        return None
    if method == "tools/list":
        return _rpc_response(_id, {"tools": _MCP_TOOLS})
    if method == "tools/call":
        name = params.get("name")
        a = dict(params.get("arguments") or {})
        ns = argparse.Namespace(project_root=Path(a.get("project_root") or args.project_root or Path.cwd()),
                                routing_config=a.get("routing_config") or args.routing_config,
                                permissions=a.get("permissions") or args.permissions,
                                registry=a.get("registry") or args.registry,
                                usage_log=a.get("usage_log") or args.usage_log,
                                runtime_log=a.get("runtime_log") or args.runtime_log,
                                env_file=args.env_file,
                                ping_timeout=float(a.get("ping_timeout") or args.ping_timeout),
                                classify_log=a.get("path"), check_paths=a.get("task_id"))
        if name == "ping_routes":
            res = cmd_ping(ns)
        elif name == "sync_registry":
            res = cmd_sync_registry(ns)
        elif name == "check_paths":
            if not a.get("task_id"):
                return _rpc_error(_id, -32602, "check_paths requires task_id")
            res = cmd_check_paths(ns)
        elif name == "classify_log":
            res = cmd_classify_log(ns)
        elif name == "budget_report":
            res = cmd_budget_report(ns)
        elif name == "selftest":
            res = run_selftest(ns)
        else:
            return _rpc_error(_id, -32601, "unknown tool: %s" % name)
        return _rpc_response(_id, {"content": [{"type": "text", "text": _j(res)}]})
    if _id is None:
        return None
    return _rpc_error(_id, -32601, "unknown method: %s" % method)


def run_mcp_stdio(args: argparse.Namespace) -> int:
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
        resp = _dispatch(req, args)
        if resp is not None:
            print(resp, flush=True)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dsh_workflow_pilot",
        description="Пилот рабочего процесса DSH: бюджет/маршруты (4.6), сверка write_paths роли (4.8), "
                    "синхронизация реестра (4.9), автовердикт по [WARN_DEAD_FEATURE] (4.10); stdio MCP-сервер (JSON-RPC 2.0).")
    parser.add_argument("--project-root", default=str(Path.cwd()), help="корень потребляющего проекта (по умолчанию cwd)")
    parser.add_argument("--registry", default=None, help="путь к TASK_REGISTRY.md (переопределяет относительный путь по умолчанию)")
    parser.add_argument("--routing-config", default=None, help="путь к routing_config.json")
    parser.add_argument("--permissions", default=None, help="путь к permissions.json ролей")
    parser.add_argument("--usage-log", default=None, help="путь к api_usage.jsonl")
    parser.add_argument("--runtime-log", default=None, help="путь к game_runtime.log")
    parser.add_argument("--env-file", default=None, help="путь к .env (проверяется только наличие переменной по имени, значение не читается)")
    parser.add_argument("--ping", action="store_true", help="4.6: пинг LLM-эндпоинтов из routing_config.json/.env коротким таймаутом (5-8 c), ключи API не выводятся")
    parser.add_argument("--ping-timeout", type=float, default=6.5, help="таймаут пинга в секундах (по умолчанию 6.5)")
    parser.add_argument("--budget-report", action="store_true", help="4.6: разбор api_usage.jsonl - общий расход и потери (невалидный JSON, 402, таймауты), рекомендуемый cap попыток")
    parser.add_argument("--sync-registry", action="store_true", help="4.9: BLOCKED -> READY при всех COMPLETED-зависимостях (атомарно: строка «Статус», сводная таблица, frontmatter changelog)")
    parser.add_argument("--check-paths", metavar="TASK_ID", default=None, help="4.8: сверить входные/целевые файлы задачи с write_paths роли до запуска")
    parser.add_argument("--classify-log", nargs="?", const=".", default=None, metavar="PATH",
                        help="4.10: классифицировать [WARN_DEAD_FEATURE] последней сессии после [BOOT] (по умолчанию game_runtime.log проекта)")
    parser.add_argument("--selftest", action="store_true", help="прогнать все подсистемы 4.6-4.10 на временных фикстурах (tempfile)")
    parser.add_argument("--mcp", action="store_true", help="принудительно запустить stdio MCP-сервер (JSON-RPC 2.0)")
    args = parser.parse_args(argv)

    root = Path(args.project_root).resolve() if args.project_root else Path.cwd()
    args.project_root = root

    if args.selftest:
        res = run_selftest(args)
        print(_j(res))
        return 0 if res["ok"] else 1
    if args.ping:
        res = cmd_ping(args)
        print(_j(res))
        return 0 if res.get("ok") else 1
    if args.budget_report:
        res = cmd_budget_report(args)
        print(_j(res))
        return 0
    if args.sync_registry:
        res = cmd_sync_registry(args)
        print(_j(res))
        return 0 if res.get("ok") else 1
    if args.check_paths is not None:
        res = cmd_check_paths(args)
        print(_j(res))
        return 0 if res.get("ok") else 1
    if args.classify_log is not None:
        res = cmd_classify_log(args)
        print(_j(res))
        return 0 if res.get("ok") else 1
    if args.mcp or not sys.stdin.isatty():
        return run_mcp_stdio(args)
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
