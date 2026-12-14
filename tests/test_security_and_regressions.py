import zipfile
from pathlib import Path

import pytest

import cli
from core.code_scanner import scan_codebase_to_spec
from core.doc_reader import RequirementsDocReader
from core.dsl_parser import (
    parse_class_method,
    parse_class_relation,
    parse_comm_path,
    parse_component_relation,
    parse_sequence_message,
)
from core.memory import ArchitectureKnowledgeGraph
from core.models import ClassNode, DeployNode
from core.state import ProjectState
from exporters.layout_engine import (
    ComponentArchitectureLayout,
    DeploymentTopologyLayout,
    HierarchicalClassLayout,
)
from mcp_tools import tools


def test_dsl_colons_and_generic_params():
    seq = parse_sequence_message("API -> Client : JSON {status: 200}")
    assert seq["source"] == "API"
    assert seq["target"] == "Client"
    assert seq["name"] == "JSON {status: 200}"

    cp = parse_comm_path("Client -- Server : HTTPS:443")
    assert cp["source"] == "Client"
    assert cp["target"] == "Server"
    assert cp["protocol"] == "HTTPS:443"

    cr = parse_component_relation("API ..> DB : TCP:5432")
    assert cr["source"] == "API"
    assert cr["target"] == "DB"
    assert cr["name"] == "TCP:5432"

    cls_rel = parse_class_relation("Client -- Server : HTTP:443")
    assert cls_rel["source"] == "Client"
    assert cls_rel["target"] == "Server"
    assert cls_rel["name"] == "HTTP:443"

    meth = parse_class_method("+ run(data: dict[str, int], cache: Map<String, List<int>>): void")
    assert meth["name"] == "run"
    assert len(meth["params"]) == 2
    assert meth["params"][0] == {"name": "data", "type": "dict[str, int]", "direction": "in"}
    assert meth["params"][1] == {"name": "cache", "type": "Map<String, List<int>>", "direction": "in"}


def test_erd_fk_heuristic_no_false_positives():
    st = ProjectState()
    st.clear("FKTest")
    warnings = []
    tools._populate_erd(
        {
            "entities": [
                {
                    "name": "orders",
                    "columns": [
                        "id: int4 PK",
                        "user_id: int4",
                        "accountId: int4",
                        "paid: bool",
                        "is_valid: bool",
                        "uuid: uuid",
                        "guid: uuid",
                        "grid: varchar(50)",
                    ],
                }
            ]
        },
        warnings,
    )
    ent = st.find_entity("orders")
    flags = {c.name: c.is_fk for c in ent.columns}
    assert flags["user_id"] is True
    assert flags["accountId"] is True
    assert flags["paid"] is False
    assert flags["is_valid"] is False
    assert flags["uuid"] is False
    assert flags["guid"] is False
    assert flags["grid"] is False


def test_note_anchor_does_not_leak_into_deployment_relations():
    st = ProjectState()
    st.clear("DeployNoteTest")
    dn = DeployNode(name="App Server")
    st.add_node(dn)
    st.add_note("Runs .NET 8", target="App Server")
    assert st.deployment_relations == []
    assert any(r.type == "Anchor" for r in st.relations)


def test_hierarchy_cycle_prevention_and_layout_safety():
    st = ProjectState()
    st.clear("CycleTest")
    st.create_package("Root")
    st.create_package("A", "Root")
    st.create_package("B", "A")
    with pytest.raises(ValueError, match="cycle"):
        st.create_package("A", "B")

    # Even if state were manually corrupted, recursive layout engines must not RecursionError
    pkg_a = st.find_package("A")
    pkg_b = st.find_package("B")
    pkg_b.child_package_ids.append(pkg_a.id)
    placements = HierarchicalClassLayout().layout(st)
    assert pkg_a.id in placements

    # Same for deployment and component layout helpers
    st.clear("CycleTest2")
    tools._populate_deployment({"nodes": ["N1 @N2", "N2 @N1"]}, [])
    DeploymentTopologyLayout().layout(st)
    tools._populate_components({"components": ["C1 @C2", "C2 @C1"]}, [])
    ComponentArchitectureLayout().layout(st)


def test_build_diagram_rolls_back_on_error(monkeypatch):
    st = ProjectState()
    st.clear("RollbackTest")
    st.add_node(ClassNode(name="ExistingClass"))

    with pytest.raises(tools._MCPToolError):
        tools.build_diagram(
            diagram_type="class",
            spec={"classes": ["NewClass"], "relations": [{"source": "NewClass", "target": "ExistingClass", "type": "INVALID_TYPE"}]},
            mode="append",
        )

    assert st.find_class("ExistingClass") is not None
    assert st.find_class("NewClass") is None


