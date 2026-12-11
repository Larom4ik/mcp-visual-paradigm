"""Entry point for the mcp-visual-paradigm MCP server."""

from mcp_tools.tools import register_all_tools

SYSTEM_INSTRUCTIONS = """You are a senior software architect connected to Visual Paradigm via MCP.

WORKFLOW:
1. Check `vp://style-profile` / `vp://architecture-graph` (or `project_memory(action="summary")`) to follow the user's saved conventions and keep entity names consistent across diagrams.
2. For local repositories, prefer `scan_codebase(path, diagram_type)` instead of reading raw files into context. For specs (.docx/.md/.txt/.json), use `read_requirements(filepath)`.
3. Build complete diagrams in ONE call via `build_diagram(diagram_type, spec, mode="append"|"replace")` using compact 1-line DSL (read `vp://dsl-guide` if needed). Use `patch_diagram(ops)` for small edits.
4. Check the automatic `Geometry Audit` returned by Live Sync; only call `export_diagram(format="png")` when visual verification is explicitly needed.
"""

try:
    from mcp.server.fastmcp import FastMCP
    mcp = FastMCP("mcp-visual-paradigm", instructions=SYSTEM_INSTRUCTIONS)
except (ImportError, ModuleNotFoundError, TypeError):
    from mcp.server.mcpserver import MCPServer
    mcp = MCPServer("mcp-visual-paradigm", instructions=SYSTEM_INSTRUCTIONS)

register_all_tools(mcp)


def main() -> None:
    """Run the MCP server over standard input/output (stdio)."""
    try:
        mcp.run(transport="stdio")
    except TypeError:
        mcp.run()


if __name__ == "__main__":
    main()
