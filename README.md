[English](README.md) | [Русский](README.ru.md)

# godot4-ai-toolkit

A DeepSeek Harness plugin package that unifies three DSH Godot/workflow packages and adds the readiness master-runner (TASK-057):

- **godot4-ai-toolkit** - static audit & auto-build (`tools/dsh_mcp_godot.py`, `tools/post_write_guard.py`, `tools/dsh_mcp_blender.py`).
- **godot-scene-and-ui-guard** - UI layout / input / signals / lifecycle / live resource paths / structural linting of `.tscn`/.tres (`tools/godot_ui_and_flow_audit.py`).
- **dsh-orchestrator-pilot** - budget protection & route ping, write_paths role check, registry sync, `[WARN_DEAD_FEATURE]` runtime verdict (`tools/dsh_workflow_pilot.py`).
- **godot-readiness-runner (new, TASK-057)** - `tools/godot_readiness_runner.py --project GAME`: 4 stages (gd pre-compiler, .tscn/.tres audit, fresh game log SCRIPT ERROR after last [BOOT], fresh smoke report) -> PASS/WARN/FAIL -> score 0-100/100 (target >= 95).

The package is project-agnostic: every path is relative (`$PLUGIN_ROOT` / cwd), it reads scripts, scenes, resources and logs and never edits the game (the only writers are the post-write guard on an explicitly passed `.gd`, `--fix-load-steps` on `.tscn/.tres`, `--lesson` append, and the runner's own log reads).

## Modules (single SKILL.md)

| # | Module | Driver | What it covers |
|---|---|---|---|
| 1 | godot-static-guard | `tools/dsh_mcp_godot.py` | 15 rules + 5 TASK-057 rules (DEDENT_TO_ZERO: code on column 0 inside func/for/if body; FOREIGN_SYNTAX: `nil` (use `null`), `cosf()`/`sinf()`/`fabs()` (use `cos()`/`sin()`/`absf()`); FOR_VAR_SHADOW: duplicate `var x` inside `for x in ...`; STATIC_ON_PRELOAD: `OwnClassName.new()` in a file with `class_name OwnClassName` and `Const.has_method()` on a preload const of a GDScript class; SCENETREE_PROCESS_BOOL: `extends SceneTree` scripts must declare `_process(...) -> bool`); `--audit`/`--bugs`/`--search`/`--fix`/`--lesson`/`--fix-load-steps`/`--engine-parse`/`--selftest`/`--mcp`; MCP server godot-dsh-tools (stdio JSON-RPC 2.0). |
| 2 | godot-ui-layout-guard | `tools/godot_ui_and_flow_audit.py` | 4.1-4.5: live resource paths, Control/PanelContainer/ColorRect/ProgressBar/CanvasLayer UI layout, add_child in `_ready`, `_unhandled_input` pause keys, duplicate `_on_*` handlers, two-statements-on-one-line, zero-indent block bodies. |
| 3 | orchestrator-budget-guardrails | `tools/dsh_workflow_pilot.py` | 4.6-4.10: route ping + budget report, role write_paths vs task write_paths check before start, TASK_REGISTRY BLOCKED->READY sync, `[WARN_DEAD_FEATURE]` probe/real verdict. |
| 4 | godot-readiness-runner | `tools/godot_readiness_runner.py` | 4 stages -> weights 40/25/20/15 -> score; exit 0 if >= 95 else 1. |

## Install in one minute

1. Plugins page in DeepSeek Harness (side panel, profile plugins) -> + Add plugin -> select `.dsh/plugins/godot4-ai-toolkit` (or copy this folder to `<project>/.dsh/plugins/godot4-ai-toolkit`).
2. The endpoint commands/scripts are in `commands/*.md` and `skills/*/SKILL.md`; MCP servers are declared in `plugin.json` (`mcpServers`, `${PLUGIN_ROOT}`-relative).

## Quick start (from the consuming project root)

```bash
python3 .dsh/plugins/godot4-ai-toolkit/tools/dsh_mcp_godot.py --audit GAME          # 15+5 rules, .gd + .tscn + .tres
python3 .dsh/plugins/godot4-ai-toolkit/tools/post_write_guard.py GAME/scripts/ui/x.gd  # post-hook after a .gd edit: 4 spaces->tab, var := -> var =, then the 5 TASK-057 checks + audit
python3 .dsh/plugins/godot4-ai-toolkit/tools/godot_readiness_runner.py --project GAME # master-runner: 4 stages -> PASS/WARN/FAIL -> 0-100/100
python3 .dsh/plugins/godot4-ai-toolkit/tools/dsh_mcp_godot.py --bugs               # fresh ERROR/SCRIPT ERROR/[WARN_DEAD_FEATURE] after last [BOOT]
python3 .dsh/plugins/godot4-ai-toolkit/tools/dsh_workflow_pilot.py --sync-registry  # BLOCKED tasks whose deps are all COMPLETED -> READY
```

## Readiness score (TASK-057)

Stage weights: 1. gd pre-compiler 40, 2. .tscn/.tres audit 25, 3. game log (no SCRIPT ERROR after last [BOOT], `LOGS/latest_runtime.log` or `06_PRODUCTION/orchestrator/logs/game_runtime.log`) 20, 4. smoke report (`LOGS/latest_smoke_report.txt` non-empty + OK) 15. PASS = full weight, WARN = half, FAIL = 0. `>= 95/100` is the acceptance bar (observed: GAME 100/100).

## Limits

- Does not touch `.env`, `00_PROJECT_MANAGEMENT/`, `08_AI_ORCHESTRATION/` (outside package write_paths).
- Godot headless is unavailable in the sandbox (TASK-022: flatpak 'Невозможно выделить идентификатор экземпляра') - the engine parser is skipped unless a reachable flatpak exists; the static audit (`--audit`, one path per call) + `post_write_guard.py` (exactly one `.gd` in argv[1]) + a column-0 scan are the substitute gate.
- Logs: only the session after the last `[BOOT]` is scanned.
