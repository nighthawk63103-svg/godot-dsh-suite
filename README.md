[English](README.md) | [Русский](README.ru.md)

# godot-dsh-suite

Package version: **1.1.0** (2026-12-25).

A DeepSeek Harness plugin that checks and fixes Godot 4.8 projects.
It lives in its own folder and works in any project: it only reads and edits
your game scripts, scenes and resources, and never touches anything else.

## What it does

- Audits .gd scripts, .tscn scenes and .tres resources for common Godot 4.8
  mistakes: leading spaces instead of tabs, mixed indentation, duplicate
  class_name, missing const X = preload(...), old API names (has_tree(),
  billboard_mode, initial_speed_min/max, initial_scale_min/max), unbalanced
  () [] {} brackets, wrong load_steps, duplicate func names, wrong
  PackedStringArray(...) calls.
- Checks boss resources (GAME/resources/enemies/*.tres) and bylichki
  resources (GAME/resources/bylichki/*.tres): the files exist, the script
  reference is present, the [resource] section is there, load_steps is right.
- Fixes some problems on its own: load_steps in scenes and resources, and
  after a script change it turns leading 4 spaces into tabs and normalises
  var x := outside const to var x =.
- Reads the last game session from game_runtime.log / last_godot_run.log
  and lists only fresh errors: ERROR, SCRIPT ERROR and [WARN_DEAD_FEATURE],
  after the last [BOOT].
- Searches the project's lore and knowledge base (--search "query").
- Builds .glb models through Blender. When Blender is not installed it
  prints how to install it instead of failing.
- Runs as an MCP server (stdio JSON-RPC 2.0) that DeepSeek Harness starts
  from plugin.json.

## Install in one minute

1. Open the Plugins page in DeepSeek Harness (side panel, profile plugins).
2. Click + Add plugin.
3. Type the local folder path into the "package or address" field:
   ~/godot-dsh-suite
4. Confirm. DeepSeek Harness copies the folder into your profile and reads
   plugin.json:
   - skills - the three skills below;
   - commands - the four slash commands below;
   - mcpServers.godot-dsh-tools - the stdio MCP server
     (python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --mcp).
5. Open the plugin page and check that the skills (godot-static-guard,
   godot-runtime-debugger, blender-3d-generator) and the commands
   (audit-game, fix-log, next-task, make-3d) are listed.

The plugin does not need .dsh-plugin/index.json for a local install - that
file is only for the marketplace listing.

## Commands and skills

### Slash commands

| Command | What it does |
|---|---|
| /audit-game | Checks the project: python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --audit (default GAME, or --audit <path>). |
| /fix-log | Reads fresh bugs from the last session, fixes them, runs the post-hook, audits again, writes a lesson into the knowledge base. |
| /next-task | Takes the next READY task from 00_PROJECT_MANAGEMENT/TASK_REGISTRY.md, works only inside its write_paths, audits the changed files, updates the task status. |
| /make-3d <description> | Scaffolds a Blender generator script, you add the geometry, then it builds <name>.glb into GAME/assets/models/. |

### Skills

- godot-static-guard - static audit and auto-fix of Godot 4.8 code and
  scenes (leading spaces, var :=, duplicate names, brackets, load_steps).
- godot-runtime-debugger - work with the game runtime log and the fresh
  bugs of the last session.
- blender-3d-generator - scaffold Blender generator scripts and build
  .glb models.

The MCP server godot-dsh-tools exposes three tools: godot_static_audit,
read_latest_game_bugs, search_lore_and_kb.

## Run examples

```bash
# 1. Audit the whole project (project root = folder that contains GAME/)
cd <PROJECT_ROOT>
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --audit
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --audit GAME/scenes

# 2. Fix load_steps after editing a scene, then run the post-hook on a script
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --fix-load-steps GAME/scenes/room.tscn
python3 ${PLUGIN_ROOT}/tools/post_write_guard.py GAME/scripts/ui/tactical_hud.gd

# 3. Fresh bugs from the last session, then a lesson in the knowledge base
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --bugs
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --lesson "signals with different arg counts -> lambda func(_src: Variant = null)"

# 4. Search the lore and knowledge base
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --search "pause"

# 5. Blender: check, scaffold, build .glb
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_blender.py --check
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_blender.py --scaffold barrel
# add the geometry in GAME/assets/models/barrel_gen.py
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_blender.py --script GAME/assets/models/barrel_gen.py --out barrel.glb

# 6. MCP mode (stdio JSON-RPC 2.0) - DeepSeek Harness starts it from plugin.json
python3 ${PLUGIN_ROOT}/tools/dsh_mcp_godot.py --mcp
```

The plugin finds the project root like this: DSH_PROJECT_ROOT, then search up
from the current folder for a directory with GAME/, then the current folder.

## Limits

- It does not touch .env, 00_PROJECT_MANAGEMENT/, 08_AI_ORCHESTRATION/.
- Log reading covers only the last session after the last [BOOT];
  last_godot_run.log may be missing - that is normal.
- --fix and the post-hook only write to .gd files of the project.
- --scaffold never overwrites an existing generator; the bridge only writes
  into GAME/assets/models/.

## Repository layout

```
godot-dsh-suite/
|-- plugin.json   # manifest (relative ${PLUGIN_ROOT} paths)
|-- README.md     # this file (English)
|-- README.ru.md  # Russian version
|-- LICENSE       # MIT
|-- commands/     # /audit-game /fix-log /next-task /make-3d
|-- skills/       # godot-static-guard, godot-runtime-debugger, blender-3d-generator
|-- tools/        # dsh_mcp_godot.py, post_write_guard.py, dsh_mcp_blender.py
`-- knowledge/    # Godot 4.8 reference books from the project KB
```
