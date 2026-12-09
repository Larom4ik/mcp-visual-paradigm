"""Token-efficient MCP tools for Visual Paradigm architecture modeling.

Exposes 7 focused tools (~80% lower schema token footprint than granular tools):
  1. read_requirements  - read .docx/.md/.txt/.json specifications natively
  2. build_diagram      - build any of 6 diagram types (or batch) using compact DSL or dicts,
                          rendering natively via VP OpenAPI (or XMI fallback when offline)
  3. patch_diagram      - apply batch incremental edits (add/update/remove elements & relations)
  4. layout_diagram     - trigger Visual Paradigm's native auto-layout & orthogonal edge routing
  5. inspect_project    - compact inventory of in-memory model and/or live open VP diagrams
  6. export_diagram     - live OpenAPI sync, standalone XMI 2.1 file, or on-demand PNG export
  7. get_blueprint      - compact golden reference example for any diagram type
"""

import json
import os
from typing import Any, Optional

from core.blueprints import get_architecture_blueprint as _get_blueprint_dict
from core.doc_reader import RequirementsDocReader
from core.dsl_parser import (
    parse_activity_flow,
    parse_activity_node,
    parse_artifact,
    parse_class_attribute,
    parse_class_method,
    parse_class_relation,
    parse_comm_path,
    parse_component_node,
    parse_component_relation,
    parse_deployment_node,
    parse_er_column,
    parse_er_relation,
    parse_named_item,
    parse_sequence_lifeline,
    parse_sequence_message,
    parse_state_item,
    parse_state_transition,
    parse_uc_relation,
)
from core.linter import ArchitectureLinter
from core.models import (
    ActivityFlow,
    ActivityNode,
    ActivityPartitionNode,
    ActorNode,
    ArtifactNode,
    AttributeModel,
    ClassElementType,
    ClassNode,
    ClassRelation,
    ClassRelationType,
    ColumnModel,
    ComponentNode,
    ComponentRelation,
    DeployNode,
    DeploymentRelation,
    EntityNode,
    ERRelation,
    MethodModel,
    MethodParam,
    ParamDirectionType,
    SequenceFragment,
    SequenceLifeline,
    SequenceMessage,
    SequenceOperand,
    StateNode,
    StateType,
    TransitionModel,
    UCRelation,
    UCRelationType,
    UseCaseNode,
    VisibilityType,
)
from core.state import state
from exporters.native_payload import (
    check_vp_bridge,
    export_vp_image,
    import_xmi_in_vp,
    inspect_vp_project,
    layout_in_visual_paradigm,
    render_in_visual_paradigm,
)
from exporters.xmi_builder import XMIBuilder


# ---------------------------------------------------------
# Normalizers
# ---------------------------------------------------------

def _norm_vis(vis: str) -> VisibilityType:
    m: dict[str, VisibilityType] = {
        "+": "public", "-": "private", "#": "protected", "~": "public",
        "public": "public", "private": "private", "protected": "protected",
    }
    return m.get((vis or "public").strip().lower(), "public")


def _norm_class_rel(rel_type: str) -> ClassRelationType:
    allowed: dict[str, ClassRelationType] = {
        "association": "Association",
        "generalization": "Generalization",
        "composition": "Composition",
        "aggregation": "Aggregation",
        "dependency": "Dependency",
        "usage": "Usage",
        "use": "Usage",
        "realization": "Realization",
    }
    key = (rel_type or "association").strip().lower()
    if key not in allowed:
        raise ValueError(f"Invalid class relation '{rel_type}'. Allowed: {', '.join(allowed.values())}")
    return allowed[key]


def _norm_er_rel(rel_type: str) -> str:
    allowed = {
        "1:1": "1:1", "1..1": "1:1",
        "1:N": "1:N", "1..N": "1:N",
        "N:1": "N:1", "M:1": "N:1", "N..1": "N:1", "M..1": "N:1",
        "M:N": "M:N", "N:M": "M:N", "M..N": "M:N",
    }
    key = (rel_type or "1:N").strip().upper()
    if key not in allowed:
        raise ValueError(f"Invalid ER relation '{rel_type}'. Allowed: 1:1, 1:N, N:1, M:N")
    return allowed[key]


def _norm_uc_rel(rel_type: str) -> UCRelationType:
    allowed: dict[str, UCRelationType] = {
        "association": "Association",
        "include": "Include",
        "extend": "Extend",
        "generalization": "Generalization",
    }
    key = (rel_type or "association").strip().lower()
    if key not in allowed:
        raise ValueError(f"Invalid Use Case relation '{rel_type}'. Allowed: Association, Include, Extend, Generalization")
    return allowed[key]


def _norm_state_type(st_type: str) -> StateType:
    allowed: dict[str, StateType] = {"initial": "Initial", "state": "State", "final": "Final"}
    key = (st_type or "state").strip().lower()
    if key not in allowed:
        raise ValueError(f"Invalid State type '{st_type}'. Allowed: Initial, State, Final")
    return allowed[key]


def _norm_diagram_type(dtype: str) -> str:
    norm = (dtype or "").strip().lower().replace("-", "_").replace(" ", "_")
    mapping = {
        "class": "ClassDiagram", "class_diagram": "ClassDiagram", "classdiagram": "ClassDiagram",
        "erd": "ERDiagram", "er": "ERDiagram", "er_diagram": "ERDiagram", "erdiagram": "ERDiagram", "database": "ERDiagram",
        "use_case": "UseCaseDiagram", "usecase": "UseCaseDiagram", "uc": "UseCaseDiagram", "use_case_diagram": "UseCaseDiagram", "usecasediagram": "UseCaseDiagram",
        "state": "StateDiagram", "state_machine": "StateDiagram", "statemachine": "StateDiagram", "state_diagram": "StateDiagram", "statediagram": "StateDiagram",
        "activity": "ActivityDiagram", "activity_diagram": "ActivityDiagram", "activitydiagram": "ActivityDiagram", "workflow": "ActivityDiagram",
        "deployment": "DeploymentDiagram", "deployment_diagram": "DeploymentDiagram", "deploymentdiagram": "DeploymentDiagram", "infra": "DeploymentDiagram",
        "component": "ComponentDiagram", "component_diagram": "ComponentDiagram", "componentdiagram": "ComponentDiagram", "components": "ComponentDiagram",
        "sequence": "SequenceDiagram", "sequence_diagram": "SequenceDiagram", "sequencediagram": "SequenceDiagram", "interaction": "SequenceDiagram",
        "batch": "Batch", "all": "Batch",
    }
    if norm not in mapping:
        raise ValueError(
            f"Unknown diagram_type '{dtype}'. Use one of: class, erd, use_case, state, activity, deployment, component, sequence, batch."
        )
    return mapping[norm]


