"""dsh_tools - пакет расширений DeepSeek Harness (DSH) для проекта «Ваш проект Godot 4».

Состав:
  dsh_mcp_godot.py    - локальный MCP-сервер (stdio JSON-RPC) + CLI: --audit / --bugs / --search / --fix / --lesson / --selftest
  post_write_guard.py - пост-хук авто-исправления .gd (пробелы->табы, var := -> var =) + аудит
  dsh_mcp_blender.py  - мост DSH <-> Blender: сборка .glb в GAME/assets/models/

Правила переноса: пакет поставляется внутри плагина ${PLUGIN_ROOT}/tools/ и вызывается
относительно корня потребляющего проекта (env DSH_PROJECT_ROOT или авто-поиск GAME/).
"""
