import json

from core.memory import ArchitectureKnowledgeGraph, StyleMemory
from core.models import AttributeModel, ClassNode, ClassRelation, ColumnModel, EntityNode
from core.state import ProjectState


def test_memory_graph_tasks_temporal_drift_and_search(tmp_path):
    legacy = tmp_path / ".vp-mcp" / "architecture_graph.json"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text(
        json.dumps({
            "project_name": "LegacyApp",
            "nodes": {
                "table:audit_log": {
                    "key": "table:audit_log",
                    "kind": "table",
                    "name": "audit_log",
                    "diagrams": ["ER Diagram"],
                    "members": ["id:int4 PK"],
                    "parent": "",
                    "tags": [],
                }
            },
            "edges": [],
            "history": [{"at": "2026-01-01T00:00:00Z", "action": "legacy seed"}],
        }),
        encoding="utf-8",
    )

    g = ArchitectureKnowledgeGraph(project_dir=str(tmp_path))
    assert g.project_name == "LegacyApp"
    assert len(g.query("audit")) == 1

    g.upsert_task("Build ERD", status="pending", diagram_type="erd")
    g.upsert_task("Build Deployment", status="pending", diagram_type="deployment")

    st = ProjectState("FinanceApp")
    st.clear(name="FinanceApp")
    ent = EntityNode(name="Dividends", columns=[ColumnModel(name="id", type="int4", is_pk=True), ColumnModel(name="amount", type="numeric")])
    cls = ClassNode(name="Dividend", attributes=[AttributeModel(name="amount", type="decimal")])
    svc = ClassNode(name="DividendService")
    for n in (ent, cls, svc):
        st.add_node(n)
    st.add_relation(ClassRelation(source_id=svc.id, target_id=cls.id, type="Dependency", name="calculates"))

    stats = g.sync_from_state(st, action_note="build Batch", diagram_types=["ERDiagram", "ClassDiagram"])
    assert stats["cross_links"] >= 1
    assert stats["tasks_done"] == 1
    assert len(g.list_tasks("done")) == 1
    assert len(g.list_tasks("pending")) == 1

    st.relations.clear()
    stats2 = g.sync_from_state(st, action_note="remove dep", diagram_types=["ClassDiagram"])
    assert stats2["closed_edges"] == 1
    assert any("closed" in line for line in g.timeline("DividendService"))

    g.add_observation("Используем numeric(15,2) для сумм дивидендов", category="decision", entity="Dividends")
    assert g.search("дивиденд")["observations"]
    assert g.search("Dividend")["nodes"]

    vp_live = {
        "project": "FinanceApp",
        "diagrams": [{
            "name": "ER Diagram",
            "shapes": [
                {"name": "Dividends", "type": "DBTable", "columns": [
                    {"name": "id", "type": "int4", "is_pk": True},
                    {"name": "amount", "type": "numeric"},
                    {"name": "tax_rate", "type": "numeric"},
                ]},
                {"name": "Shareholders", "type": "DBTable", "columns": [{"name": "id", "type": "int4", "is_pk": True}]},
            ],
            "connectors": [{"from": "Shareholders", "to": "Dividends", "type": "OneToMany", "name": ""}],
        }],
    }
    vp_res = g.sync_from_vp_project(vp_live)
    assert len(vp_res["drift"]) >= 2

    reloaded = ArchitectureKnowledgeGraph(project_dir=str(tmp_path))
    assert len(reloaded.tasks) == 2
    assert reloaded.search("Shareholders")["neighbors"]

    sm = StyleMemory(project_dir=str(tmp_path))
    prof, findings = sm.learn_from_vp_project(vp_live, scope="project")
    assert prof["db_dialect"] == "postgresql"
    assert findings