# ---------------------------------------------------------
# Internal Population Helpers (support compact DSL & dicts)
# ---------------------------------------------------------

def _populate_classes(spec: dict[str, Any], warnings: list[str]) -> None:
    for p in spec.get("packages", []):
        if isinstance(p, str):
            state.create_package(p.strip())
        elif isinstance(p, dict) and p.get("name"):
            pkg = state.create_package(p["name"].strip(), p.get("parent"))
            if p.get("description"):
                pkg.description = p["description"]

    for c_raw in spec.get("classes", []):
        c = parse_named_item(c_raw)
        name = (c.get("name") or "").strip()
        if not name:
            continue

        elem_type: ClassElementType = (
            "Interface"
            if (c.get("is_interface") or str(c.get("element_type", "")).lower() == "interface")
            else "Class"
        )
        cls = state.find_class(name)
        if cls is None:
            cls = ClassNode(
                name=name,
                is_abstract=bool(c.get("is_abstract", False)),
                element_type=elem_type,
                description=c.get("description", ""),
            )
            state.add_node(cls)
        else:
            cls.is_abstract = bool(c.get("is_abstract", cls.is_abstract))
            cls.element_type = elem_type
            if c.get("description"):
                cls.description = c["description"]

        if c.get("package"):
            state.move_class_to_package(cls.name, str(c["package"]).strip())

        for a_raw in c.get("attributes", []):
            a = parse_class_attribute(a_raw)
            aname = (a.get("name") or "").strip()
            if not aname:
                continue
            vis = _norm_vis(a.get("visibility", "public"))
            if cls.element_type == "Interface" and vis == "private":
                vis = "public"
                warnings.append(f"Interface '{cls.name}.{aname}': forced visibility to public.")
            if not any(existing.name == aname for existing in cls.attributes):
                cls.attributes.append(
                    AttributeModel(
                        name=aname,
                        type=str(a.get("type", "string")).strip(),
                        visibility=vis,
                        multiplicity=str(a.get("multiplicity", "")).strip(),
                        description=a.get("description", ""),
                    )
                )

        for m_raw in c.get("methods", []):
            m = parse_class_method(m_raw)
            mname = (m.get("name") or "").strip()
            if not mname:
                continue
            param_models: list[MethodParam] = []
            for pm in (m.get("params") or m.get("parameters") or []):
                if isinstance(pm, dict):
                    p_dir_raw = str(pm.get("direction", "in")).strip().lower()
                    p_dir: ParamDirectionType = p_dir_raw if p_dir_raw in ("in", "out", "return") else "in"  # type: ignore
                    param_models.append(
                        MethodParam(
                            name=str(pm.get("name", "arg")).strip(),
                            type=str(pm.get("type", "string")).strip(),
                            direction=p_dir,
                        )
                    )
            if not any(existing.name == mname for existing in cls.methods):
                cls.methods.append(
                    MethodModel(
                        name=mname,
                        return_type=str(m.get("return_type", "void")).strip(),
                        params=param_models,
                        description=m.get("description", ""),
                    )
                )

    raw_rels = spec.get("relations", spec.get("class_relations", []))
    for r_raw in raw_rels:
        r = parse_class_relation(r_raw)
        if not r.get("source") or not r.get("target"):
            continue
        src = state.find_class(r["source"])
        tgt = state.find_class(r["target"])
        if not src or not tgt:
            warnings.append(f"Skipped class relation '{r.get('source')} -> {r.get('target')}': class not found.")
            continue
        rel_type = _norm_class_rel(r.get("type", "Association"))
        if rel_type == "Generalization" and state.would_cause_inheritance_cycle(src.id, tgt.id):
            warnings.append(f"Skipped cyclic generalization: {src.name} -> {tgt.name}.")
            continue
        state.add_relation(
            ClassRelation(
                source_id=src.id,
                target_id=tgt.id,
                type=rel_type,
                name=str(r.get("name", "")).strip(),
                source_multiplicity=str(r.get("source_multiplicity", r.get("src_mult", ""))).strip(),
                target_multiplicity=str(r.get("target_multiplicity", r.get("tgt_mult", ""))).strip(),
            )
        )


