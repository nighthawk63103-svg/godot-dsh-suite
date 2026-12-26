"""dsh_tools - пакет расширений DeepSeek Harness (DSH) для проекта «Казематы Вальдбурга».

Состав:
  dsh_mcp_godot.py    - локальный MCP-сервер (stdio JSON-RPC) + CLI: --audit / --bugs / --search / --fix / --lesson / --selftest
  post_write_guard.py - пост-хук авто-исправления .gd (пробелы->табы, var := -> var =) + аудит
  dsh_mcp_blender.py  - мост DSH <-> Blender: сборка .glb в GAME/assets/models/

Правила переноса: пакет копируется в 06_PRODUCTION/dsh_tools/ каждого нового игрового
проекта (05_DEVELOPMENT_BLUEPRINT.md, п.3; 03_ORCHESTRATOR_AND_HARNESS.md).
"""
