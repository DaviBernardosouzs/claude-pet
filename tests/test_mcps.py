from claude_pet import mcps

SAMPLE = """Checking MCP server health…

claude.ai Claude Docs: https://api.anthropic.com/v1/pages/mcp - ✔ Connected
plugin:virlo:virlo: https://dev.virlo.ai/api/mcp/mcp (HTTP) - ! Needs authentication
plugin:finance:snowflake:  (HTTP) - - Not configured
plugin:finance:google calendar:  (HTTP) - ✗ Failed to connect
context7: npx -y @upstash/context7-mcp - ✔ Connected
"""

def test_parse_list_states_and_kinds():
    items = {m.name: m for m in mcps.parse_list(SAMPLE)}
    assert list(items) == ["claude.ai Claude Docs", "plugin:virlo:virlo", "plugin:finance:snowflake", "plugin:finance:google calendar", "context7"]
    assert items["claude.ai Claude Docs"].state == "connected" and items["claude.ai Claude Docs"].kind == "conector do claude.ai"
    assert items["plugin:virlo:virlo"].state == "needs-auth" and items["plugin:virlo:virlo"].kind == "plugin"
    assert items["plugin:finance:snowflake"].state == "off" and not items["plugin:finance:snowflake"].configured
    assert items["plugin:finance:google calendar"].state == "failed"
    assert items["context7"].removable and items["context7"].target.startswith("npx") and not items["plugin:virlo:virlo"].removable

def test_tool_prefix_matches_claude_code_naming():
    assert mcps.tool_prefix("context7") == "mcp__context7"
    assert mcps.tool_prefix("plugin:finance:google calendar") == "mcp__plugin_finance_google_calendar"
    assert mcps.tool_prefix("claude.ai Google Drive") == "mcp__claude_ai_Google_Drive"
    assert mcps.disallowed(["a b", "c"]) == ["mcp__a_b", "mcp__c"]

def test_runner_passes_disallowed_tools_only_when_something_is_off(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from claude_pet.runner import ClaudeRunner
    seen = []
    from PySide6.QtCore import QProcess
    monkeypatch.setattr(QProcess, "start", lambda self, prog, args=None: seen.append(list(args or [])))
    monkeypatch.setattr(ClaudeRunner, "_write", lambda self, o: None)
    r = ClaudeRunner("/tmp"); r._spawn(); assert "--disallowedTools" not in seen[-1]
    r2 = ClaudeRunner("/tmp"); r2.mcp_off = ["context7", "claude.ai Google Drive"]; r2._spawn()
    a = seen[-1]; i = a.index("--disallowedTools"); assert a[i + 1:i + 3] == ["mcp__context7", "mcp__claude_ai_Google_Drive"] and all(x.startswith("--") for x in a[i + 3:i + 4])

def test_catalog_commands_are_explicit_npx_packages():
    for name, desc, cmd in mcps.CATALOG:
        assert cmd[0] == "npx" and "-y" in cmd and desc
    assert mcps.add_args("x", ["npx", "-y", "p"]) == ["mcp", "add", "-s", "user", "x", "--", "npx", "-y", "p"]