def _populate_erd(spec: dict[str, Any], warnings: list[str]) -> None:
    raw_entities = spec.get("entities", spec.get("tables", []))
    for e_raw in raw_entities:
        e = parse_named_item(e_raw)
        ename = (e.get("name") or "").strip()
        if not ename:
            continue
        ent = state.find_entity(ename)
        if ent is None:
            ent = EntityNode(name=ename, description=e.get("description", ""))
            state.add_node(ent)
        elif e.get("description"):
            ent.description = e["description"]

        for col_raw in e.get("columns", []):
            c = parse_er_column(col_raw)
            cname = (c.get("name") or "").strip()
            if not cname or any(ex.name == cname for ex in ent.columns):
                continue
            is_pk = bool(c.get("is_pk", c.get("is_primary_key", False)))
            is_fk = bool(c.get("is_fk", c.get("is_foreign_key", False)))

            # Enforce strictly 1 PK per entity
            if is_pk and any(ex.is_pk for ex in ent.columns):
                warnings.append(f"Entity '{ent.name}': ignored duplicate PK flag on '{cname}'.")
                is_pk = False

            # Auto-detect FK by naming convention if not PK
            if not is_pk and not is_fk and (cname.lower().endswith("_id") or (cname.lower().endswith("id") and len(cname) > 2)):
                is_fk = True

            ent.columns.append(
                ColumnModel(
                    name=cname,
                    type=str(c.get("type", "varchar")).strip(),
                    length=c.get("length"),
                    scale=c.get("scale"),
                    is_pk=is_pk,
                    is_fk=is_fk,
                    is_unique=False if is_pk else bool(c.get("is_unique", c.get("unique", False))),
                    is_nullable=False if is_pk else bool(c.get("is_nullable", True)),
                    description=c.get("description", ""),
                )
            )

    raw_rels = spec.get("relations", spec.get("er_relations", spec.get("relationships", [])))
    for r_raw in raw_rels:
        r = parse_er_relation(r_raw)
        if not r.get("source") or not r.get("target"):
            continue
        src = state.find_entity(r["source"])
        tgt = state.find_entity(r["target"])
        if not src or not tgt:
            warnings.append(f"Skipped ER relation '{r.get('source')} -> {r.get('target')}': table not found.")
            continue
        rtype = _norm_er_rel(r.get("type", "1:N"))

        # Ensure child table has an FK column (auto-mark matching column if omitted)
        child = tgt if rtype == "1:N" else (src if rtype == "N:1" else None)
        parent = src if rtype == "1:N" else (tgt if rtype == "N:1" else None)
        if child is not None and not child.has_foreign_key():
            p_base = parent.name.lower().rstrip("s") if parent else ""
            marked = False
            for col in child.columns:
                if not col.is_pk and p_base and p_base in col.name.lower():
                    col.is_fk = True
                    marked = True
                    break
            if not marked and parent is not None:
                fk_name = f"{p_base or parent.name.lower()}_id"
                pk_type = next((c.type for c in parent.columns if c.is_pk), "uuid")
                child.columns.append(ColumnModel(name=fk_name, type=pk_type, is_fk=True, is_nullable=False))
                warnings.append(f"Auto-added FK column '{child.name}.{fk_name}' for {rtype} relation.")

        state.add_relation(ERRelation(source_id=src.id, target_id=tgt.id, type=rtype))


def _populate_use_cases(spec: dict[str, Any], warnings: list[str]) -> None:
    for a_raw in spec.get("actors", []):
        a = parse_named_item(a_raw)
        if a.get("name") and not state.find_actor(a["name"]):
            state.add_node(ActorNode(name=a["name"], description=a.get("description", "")))

    for uc_raw in spec.get("use_cases", []):
        uc = parse_named_item(uc_raw)
        if uc.get("name") and not state.find_use_case(uc["name"]):
            state.add_node(UseCaseNode(name=uc["name"], description=uc.get("description", "")))

    sb = spec.get("system_boundary")
    if isinstance(sb, str) and sb.strip():
        state.set_system_boundary(sb.strip(), None)
    elif isinstance(sb, dict) and sb.get("name"):
        ucs = sb.get("use_cases")
        uc_list = ucs if isinstance(ucs, list) else ([u.strip() for u in str(ucs).split(",") if u.strip()] if ucs else None)
        state.set_system_boundary(sb["name"].strip(), uc_list)

    raw_rels = spec.get("relations", spec.get("uc_relations", []))
    for r_raw in raw_rels:
        r = parse_uc_relation(r_raw)
        if not r.get("source") or not r.get("target"):
            continue
        rtype = _norm_uc_rel(r.get("type", "Association"))
        src = state.find_use_case(r["source"]) if rtype in ("Include", "Extend") else state.find_uc_node(r["source"])
        tgt = state.find_use_case(r["target"]) if rtype in ("Include", "Extend") else state.find_uc_node(r["target"])
        if not src or not tgt or (rtype in ("Include", "Extend") and src.id == tgt.id):
            warnings.append(f"Skipped invalid UC relation [{rtype}]: {r.get('source')} -> {r.get('target')}.")
            continue
        ext_pt = ""
        if rtype == "Extend":
            ext_pt = str(r.get("extension_point", "")).strip() or src.name
        state.add_relation(UCRelation(source_id=src.id, target_id=tgt.id, type=rtype, extension_point=ext_pt))


def _populate_states(spec: dict[str, Any], warnings: list[str]) -> None:
    parsed = [parse_state_item(s_raw) for s_raw in spec.get("states", [])]
    # Pass 1: create states
    for s in parsed:
        if not s.get("name"):
            continue
        st = state.find_state(s["name"])
        st_type = _norm_state_type(s.get("type", "State"))
        if st is None:
            state.add_node(
                StateNode(
                    name=s["name"],
                    type=st_type,
                    entry_action=s.get("entry", ""),
                    do_activity=s.get("do", ""),
                    exit_action=s.get("exit", ""),
                    description=s.get("description", ""),
                )
            )
        else:
            if s.get("entry"): st.entry_action = s["entry"]
            if s.get("do"): st.do_activity = s["do"]
            if s.get("exit"): st.exit_action = s["exit"]

    # Pass 2: link nested composite parent states
    for s in parsed:
        parent_ref = s.get("parent") or s.get("parent_state")
        if s.get("name") and parent_ref:
            st = state.find_state(s["name"])
            parent = state.find_state(str(parent_ref).strip())
            if st and parent and st.id != parent.id:
                st.parent_state_id = parent.id

    for t_raw in spec.get("transitions", spec.get("relations", [])):
        t = parse_state_transition(t_raw)
        if not t.get("source") or not t.get("target"):
            continue
        src = state.find_state(t["source"])
        tgt = state.find_state(t["target"])
        if not src or not tgt or src.type == "Final":
            warnings.append(f"Skipped invalid transition: {t.get('source')} -> {t.get('target')}.")
            continue
        state.add_relation(
            TransitionModel(
                source_id=src.id,
                target_id=tgt.id,
                type="Transition",
                trigger_event=str(t.get("trigger", "")).strip(),
                guard_condition=str(t.get("guard", "")).strip(),
            )
        )


