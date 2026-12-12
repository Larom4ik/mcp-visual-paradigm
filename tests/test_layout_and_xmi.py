import xml.etree.ElementTree as ET

from core.models import (
    ActorNode,
    AttributeModel,
    ClassNode,
    ClassRelation,
    ColumnModel,
    ComponentNode,
    ComponentRelation,
    DeployNode,
    EntityNode,
    ERRelation,
    UCRelation,
    UseCaseNode,
)
from core.state import ProjectState
from exporters.layout_engine import (
    ComponentArchitectureLayout,
    DeploymentTopologyLayout,
    ERDClusterLayout,
    HierarchicalClassLayout,
    UseCaseTierLayout,
)
from exporters.native_payload import build_native_render_payload
from exporters.xmi_builder import XMIBuilder


def _assert_no_overlap(placements, ids):
    boxes = [(i, placements[i]) for i in ids if i in placements]
    for idx in range(len(boxes)):
        id_a, a = boxes[idx]
        for jdx in range(idx + 1, len(boxes)):
            id_b, b = boxes[jdx]
            overlap_x = a.x < b.x + b.width and b.x < a.x + a.width
            overlap_y = a.y < b.y + b.height and b.y < a.y + a.height
            assert not (overlap_x and overlap_y), f"Overlap between {id_a} and {id_b}"


def test_layout_engines_have_zero_overlaps():
    st = ProjectState("LayoutSuite")
    st.clear(name="LayoutSuite")

    c1 = ClassNode(name="Order", attributes=[AttributeModel(name="id", type="uuid")])
    c2 = ClassNode(name="OrderItem", attributes=[AttributeModel(name="qty", type="int")])
    c3 = ClassNode(name="OrderService")
    for c in (c1, c2, c3):
        st.add_node(c)
    st.add_relation(ClassRelation(source_id=c1.id, target_id=c2.id, type="Composition"))
    st.add_relation(ClassRelation(source_id=c3.id, target_id=c1.id, type="Usage"))

    cls_p = HierarchicalClassLayout().layout(st)
    _assert_no_overlap(cls_p, [c1.id, c2.id, c3.id])

    e1 = EntityNode(name="users", columns=[ColumnModel(name="id", type="int4", is_pk=True)])
    e2 = EntityNode(name="orders", columns=[ColumnModel(name="id", type="int4", is_pk=True), ColumnModel(name="user_id", type="int4", is_fk=True)])
    e3 = EntityNode(name="payments", columns=[ColumnModel(name="id", type="int4", is_pk=True), ColumnModel(name="order_id", type="int4", is_fk=True)])
    for e in (e1, e2, e3):
        st.add_node(e)
    st.add_relation(ERRelation(source_id=e1.id, target_id=e2.id, type="1:N"))
    st.add_relation(ERRelation(source_id=e2.id, target_id=e3.id, type="1:N"))

    erd_p = ERDClusterLayout().layout(st)
    _assert_no_overlap(erd_p, [e1.id, e2.id, e3.id])

    act = ActorNode(name="User")
    u1 = UseCaseNode(name="Login")
    u2 = UseCaseNode(name="Audit")
    for n in (act, u1, u2):
        st.add_node(n)
    st.add_relation(UCRelation(source_id=act.id, target_id=u1.id, type="Association"))
    st.add_relation(UCRelation(source_id=u1.id, target_id=u2.id, type="Include"))
    uc_p = UseCaseTierLayout().layout(st)
    _assert_no_overlap(uc_p, [act.id, u1.id, u2.id])

    comp1 = ComponentNode(name="Web")
    comp2 = ComponentNode(name="API", component_type="Interface")
    comp3 = ComponentNode(name="Backend")
    for n in (comp1, comp2, comp3):
        st.add_node(n)
    st.add_relation(ComponentRelation(source_id=comp1.id, target_id=comp2.id, type="Usage"))
    st.add_relation(ComponentRelation(source_id=comp3.id, target_id=comp2.id, type="Realization"))
    comp_p = ComponentArchitectureLayout().layout(st)
    _assert_no_overlap(comp_p, [comp1.id, comp2.id, comp3.id])

    d1 = DeployNode(name="Client PC", node_type="Device")
    d2 = DeployNode(name="App Server", node_type="Device")
    st.add_node(d1)
    st.add_node(d2)
    dep_p = DeploymentTopologyLayout().layout(st)
    _assert_no_overlap(dep_p, [d1.id, d2.id])

    payload = build_native_render_payload(st)
    assert len(payload["diagrams"]) >= 5


def test_xmi_builder_generates_valid_xml(tmp_path):
    st = ProjectState("XmiCheck")
    st.clear(name="XmiCheck")
    st.add_node(ClassNode(name="Account", attributes=[AttributeModel(name="balance", type="decimal")]))
    st.add_node(EntityNode(name="accounts", columns=[ColumnModel(name="id", type="int4", is_pk=True)]))

    out = tmp_path / "model.xmi"
    written = XMIBuilder(st).export(str(out))
    tree = ET.parse(written)
    assert tree.getroot().tag.endswith("XMI")
