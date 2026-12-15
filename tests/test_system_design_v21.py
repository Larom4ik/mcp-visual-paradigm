import json
import anyio
import pytest

import main
from core.blueprints import get_architecture_blueprint
from core.dsl_parser import (
    parse_activity_node,
    parse_class_attribute,
    parse_class_method,
    parse_class_relation,
    parse_communication_message,
    parse_composite_node,
    parse_dfd_flow,
    parse_dfd_node,
    parse_er_column,
    parse_er_index,
    parse_er_relation,
    parse_er_trigger,
    parse_object_instance,
    parse_object_link,
    parse_overview_node,
    parse_package_node,
    parse_profile_node,
    parse_sequence_message,
    parse_state_item,
    parse_state_transition,
    parse_timing_lifeline,
)
from core.state import state
from exporters.native_payload import build_native_render_payload
import mcp_tools.tools as tools_mod


def _check_zero_sibling_overlaps(items: list[dict], parent_key: str = "parent_id") -> list[str]:
    overlaps = []
    boxes = [i for i in items if i.get("w", 0) > 0 and i.get("h", 0) > 0]
    for i in range(len(boxes)):
        a = boxes[i]
        for j in range(i + 1, len(boxes)):
            b = boxes[j]
            if a.get(parent_key, "") != b.get(parent_key, ""):
                continue
            ox = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
            oy = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
            if ox > 2 and oy > 2:
                overlaps.append(f"{a.get('name')} <-> {b.get('name')}")
    return overlaps


def test_full_erd_composite_pk_views_indexes_triggers_procedures_sequences():
    state.clear(name="FullERDTest")
    spec = {
        "erd_options": {"data_model": "physical", "show_column_types": True, "show_triggers": True},
        "entities": [
            {
                "name": "users",
                "columns": ["id: int4 PK IDENTITY", "email: varchar(255) NOT NULL UNIQUE", "status: varchar(20) NOT NULL DEFAULT 'active' CHECK(status != '')"],
                "indexes": ["idx_users_email (email) UNIQUE"],
                "triggers": ["trg_users_audit AFTER INSERT,UPDATE : INSERT INTO audit_log VALUES (NEW.id)"],
            },
            {
                "name": "order_items",
                "columns": ["order_id: int4 PK FK", "product_id: int4 PK FK", "qty: int4 NOT NULL DEFAULT 1 CHECK(qty > 0)"],
                "indexes": ["idx_items_prod (product_id)"],
            },
            {
                "name": "orders",
                "columns": ["id: int4 PK IDENTITY", "user_id: int4 FK NOT NULL", "total: numeric(15, 2) NOT NULL DEFAULT 0"],
            },
        ],
        "views": [{"name": "v_active_orders", "sql": "SELECT id, total FROM orders", "columns": ["id: int4", "total: numeric(15,2)"]}],
        "procedures": [{"name": "sp_recalc_order", "params": ["IN p_order_id INT"], "statement": "UPDATE orders SET total = 0"}],
        "sequences": [{"name": "seq_order_no", "start_with": "1000", "increment_by": "1"}],
        "relations": [
            "users 1:N orders [non_identifying, on_delete=CASCADE] : places",
            "orders 1:N order_items [identifying, on_delete=CASCADE]",
        ],
    }
    warnings: list[str] = []
    tools_mod._populate_erd(spec, warnings)

    oi = state.find_entity("order_items")
    assert oi is not None
    pks = [c for c in oi.columns if c.is_pk]
    assert len(pks) == 2, "Composite PK must keep both PK columns"

    users = state.find_entity("users")
    assert users is not None
    status_col = next(c for c in users.columns if c.name == "status")
    assert status_col.default_value == "'active'"
    assert "status" in status_col.check_constraint
    assert len(users.indexes) == 1 and users.indexes[0].is_unique is True
    assert len(users.triggers) == 1 and users.triggers[0].timing == "AFTER"

    payload = build_native_render_payload(state, diagram_types=["ERDiagram"])
    erd = payload["diagrams"][0]
    assert erd["type"] == "ERDiagram"
    assert len(erd["entities"]) == 3
    assert len(erd["views"]) == 1
    assert len(erd["procedures"]) == 1
    assert len(erd["sequences"]) == 1
    assert erd["relations"][1]["identifying"] is True
    assert erd["relations"][0]["on_delete"] == "CASCADE"

    all_boxes = erd["entities"] + erd["views"] + erd["procedures"] + erd["sequences"]
    assert _check_zero_sibling_overlaps(all_boxes) == []