def _populate_activity(spec: dict[str, Any], warnings: list[str]) -> None:
    for p_raw in spec.get("partitions", spec.get("activity_partitions", spec.get("swimlanes", []))):
        p = parse_named_item(p_raw)
        if p.get("name") and not state.find_activity_partition(p["name"]):
            state.add_node(ActivityPartitionNode(name=p["name"], description=p.get("description", "")))

    for n_raw in spec.get("nodes", spec.get("activity_nodes", spec.get("actions", []))):
        n = parse_activity_node(n_raw)
        name = (n.get("name") or "").strip()
        if not name:
            continue
        part_name = n.get("partition") or n.get("swimlane")
        part_obj = None
        if part_name:
            part_obj = state.find_activity_partition(str(part_name).strip())
            if part_obj is None:
                part_obj = ActivityPartitionNode(name=str(part_name).strip())
                state.add_node(part_obj)

        node = state.find_activity_node(name)
        valid_types = ("Initial", "Action", "Decision", "Merge", "Fork", "Join", "Final", "FlowFinal")
        nt = next((v for v in valid_types if v.lower() == str(n.get("type", "Action")).strip().lower()), "Action")
        if node is None:
            node = ActivityNode(
                name=name,
                type=nt,  # type: ignore
                partition_id=part_obj.id if part_obj else None,
                description=n.get("description", ""),
            )
            state.add_node(node)
        if part_obj and node.id not in part_obj.activity_node_ids:
            part_obj.activity_node_ids.append(node.id)
            node.partition_id = part_obj.id

    for f_raw in spec.get("flows", spec.get("control_flows", spec.get("activity_flows", []))):
        f = parse_activity_flow(f_raw)
        if not f.get("source") or not f.get("target"):
            continue
        src = state.find_activity_node(f["source"])
        tgt = state.find_activity_node(f["target"])
        if not src or not tgt:
            warnings.append(f"Skipped activity flow: {f.get('source')} -> {f.get('target')}.")
            continue
        g = str(f.get("guard", "")).strip()
        ft = "ObjectFlow" if str(f.get("type", "")).lower() == "objectflow" else "ControlFlow"
        state.add_relation(ActivityFlow(source_id=src.id, target_id=tgt.id, type=ft, guard=g, guard_condition=g))


def _populate_deployment(spec: dict[str, Any], warnings: list[str]) -> None:
    raw_nodes = spec.get("nodes", spec.get("deployment_nodes", []))
    parsed_nodes = [parse_deployment_node(n) for n in raw_nodes]

    # Pass 1: create all nodes
    for n in parsed_nodes:
        name = (n.get("name") or "").strip()
        if not name or state.find_deploy_node(name):
            continue
        nt_raw = str(n.get("node_type", n.get("type", "Node"))).strip().lower()
        nt = "Device" if nt_raw == "device" else ("ExecutionEnvironment" if nt_raw in ("env", "executionenvironment") else "Node")
        state.add_node(DeployNode(name=name, node_type=nt, description=n.get("description", "")))  # type: ignore

    # Pass 2: link parent_node hierarchy
    for n in parsed_nodes:
        name = (n.get("name") or "").strip()
        parent_ref = n.get("parent_node") or n.get("parent")
        if name and parent_ref:
            node = state.find_deploy_node(name)
            parent = state.find_deploy_node(str(parent_ref).strip())
            if node and parent and node.id != parent.id:
                node.parent_node_id = parent.id

    # Artifacts
    for a_raw in spec.get("artifacts", []):
        a = parse_artifact(a_raw)
        name = (a.get("name") or "").strip()
        if not name:
            continue
        host_ref = a.get("deployed_on") or a.get("node")
        host = state.find_deploy_node(str(host_ref).strip()) if host_ref else None
        art = state.find_artifact(name)
        if art is None:
            art = ArtifactNode(
                name=name,
                file_name=a.get("file_name", name),
                deployed_on_node_id=host.id if host else None,
                description=a.get("description", ""),
            )
            state.add_node(art)
        if host and art.id not in host.deployed_artifact_ids:
            host.deployed_artifact_ids.append(art.id)
            art.deployed_on_node_id = host.id

    # Communication paths
    for cp_raw in spec.get("paths", spec.get("communication_paths", spec.get("relations", []))):
        cp = parse_comm_path(cp_raw)
        if not cp.get("source") or not cp.get("target"):
            continue
        src = state.find_deploy_node(cp["source"])
        tgt = state.find_deploy_node(cp["target"])
        if not src or not tgt:
            warnings.append(f"Skipped comm path: {cp.get('source')} -> {cp.get('target')}.")
            continue
        proto = str(cp.get("protocol", cp.get("name", ""))).strip()
        state.add_relation(
            DeploymentRelation(
                source_id=src.id,
                target_id=tgt.id,
                type="CommunicationPath",
                name=proto,
                protocol=proto,
            )
        )

    # Explicit deployment links
    for dl in spec.get("deployment_links", spec.get("deployments", [])):
        if isinstance(dl, dict) and dl.get("artifact") and dl.get("node"):
            art = state.find_artifact(dl["artifact"])
            node = state.find_deploy_node(dl["node"])
            if art and node:
                art.deployed_on_node_id = node.id
                if art.id not in node.deployed_artifact_ids:
                    node.deployed_artifact_ids.append(art.id)
                state.add_relation(DeploymentRelation(source_id=art.id, target_id=node.id, type="Deployment", name="«deploy»"))


