import anyio
import pytest

import main
from exporters.native_payload import get_vp_bridge_url
from mcp_tools.tools import _MCPToolError


def test_vp_bridge_url_env_override(monkeypatch):
    monkeypatch.delenv("VP_MCP_PORT", raising=False)
    monkeypatch.delenv("VP_MCP_HOST", raising=False)
    assert get_vp_bridge_url() == "http://127.0.0.1:19842"

    monkeypatch.setenv("VP_MCP_PORT", "21234")
    monkeypatch.setenv("VP_MCP_HOST", "localhost")
    assert get_vp_bridge_url() == "http://localhost:21234"


def test_mcp_tools_annotations_and_errors():
    async def _run():
        tools = await main.mcp.list_tools()
        assert len(tools) == 9
        for t in tools:
            dumped = t.model_dump(by_alias=True, exclude_none=True)
            assert dumped.get("annotations"), f"Missing annotations on {dumped['name']}"
            props = dumped["inputSchema"].get("properties", {})
            for pname, pspec in props.items():
                assert pspec.get("description"), f"Missing description on {dumped['name']}.{pname}"

        with pytest.raises(_MCPToolError):
            await main.mcp.call_tool("read_requirements", {"filepath": "nonexistent_spec_file_12345.docx"})

        res = await main.mcp.call_tool("get_blueprint", {"diagram_type": "class"})
        text = str(res)
        assert "classes" in text

    anyio.run(_run)