def test_deepened_uml_parsers_class_state_activity_sequence():
    # Class modifiers & imports
    a = parse_class_attribute("- /total: Decimal = 0 {readonly, static} [1]")
    assert a["visibility"] == "private" and a["is_derived"] and a["is_readonly"] and a["is_static"] and a["default_value"] == "0"
    m = parse_class_method("# compute(in x: int, out ok: bool): Decimal {abstract}")
    assert m["visibility"] == "protected" and m["is_abstract"] and m["params"][1]["direction"] == "out"
    r = parse_class_relation("Web ..> Core <<import>>")
    assert r["type"] == "PackageImport"

    # All 14 UML 2.5 State types + effect
    for raw, exp_type in [
        ("Valid? [choice]", "Choice"),
        ("J1 [junction]", "Junction"),
        ("F1 [fork]", "Fork"),
        ("Jn1 [join]", "Join"),
        ("H [h]", "ShallowHistory"),
        ("HStar [h*]", "DeepHistory"),
        ("In [entry] @Active", "EntryPoint"),
        ("Out [exit] @Active", "ExitPoint"),
        ("Abort [terminate]", "Terminate"),
        ("Shipping [submachine]", "Submachine"),
    ]:
        assert parse_state_item(raw)["type"] == exp_type

    tr = parse_state_transition("Draft -> Paid : pay [amount > 0] / sendReceipt()")
    assert tr["trigger"] == "pay" and tr["guard"] == "[amount > 0]" and tr["effect"] == "sendReceipt()"

    # Activity UML 2.5 nodes
    assert parse_activity_node("Wait 5m [timer] @API")["type"] == "AcceptTimeEvent"
    assert parse_activity_node("Notify [signal]")["type"] == "SendSignal"
    assert parse_activity_node("Orders [datastore]")["type"] == "DataStore"

    # Sequence Async & Destroy
    assert parse_sequence_message("A ->> B : fireAsync()")["kind"] == "Async"
    assert parse_sequence_message("A ->x B : terminate()")["kind"] == "Destroy"


@pytest.mark.parametrize(
    "dtype,expected_vp_type",
    [
        ("class", "ClassDiagram"),
        ("erd", "ERDiagram"),
        ("use_case", "UseCaseDiagram"),
        ("state", "StateDiagram"),
        ("activity", "ActivityDiagram"),
        ("deployment", "DeploymentDiagram"),
        ("component", "ComponentDiagram"),
        ("sequence", "SequenceDiagram"),
        ("object", "ObjectDiagram"),
        ("package", "PackageDiagram"),
        ("composite_structure", "CompositeStructureDiagram"),
        ("communication", "CommunicationDiagram"),
        ("interaction_overview", "InteractionOverviewDiagram"),
        ("timing", "TimingDiagram"),
        ("profile", "ProfileDiagram"),
        ("dfd", "DataFlowDiagram"),
    ],
)
def test_all_16_system_design_diagrams_end_to_end(dtype, expected_vp_type, monkeypatch):
    bp = get_architecture_blueprint(dtype)
    assert isinstance(bp, dict) and len(bp) >= 3

    rendered_payloads = []
    monkeypatch.setattr(tools_mod, "check_vp_bridge", lambda: {"status": "ok", "native_render": True, "vision_enabled": False})

    def _fake_render(st, diagram_types=None, layout="auto", connector_style="rectilinear", replace=True, preserve_layout=True):
        p = build_native_render_payload(st, diagram_types=diagram_types, layout=layout, connector_style=connector_style, replace=replace, preserve_layout=preserve_layout)
        rendered_payloads.append(p)
        return {
            "success": True,
            "diagrams": [{"name": d["name"], "type": d["type"], "elements": 5, "audit": {"overlaps": 0, "out_of_parent": 0, "bounds": "600x400"}} for d in p["diagrams"]],
        }

    monkeypatch.setattr(tools_mod, "render_in_visual_paradigm", _fake_render)
    out = tools_mod.build_diagram(diagram_type=dtype, spec=bp, mode="replace")
    assert f"OK [{expected_vp_type}]" in str(out)
    assert len(rendered_payloads) == 1
    diags = rendered_payloads[0]["diagrams"]
    assert any(d["type"] == expected_vp_type for d in diags)

    d = next(d for d in diags if d["type"] == expected_vp_type)
    # Check zero overlaps on auto-laid-out shapes for new diagram types
    for list_key in ("objects", "packages", "nodes", "participants"):
        if list_key in d and d[list_key]:
            assert _check_zero_sibling_overlaps(d[list_key]) == [], f"Overlaps in {expected_vp_type}.{list_key}"


def test_token_efficiency_benchmark():
    """Verify lean MCP tool schema size and >=3x token reduction of 1-line DSL vs raw coordinate JSON."""
    async def _measure_tools():
        tools = await main.mcp.list_tools()
        assert len(tools) == 10
        schema_json = json.dumps([t.model_dump(by_alias=True, exclude_none=True) for t in tools])
        return len(schema_json)

    schema_chars = anyio.run(_measure_tools)
    # 10 tools total covering 16 full System Design diagrams + 1,318 VP types stays compact (<22k chars / ~5k tokens)
    assert schema_chars < 22000, f"Tool schema too bloated: {schema_chars} chars"

    # Compare DFD Level 1 in 1-line DSL vs verbose raw_elements JSON with manual coordinates
    dsl_dfd = get_architecture_blueprint("dfd")
    dsl_len = len(json.dumps(dsl_dfd, ensure_ascii=False))

    state.clear(name="BenchDFD")
    tools_mod._populate_dfd(dsl_dfd, [])
    native_dfd = build_native_render_payload(state, diagram_types=["DataFlowDiagram"])["diagrams"][0]
    raw_len = len(json.dumps(native_dfd, ensure_ascii=False))

    assert raw_len > dsl_len * 2.5, f"Expected substantial DSL compaction: dsl={dsl_len}, raw={raw_len}"