def _populate_components(spec: dict[str, Any], warnings: list[str]) -> None:
    raw_comps = spec.get("components", spec.get("nodes", []))
    parsed = [parse_component_node(c) for c in raw_comps]

    # Pass 1: create components, interfaces, and packages
    for p in spec.get("packages", []):
        if isinstance(p, str) and p.strip() and not state.find_component(p.strip()):
            state.add_node(ComponentNode(name=p.strip(), component_type="Package"))
        elif isinstance(p, dict) and p.get("name") and not state.find_component(p["name"].strip()):
            state.add_node(ComponentNode(name=p["name"].strip(), component_type="Package", description=p.get("description", "")))

    for c in parsed:
        name = (c.get("name") or "").strip()
        if not name or state.find_component(name):
            continue
        ct_raw = str(c.get("component_type", c.get("type", "Component"))).strip().lower()
        ct = "Interface" if ct_raw == "interface" else ("Package" if ct_raw in ("package", "pkg") else "Component")
        state.add_node(
            ComponentNode(
                name=name,
                component_type=ct,  # type: ignore
                stereotype=str(c.get("stereotype", "")).strip(),
                ports=[str(p).strip() for p in c.get("ports", []) if str(p).strip()],
                description=c.get("description", ""),
            )
        )

    # Pass 2: link nested packages & sub-components
    for p in spec.get("packages", []):
        if isinstance(p, dict) and p.get("name") and p.get("parent"):
            comp = state.find_component(p["name"].strip())
            parent = state.find_component(str(p["parent"]).strip())
            if comp and parent and comp.id != parent.id:
                comp.parent_component_id = parent.id

    for c in parsed:
        name = (c.get("name") or "").strip()
        parent_ref = c.get("parent") or c.get("parent_component") or c.get("package")
        if name and parent_ref:
            comp = state.find_component(name)
            parent = state.find_component(str(parent_ref).strip())
            if comp and parent and comp.id != parent.id:
                comp.parent_component_id = parent.id

    # Pass 3: relations
    for r_raw in spec.get("relations", spec.get("component_relations", [])):
        r = parse_component_relation(r_raw)
        if not r.get("source") or not r.get("target"):
            continue
        src = state.find_component(r["source"])
        tgt = state.find_component(r["target"])
        if not src or not tgt:
            warnings.append(f"Skipped component relation: {r.get('source')} -> {r.get('target')}.")
            continue
        rt_raw = str(r.get("type", "Dependency")).strip().capitalize()
        rt = rt_raw if rt_raw in ("Dependency", "Usage", "Realization", "Association") else "Dependency"
        state.add_relation(ComponentRelation(source_id=src.id, target_id=tgt.id, type=rt, name=str(r.get("name", "")).strip()))


def _populate_sequence(spec: dict[str, Any], warnings: list[str]) -> None:
    for lf_raw in spec.get("lifelines", spec.get("participants", [])):
        lf = parse_sequence_lifeline(lf_raw)
        name = (lf.get("name") or "").strip()
        if name and not state.find_lifeline(name):
            lt = "Actor" if str(lf.get("type", "")).lower() == "actor" else "Lifeline"
            state.add_node(SequenceLifeline(name=name, lifeline_type=lt, description=lf.get("description", "")))  # type: ignore

    def _add_msg(m_raw: Any, frag_id: Optional[str] = None, op_idx: int = 0) -> None:
        m = parse_sequence_message(m_raw)
        if not m.get("source") or not m.get("target"):
            return
        src = state.find_lifeline(m["source"])
        if src is None:
            src = SequenceLifeline(name=m["source"])
            state.add_node(src)
        tgt = state.find_lifeline(m["target"])
        if tgt is None:
            tgt = SequenceLifeline(name=m["target"])
            state.add_node(tgt)
        k_raw = str(m.get("kind", "Call")).strip().capitalize()
        kind = k_raw if k_raw in ("Call", "Return", "Self", "Create", "Async") else "Call"
        state.seq_messages.append(
            SequenceMessage(
                source_id=src.id,
                target_id=tgt.id,
                name=str(m.get("name", "")).strip(),
                kind=kind,  # type: ignore
                fragment_id=frag_id,
                operand_index=op_idx,
            )
        )

    for m_raw in spec.get("messages", []):
        _add_msg(m_raw)

    for f_raw in spec.get("fragments", []):
        if not isinstance(f_raw, dict):
            continue
        op_name = str(f_raw.get("operator", "alt")).strip().lower()
        operands_spec = f_raw.get("operands", [])
        operands = [
            SequenceOperand(guard=str(o.get("guard", "")).strip())
            for o in operands_spec
            if isinstance(o, dict)
        ]
        frag = SequenceFragment(operator=op_name, operands=operands)
        state.add_node(frag)
        for idx, o in enumerate(operands_spec):
            if isinstance(o, dict):
                for m_raw in o.get("messages", []):
                    _add_msg(m_raw, frag_id=frag.id, op_idx=idx)


def _populate_notes(spec: dict[str, Any]) -> None:
    for n in spec.get("notes", []):
        if isinstance(n, str) and n.strip():
            state.add_note(text=n.strip())
        elif isinstance(n, dict) and n.get("text"):
            state.add_note(text=str(n["text"]).strip(), target=n.get("attached_to") or n.get("target"))


