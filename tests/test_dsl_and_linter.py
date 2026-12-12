import pytest
from pydantic import ValidationError

from core.dsl_parser import (
    parse_activity_flow,
    parse_activity_node,
    parse_class_attribute,
    parse_class_method,
    parse_class_relation,
    parse_component_node,
    parse_component_relation,
    parse_deployment_node,
    parse_er_column,
    parse_er_relation,
    parse_sequence_lifeline,
    parse_sequence_message,
    parse_state_item,
    parse_state_transition,
    parse_uc_relation,
)
from core.linter import ArchitectureLinter
from core.models import ClassNode, ClassRelation, ColumnModel, EntityNode
from core.state import ProjectState


def test_class_dsl_parsing():
    attr = parse_class_attribute("- amount: numeric(15, 2) [1]")
    assert attr["name"] == "amount"
    assert attr["visibility"] == "private"
    assert "numeric" in attr["type"]

    meth = parse_class_method("+ calculate(rate: float, days: int): decimal")
    assert meth["name"] == "calculate"
    assert meth["return_type"] == "decimal"
    assert len(meth["params"]) == 2

    rel = parse_class_relation("Order *-- 1..* OrderItem : contains")
    assert rel["source"] == "Order"
    assert rel["target"] == "OrderItem"
    assert rel["type"] == "Composition"


def test_erd_dsl_parsing():
    col_pk = parse_er_column("id: int4 PK")
    assert col_pk["name"] == "id"
    assert col_pk["is_pk"] is True

    col_num = parse_er_column("total: numeric(15, 2) NOT NULL")
    assert col_num["type"] == "numeric"
    assert col_num["length"] == 15
    assert col_num["scale"] == 2
    assert col_num["is_nullable"] is False

    rel = parse_er_relation("users 1:N orders")
    assert rel == {"source": "users", "target": "orders", "type": "1:N"}


def test_behavioral_and_infra_dsl_parsing():
    uc = parse_uc_relation("Filter ..> Report <<extend: Filter data>>")
    assert uc["type"] == "Extend"
    assert uc["extension_point"] == "Filter data"

    st = parse_state_item("Main @Active (entry: load; exit: cleanup)")
    assert st["name"] == "Main"
    assert st["parent"] == "Active"
    assert st["entry"] == "load"

    tr = parse_state_transition("Init -> Active : login [valid]")
    assert tr["source"] == "Init"
    assert tr["target"] == "Active"
    assert tr["trigger"] == "login"
    assert tr["guard"] == "[valid]"

    act = parse_activity_node("Valid? [decision] @API")
    assert act["type"] == "Decision"
    assert act["partition"] == "API"

    flow = parse_activity_flow("Valid? -> End [yes]")
    assert flow["guard"] == "[yes]"

    dn = parse_deployment_node(".NET 8 [env] @App Server")
    assert dn["node_type"] == "ExecutionEnvironment"
    assert dn["parent_node"] == "App Server"

    comp = parse_component_node("REST API [interface]")
    assert comp["component_type"] == "Interface"

    crel = parse_component_relation("api ..> REST API : HTTPS/JSON")
    assert crel["source"] == "api"
    assert crel["target"] == "REST API"

    lf = parse_sequence_lifeline("Accountant [actor]")
    assert lf["type"] == "Actor"

    msg = parse_sequence_message("AuthController --> LoginPage : JWT")
    assert msg["kind"] == "Return"


def test_linter_autofixes_missing_pk_and_cycles():
    st = ProjectState("LintTest")
    st.clear(name="LintTest")
    st.add_node(EntityNode(name="orders", columns=[ColumnModel(name="code", type="varchar")]))
    a = ClassNode(name="A")
    b = ClassNode(name="B")
    st.add_node(a)
    st.add_node(b)
    st.add_relation(ClassRelation(source_id=a.id, target_id=b.id, type="Generalization"))
    with pytest.raises(ValidationError):
        ClassRelation(source_id=b.id, target_id=a.id, type="Generalization")

    report = ArchitectureLinter(st).lint(auto_fix=True)
    assert any(i.code == "ERD-001" for i in report.issues)
