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
        assert len(tools) == 10
        names = {t.name for t in tools}
        assert "vp_catalog" in names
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


def test_universal_style_metadata_and_raw_diagram_payload():
    from core.models import ClassNode
    from core.state import ProjectState
    from exporters.native_payload import build_native_render_payload
    from mcp_tools.tools import _norm_diagram_type, _populate_universal_extras

    st = ProjectState("StyleTest")
    st.clear(name="StyleTest")
    cls = ClassNode(
        name="Order",
        style={"fill": "#E8F4FD", "line": {"color": "#2B6CB0", "weight": 2.0}},
        stereotypes=["entity", "aggregateRoot"],
        tagged_values={"owner": "billing", "tier": 1},
        vp_properties={"leaf": True},
    )
    st.add_node(cls)
    st.diagram_styles["ClassDiagram"] = {"background": "#FAFAFA", "show_tagged_values": True}
    st.element_styles["ClassDiagram"] = {"Order": {"font": {"bold": True, "size": 12}}}

    payload = build_native_render_payload(st)
    assert len(payload["diagrams"]) == 1
    d = payload["diagrams"][0]
    assert d["diagram_style"]["background"] == "#FAFAFA"
    assert d["element_styles"]["Order"]["font"]["bold"] is True
    c_out = d["classes"][0]
    assert c_out["style"]["fill"] == "#E8F4FD"
    assert c_out["stereotypes"] == ["entity", "aggregateRoot"]
    assert c_out["tagged_values"]["owner"] == "billing"
    assert c_out["vp_properties"]["leaf"] is True

    # Standalone universal/raw diagram (any of the 89 VP diagram types)
    assert _norm_diagram_type("raw", "ObjectDiagram") == "ObjectDiagram"
    assert _norm_diagram_type("TimingDiagram") == "TimingDiagram"
    st.clear(name="RawTest")
    _populate_universal_extras(
        "ObjectDiagram",
        {
            "raw_elements": [{"id": "o1", "vp_model_type": "InstanceSpecification", "name": "order1 : Order"}],
            "raw_connectors": [{"vp_model_type": "Link", "source_id": "o1", "target_id": "o1"}],
        },
    )
    raw_payload = build_native_render_payload(st)
    assert len(raw_payload["diagrams"]) == 1
    assert raw_payload["diagrams"][0]["type"] == "ObjectDiagram"
    assert len(raw_payload["diagrams"][0]["raw_elements"]) == 1
    assert len(raw_payload["diagrams"][0]["raw_connectors"]) == 1


def test_patch_diagram_live_ops_mirror_in_memory(monkeypatch):
    from core.models import ClassNode
    from core.state import state
    import mcp_tools.tools as tools_mod

    state.clear(name="LivePatchTest")
    state.add_node(ClassNode(name="Invoice"))

    captured = {}

    def _fake_patch_live(ops, diagram_name=None):
        captured["ops"] = ops
        captured["diagram_name"] = diagram_name
        return {"success": True, "diagram": diagram_name or "Class Diagram", "applied": ["set_style(Invoice)"]}

    monkeypatch.setattr(tools_mod, "patch_vp_live", _fake_patch_live)
    monkeypatch.setattr(tools_mod, "check_vp_bridge", lambda: {"status": "ok", "vision_enabled": False})

    out = tools_mod.patch_diagram(
        ops=[
            {"op": "set_style", "target": "Invoice", "style": {"fill": "#FEFCE8"}},
            {"op": "add_stereotype", "target": "Invoice", "stereotype": "aggregate"},
            {"op": "set_tagged_value", "target": "Invoice", "key": "owner", "value": "finance"},
        ],
        diagram_name="Billing Class",
    )
    assert "Live Patch" in str(out)
    assert captured["diagram_name"] == "Billing Class"
    assert len(captured["ops"]) == 3
    inv = state.find_class("Invoice")
    assert inv is not None
    assert inv.style["fill"] == "#FEFCE8"
    assert "aggregate" in inv.stereotypes
    assert inv.tagged_values["owner"] == "finance"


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