def _sync_or_export(
    diagram_types: Optional[list[str]],
    layout: str,
    connector_style: str,
    export_path: str = "",
) -> str:
    """Prefer native OpenAPI Live Sync (zero XMI); write XMI file if offline or export_path given."""
    messages: list[str] = []

    if export_path:
        path = export_path if export_path.lower().endswith(".xmi") else f"{export_path}.xmi"
        abs_xmi = XMIBuilder(state).export(path)
        messages.append(f"XMI exported: {abs_xmi}")

    bridge = check_vp_bridge()
    if bridge and bridge.get("native_render"):
        res = render_in_visual_paradigm(
            state,
            diagram_types=diagram_types,
            layout=layout,
            connector_style=connector_style,
            replace=True,
        )
        if res and res.get("success"):
            rendered = ", ".join(f"{d['name']} ({d['elements']} elems)" for d in res.get("diagrams", []))
            messages.append(f"Live Sync (Native OpenAPI + Auto-Layout): {rendered}")
            return "\n".join(messages)
        err = res.get("error", "unknown error") if res else "connection failed"
        messages.append(f"Live Sync warning ({err}); falling back to XMI.")

    # Offline fallback or legacy plugin fallback
    if not export_path:
        fallback_path = os.path.abspath(f"{state.name}.xmi")
        abs_xmi = XMIBuilder(state).export(fallback_path)
        if bridge:
            imp = import_xmi_in_vp(abs_xmi)
            if imp and imp.get("success"):
                messages.append(f"Live Sync (XMI import fallback): {abs_xmi}")
                return "\n".join(messages)
        messages.append(
            f"Visual Paradigm bridge offline (127.0.0.1:19842). Saved standalone XMI: {abs_xmi} "
            f"(Import via Project > Import > XMI... or click Connect in VP's MCP menu)."
        )
    return "\n".join(messages)


# ---------------------------------------------------------
# 7 Public MCP Tools
# ---------------------------------------------------------

def read_requirements(filepath: str) -> str:
    """Read a technical specification file (.docx, .txt, .md, .json) natively as Markdown."""
    try:
        content = RequirementsDocReader.read_document(filepath)
        return f"Read '{filepath}' ({len(content)} chars):\n\n{content}"
    except Exception as e:
        return f"ERROR: {e}"


def build_diagram(
    diagram_type: str,
    spec: dict[str, Any],
    mode: str = "append",
    diagram_name: str = "",
    layout: str = "auto",
    connector_style: str = "rectilinear",
    export_path: str = "",
) -> str:
    """Build a complete UML or ERD diagram in one call and render natively in Visual Paradigm.

    Args:
        diagram_type: 'class', 'erd', 'use_case', 'state', 'activity', 'deployment', or 'batch'.
        spec: Diagram specification dict. Supports compact 1-line strings OR dicts:
            - class: packages, classes[{name, package, is_interface, is_abstract, attributes:["- id: UUID"], methods:["+ run(x: int): void"]}], relations:["Order *-- 1..* OrderItem", "Admin --|> User"]
            - erd: entities[{name, columns:["id: uuid PK", "user_id: uuid FK NOT NULL", "email: varchar(255) UNIQUE"]}], relations:["users 1:N orders"]
            - use_case: actors:["Customer"], use_cases:["PlaceOrder"], system_boundary:{name, use_cases}, relations:["Customer -- PlaceOrder", "PlaceOrder ..> Login <<include>>"]
            - state: states:["Initial [initial]", "Draft", "Paid (entry: lock)", "Done [final]"], transitions:["Draft -> Paid : pay [ok]"]
            - activity: partitions:["User", "API"], nodes:["Start [initial] @User", "Check [decision] @API", "End [final] @User"], flows:["Check -> End [valid]"]
            - deployment: nodes:["Client [device]", "AppServer", "Docker [env] @AppServer"], artifacts:["api.jar @Docker"], paths:["Client -- AppServer : HTTPS (443)"]
            - notes: ["Comment"] or [{text, attached_to}]
        mode: 'append' (keep other diagrams) or 'replace' (reset project first).
        diagram_name: Optional tab title in Visual Paradigm.
        layout: 'auto', 'hierarchical', 'orthogonal', 'tree', 'organic', 'route_only', or 'none'.
        connector_style: 'rectilinear' (default), 'round_rectilinear', 'oblique', or 'curved'.
        export_path: Optional .xmi output path (also saves XMI alongside Live Sync).
    """
    try:
        if not isinstance(spec, dict):
            return "ERROR: 'spec' must be a dict."

        canonical = _norm_diagram_type(diagram_type)
        proj_name = spec.get("project_name") or state.name or "ArchitectureProject"
        if mode.strip().lower() == "replace":
            state.clear(name=proj_name)
        elif not state.name or state.name == "ProjectModel":
            state.name = proj_name

        if diagram_name and canonical != "Batch":
            state.set_diagram_name(canonical, diagram_name)

        warnings: list[str] = []
        if canonical == "ClassDiagram":
            _populate_classes(spec, warnings)
        elif canonical == "ERDiagram":
            _populate_erd(spec, warnings)
        elif canonical == "UseCaseDiagram":
            _populate_use_cases(spec, warnings)
        elif canonical == "StateDiagram":
            _populate_states(spec, warnings)
        elif canonical == "ActivityDiagram":
            _populate_activity(spec, warnings)
        elif canonical == "DeploymentDiagram":
            _populate_deployment(spec, warnings)
        elif canonical == "ComponentDiagram":
            _populate_components(spec, warnings)
        elif canonical == "SequenceDiagram":
            _populate_sequence(spec, warnings)
        elif canonical == "Batch":
            _populate_classes(spec, warnings)
            _populate_erd(spec, warnings)
            _populate_use_cases(spec, warnings)
            _populate_states(spec, warnings)
            _populate_activity(spec, warnings)
            _populate_deployment(spec, warnings)
            _populate_components(spec, warnings)
            _populate_sequence(spec, warnings)
        _populate_notes(spec)

        lint_report = ArchitectureLinter(state).lint(auto_fix=True)
        target_types = None if canonical == "Batch" else [canonical]
        sync_msg = _sync_or_export(target_types, layout=layout, connector_style=connector_style, export_path=export_path)

        out = [f"OK [{canonical}] Project='{state.name}'", sync_msg]
        if lint_report.fixed_count or lint_report.error_count:
            out.append(f"Linter: errors={lint_report.error_count}, warnings={lint_report.warning_count}, auto_fixed={lint_report.fixed_count}")
        if warnings:
            out.append("Notes: " + "; ".join(warnings[:6]))
        return "\n".join(out)
    except Exception as e:
        return f"ERROR: {e}"