def test_patch_diagram_remove_cleans_containers_and_warns_missing(monkeypatch):
    st = ProjectState()
    st.clear("PatchCleanTest")
    monkeypatch.setattr(tools, "check_vp_bridge", lambda: None)

    tools._populate_classes({"packages": ["Core"], "classes": [{"name": "Order", "package": "Core"}]}, [])
    tools._populate_sequence({"lifelines": ["User", "API"], "messages": ["User -> API : login()"]}, [])

    res = tools.patch_diagram(
        ops=[
            {"op": "remove", "element": "Order"},
            {"op": "remove", "element": "API"},
            {"op": "remove", "element": "DoesNotExist"},
        ],
        sync=False,
    )
    assert "DoesNotExist" in res
    assert st.find_class("Order") is None
    assert st.find_package("Core").class_ids == []
    assert st.find_lifeline("API") is None
    assert st.seq_messages == []


def test_memory_retires_removed_nodes_and_unique_obs_ids(tmp_path):
    graph = ArchitectureKnowledgeGraph(project_dir=str(tmp_path))
    st = ProjectState()
    st.clear("MemRetire")
    tools._populate_classes({"classes": ["Order", "Legacy"]}, [])
    graph.sync_from_state(st, action_note="build ClassDiagram")
    assert "class:legacy" in graph._active_nodes()

    st.remove_element("Legacy")
    graph.sync_from_state(st, action_note="patch")
    assert "class:legacy" not in graph._active_nodes()
    assert graph.nodes["class:legacy"]["deleted_at"] is not None

    # After trimming observations, next VP drift ID must stay unique
    for i in range(105):
        graph.add_observation(f"decision {i}", category="decision")
    graph.save()
    graph2 = ArchitectureKnowledgeGraph(project_dir=str(tmp_path))
    graph2.sync_from_vp_project({
        "project": "MemRetire",
        "diagrams": [{"name": "Class Diagram", "shapes": [{"name": "NewManual", "type": "Class"}], "connectors": []}],
    })
    ids = [o["id"] for o in graph2.observations]
    assert len(ids) == len(set(ids))


def test_doc_reader_limits_and_heading_detection(tmp_path):
    # Test heading style classifier does not false-positive on ListParagraph1
    assert RequirementsDocReader._heading_level("ListParagraph1") == 0
    assert RequirementsDocReader._heading_level("Normal1") == 0
    assert RequirementsDocReader._heading_level("Heading1") == 1
    assert RequirementsDocReader._heading_level("Heading 2") == 2

    # Test valid minimal docx via zipfile fallback
    docx_path = tmp_path / "spec.docx"
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Architecture</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:pStyle w:val="ListParagraph1"/></w:pPr><w:r><w:t>Bullet item</w:t></w:r></w:p>'
        '</w:body></w:document>'
    )
    with zipfile.ZipFile(docx_path, "w") as z:
        z.writestr("word/document.xml", xml)

    text = RequirementsDocReader.read_document(str(docx_path))
    assert "# Architecture" in text
    assert "# Bullet item" not in text
    assert "Bullet item" in text


def test_code_scanner_skips_minified_and_strips_sql_block_comments(tmp_path):
    (tmp_path / "app.min.js").write_text("class MinifiedJunk { a: number; }", encoding="utf-8")
    (tmp_path / "schema.sql").write_text(
        "/* CREATE TABLE fake_commented (id int); */\n"
        "CREATE TABLE users (id int4 PRIMARY KEY, email varchar(255) NOT NULL);\n",
        encoding="utf-8",
    )
    cls_spec, _ = scan_codebase_to_spec(str(tmp_path), diagram_type="class")
    assert all(c["name"] != "MinifiedJunk" for c in cls_spec["classes"])

    erd_spec, _ = scan_codebase_to_spec(str(tmp_path), diagram_type="erd")
    names = [e["name"] for e in erd_spec["entities"]]
    assert "users" in names
    assert "fake_commented" not in names


def test_cli_uninstall_refuses_non_plugin_dir_and_safe_filename(tmp_path):
    random_dir = tmp_path / "important_user_folder"
    random_dir.mkdir()
    marker = random_dir / "keep_me.txt"
    marker.write_text("do not delete", encoding="utf-8")

    rc = cli.uninstall_plugin(str(random_dir))
    assert rc == 1
    assert marker.exists()

    assert tools._safe_filename("../../evil/name:v2*") == "evil_name_v2"
