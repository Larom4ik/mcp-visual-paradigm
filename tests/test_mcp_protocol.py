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


def test_state_undo_and_preserve_layout_payload():
    from core.models import ClassNode
    from core.state import ProjectState
    from exporters.native_payload import build_native_render_payload

    st = ProjectState("UndoTest")
    st.clear(name="UndoTest")
    st.add_node(ClassNode(name="Original"))
    st.snapshot("before edit")
    st.add_node(ClassNode(name="AddedLater"))
    assert st.find_class("AddedLater") is not None

    payload = build_native_render_payload(st, preserve_layout=True)
    assert payload["preserve_layout"] is True

    label = st.undo()
    assert label == "before edit"
    assert st.find_class("Original") is not None
    assert st.find_class("AddedLater") is None


def test_vision_png_encoding(tmp_path):
    from mcp_tools.tools import _wrap_with_vision_image

    png = tmp_path / "sample.png"
    # Minimal valid 1x1 PNG
    png.write_bytes(
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
        b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    res = _wrap_with_vision_image("Exported PNG", str(png))
    assert isinstance(res, list) and len(res) == 2
    assert res[0].type == "text"
    dumped_img = res[1].model_dump(by_alias=True)
    assert dumped_img["type"] == "image" and dumped_img["mimeType"] == "image/png"