def patch_diagram(
    ops: list[dict[str, Any]],
    sync: bool = True,
    layout: str = "auto",
    connector_style: str = "rectilinear",
) -> str:
    """Apply incremental edits to the current project model in one batch call.

    Args:
        ops: List of operation dicts, e.g.:
            - {"op": "add_attribute", "class": "User", "attribute": "- phone: string"}
            - {"op": "add_method", "class": "User", "method": "+ resetPassword(): void"}
            - {"op": "add_column", "entity": "users", "column": "phone: varchar(32)"}
            - {"op": "add_relation", "diagram": "class|erd|use_case|state|activity|deployment", "relation": "..."}
            - {"op": "add_note", "text": "...", "target": "User"}
            - {"op": "set_doc", "element": "User", "documentation": "..."}
            - {"op": "remove", "element": "LegacyClass"}
            - {"op": "clear", "project_name": "NewProject"}
        sync: Re-render updated diagram(s) in Visual Paradigm immediately.
        layout: Layout mode for re-render.
        connector_style: Connector routing style.
    """
    try:
        applied: list[str] = []
        warnings: list[str] = []
        touched: set[str] = set()

        for item in ops or []:
            if not isinstance(item, dict):
                continue
            op = str(item.get("op", "")).strip().lower()

            if op == "clear":
                state.clear(name=item.get("project_name", "ProjectModel"))
                applied.append("cleared project")
            elif op == "add_attribute":
                cls = state.find_class(str(item.get("class", "")))
                if cls:
                    a = parse_class_attribute(item.get("attribute", item))
                    if a.get("name"):
                        cls.attributes.append(
                            AttributeModel(
                                name=a["name"],
                                type=a.get("type", "string"),
                                visibility=_norm_vis(a.get("visibility", "public")),
                                multiplicity=a.get("multiplicity", ""),
                            )
                        )
                        applied.append(f"+attr {cls.name}.{a['name']}")
                        touched.add("ClassDiagram")
            elif op == "add_method":
                cls = state.find_class(str(item.get("class", "")))
                if cls:
                    m = parse_class_method(item.get("method", item))
                    if m.get("name"):
                        params = [MethodParam(name=p["name"], type=p.get("type", "string")) for p in m.get("params", [])]
                        cls.methods.append(MethodModel(name=m["name"], return_type=m.get("return_type", "void"), params=params))
                        applied.append(f"+method {cls.name}.{m['name']}()")
                        touched.add("ClassDiagram")
            elif op == "add_column":
                ent = state.find_entity(str(item.get("entity", item.get("table", ""))))
                if ent:
                    c = parse_er_column(item.get("column", item))
                    if c.get("name"):
                        is_pk = bool(c.get("is_pk", False))
                        ent.columns.append(
                            ColumnModel(
                                name=c["name"],
                                type=c.get("type", "varchar"),
                                length=c.get("length"),
                                is_pk=is_pk,
                                is_fk=bool(c.get("is_fk", False)),
                                is_unique=False if is_pk else bool(c.get("is_unique", False)),
                                is_nullable=False if is_pk else bool(c.get("is_nullable", True)),
                            )
                        )
                        applied.append(f"+col {ent.name}.{c['name']}")
                        touched.add("ERDiagram")
            elif op == "add_relation":
                diag = _norm_diagram_type(item.get("diagram", "class"))
                rel_val = item.get("relation", item)
                if diag == "ClassDiagram":
                    _populate_classes({"relations": [rel_val]}, warnings)
                elif diag == "ERDiagram":
                    _populate_erd({"relations": [rel_val]}, warnings)
                elif diag == "UseCaseDiagram":
                    _populate_use_cases({"relations": [rel_val]}, warnings)
                elif diag == "StateDiagram":
                    _populate_states({"transitions": [rel_val]}, warnings)
                elif diag == "ActivityDiagram":
                    _populate_activity({"flows": [rel_val]}, warnings)
                elif diag == "DeploymentDiagram":
                    _populate_deployment({"paths": [rel_val]}, warnings)
                elif diag == "ComponentDiagram":
                    _populate_components({"relations": [rel_val]}, warnings)
                applied.append(f"+rel ({diag})")
                touched.add(diag)
            elif op == "add_note":
                if item.get("text"):
                    state.add_note(text=str(item["text"]), target=item.get("target") or item.get("attached_to"))
                    applied.append("+note")
            elif op == "set_doc":
                node = state.update_element_description(str(item.get("element", "")), str(item.get("documentation", "")))
                if node:
                    applied.append(f"doc {getattr(node, 'name', '')}")
            elif op == "remove":
                ref = str(item.get("element", "")).strip()
                node = state.find_node_by_name(ref) or state.find_node_by_id(ref)
                if node:
                    nid = node.id
                    for coll, d_tag in (
                        (state.classes, "ClassDiagram"),
                        (state.packages, "ClassDiagram"),
                        (state.entities, "ERDiagram"),
                        (state.actors, "UseCaseDiagram"),
                        (state.use_cases, "UseCaseDiagram"),
                        (state.states, "StateDiagram"),
                        (state.activity_nodes, "ActivityDiagram"),
                        (state.activity_partitions, "ActivityDiagram"),
                        (state.deployment_nodes, "DeploymentDiagram"),
                        (state.deployment_artifacts, "DeploymentDiagram"),
                        (state.notes, "ClassDiagram"),
                    ):
                        if nid in coll:
                            del coll[nid]
                            touched.add(d_tag)
                    state.relations = [r for r in state.relations if r.source_id != nid and r.target_id != nid]
                    applied.append(f"-removed {getattr(node, 'name', ref)}")

        res_lines = [f"Applied {len(applied)} patch op(s): {', '.join(applied)}"]
        if warnings:
            res_lines.append("Warnings: " + "; ".join(warnings))
        if sync and applied:
            res_lines.append(_sync_or_export(list(touched) if touched else None, layout=layout, connector_style=connector_style))
        return "\n".join(res_lines)
    except Exception as e:
        return f"ERROR: {e}"


def layout_diagram(
    diagram_name: str = "",
    layout: str = "auto",
    connector_style: str = "rectilinear",
) -> str:
    """Re-layout an open diagram in Visual Paradigm and route connectors cleanly.

    Args:
        diagram_name: Target diagram name (empty = active diagram).
        layout: 'auto', 'hierarchical', 'orthogonal', 'tree', 'organic', or 'route_only'.
        connector_style: 'rectilinear', 'round_rectilinear', 'oblique', or 'curved'.
    """
    res = layout_in_visual_paradigm(diagram_name=diagram_name or None, layout=layout, connector_style=connector_style)
    if not res:
        return "ERROR: Visual Paradigm Live Sync server is not reachable at http://127.0.0.1:19842."
    if res.get("success"):
        return f"OK: Laid out '{res.get('diagram', 'active diagram')}' (layout={layout}, connectors={connector_style})."
    return f"ERROR: {res.get('error', 'Layout failed')}"


def inspect_project(source: str = "auto", diagram_name: str = "") -> str:
    """Return a compact summary of the project model and/or live diagrams open in Visual Paradigm.

    Args:
        source: 'auto' (both if VP connected), 'memory', or 'vp'.
        diagram_name: Optional diagram name filter for VP live inspection.
    """
    lines: list[str] = []
    src = (source or "auto").strip().lower()

    if src in ("auto", "memory"):
        lines.append(
            f"[Memory] Project='{state.name}' | "
            f"Classes={len(state.classes)} (Pkgs={len(state.packages)}, Rels={len(state.class_relations)}) | "
            f"ERD={len(state.entities)} (FKs={len(state.er_relations)}) | "
            f"UC={len(state.actors)} actors/{len(state.use_cases)} cases | "
            f"States={len(state.states)} | Activity={len(state.activity_nodes)} | Deploy={len(state.deployment_nodes)} | Components={len(state.components)}"
        )
        if state.classes:
            lines.append("  Classes: " + ", ".join(c.name for c in state.classes.values()))
        if state.entities:
            lines.append("  Tables: " + ", ".join(f"{e.name}({len(e.columns)})" for e in state.entities.values()))
        if state.use_cases:
            lines.append("  UseCases: " + ", ".join(u.name for u in state.use_cases.values()))
        if state.states:
            lines.append("  States: " + ", ".join(s.name for s in state.states.values()))
        if state.activity_nodes:
            lines.append("  Activity: " + ", ".join(n.name for n in state.activity_nodes.values()))
        if state.deployment_nodes:
            lines.append("  Deploy: " + ", ".join(n.name for n in state.deployment_nodes.values()))

    if src in ("auto", "vp"):
        vp_data = inspect_vp_project(diagram_name=diagram_name or None)
        if vp_data and vp_data.get("success"):
            lines.append(f"[Visual Paradigm Live] Project='{vp_data.get('project')}' ({len(vp_data.get('diagrams', []))} diagrams):")
            for d in vp_data.get("diagrams", []):
                shape_names = [s["name"] for s in d.get("shapes", []) if s.get("name")]
                preview = ", ".join(shape_names[:15]) + ("..." if len(shape_names) > 15 else "")
                lines.append(f"  - {d['name']} [{d['type']}]: {d['shape_count']} shapes, {d['connector_count']} connectors ({preview})")
        elif src == "vp":
            lines.append("Visual Paradigm Live Sync not reachable at http://127.0.0.1:19842.")

    return "\n".join(lines) if lines else "Project is empty."


def export_diagram(
    format: str = "live",
    diagram_name: str = "",
    filepath: str = "",
    layout: str = "auto",
    connector_style: str = "rectilinear",
) -> str:
    """Export or sync diagrams in Visual Paradigm.

    Args:
        format: 'live' (native OpenAPI render in VP), 'xmi' (standalone XMI 2.1 file), or 'png' (image from VP).
        diagram_name: Optional diagram name (used for 'png' or filtering).
        filepath: Destination file path for 'xmi' or 'png'.
        layout: Layout mode when format='live'.
        connector_style: Connector style when format='live'.
    """
    fmt = (format or "live").strip().lower()
    if fmt == "live":
        return _sync_or_export(None, layout=layout, connector_style=connector_style)
    if fmt == "xmi":
        out_path = filepath.strip() if filepath else f"{state.name}.xmi"
        if not out_path.lower().endswith(".xmi"):
            out_path += ".xmi"
        abs_path = XMIBuilder(state).export(out_path)
        return f"Exported XMI 2.1: {abs_path}"
    if fmt == "png":
        target = os.path.abspath(filepath) if filepath else os.path.abspath(f"{state.name}_{(diagram_name or 'diagram').replace(' ', '_')}.png")
        res = export_vp_image(diagram_name=diagram_name or None, output_path=target)
        if not res:
            return "ERROR: Visual Paradigm Live Sync plugin is not running on 127.0.0.1:19842."
        if res.get("success"):
            return f"Exported PNG '{res.get('diagram')}': {res.get('image_path')}"
        return f"ERROR: {res.get('error', 'PNG export failed')}"
    return f"ERROR: Unknown format '{format}'. Use 'live', 'xmi', or 'png'."


def get_blueprint(diagram_type: str, domain: str = "enterprise") -> str:
    """Return a compact reference example for 'class', 'erd', 'use_case', 'state', 'activity', or 'deployment'."""
    bp = _get_blueprint_dict(diagram_type, domain=domain)
    return json.dumps(bp, ensure_ascii=False, indent=2)


def register_all_tools(mcp: Any) -> None:
    """Register the 7 focused MCP tools."""
    for fn in (
        read_requirements,
        build_diagram,
        patch_diagram,
        layout_diagram,
        inspect_project,
        export_diagram,
        get_blueprint,
    ):
        mcp.tool()(fn)
