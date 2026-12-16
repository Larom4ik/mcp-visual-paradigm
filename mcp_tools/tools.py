"""Token-efficient MCP tools, resources, and prompts for Visual Paradigm modeling.

Exposes 9 focused tools + 3 MCP Resources + 4 MCP Prompts:
  Tools:
    1. read_requirements  - read .docx/.md/.txt/.json specs as Markdown
    2. build_diagram      - build any of 8 UML/ERD diagram types (or batch) in 1 call
    3. patch_diagram      - apply batch incremental edits to the current model
    4. layout_diagram     - trigger VP native auto-layout & orthogonal routing
    5. inspect_project    - compact or deep bidirectional inspection of memory / live VP
    6. export_diagram     - live OpenAPI sync, standalone XMI 2.1, or PNG export
    7. get_blueprint      - canonical reference example for any diagram type
    8. scan_codebase      - zero-token local parser (Python/C#/TS/Prisma/SQL -> VP diagram)
    9. project_memory     - persistent Architecture Knowledge Graph & User Style Memory
"""

import base64
import io
import json
import os
import re
import tempfile
from typing import Annotated, Any, Literal, Optional

from pydantic import Field

try:
    from mcp.server.fastmcp.exceptions import ToolError as _MCPToolError
except ImportError:
    try:
        from mcp.server.mcpserver.exceptions import ToolError as _MCPToolError
    except ImportError:
        _MCPToolError = RuntimeError

from core.blueprints import get_architecture_blueprint as _get_blueprint_dict
from core.code_scanner import scan_codebase_to_spec
from core.doc_reader import RequirementsDocReader
from core.memory import ArchitectureKnowledgeGraph, StyleMemory
from core.dsl_parser import (
    parse_activity_flow,
    parse_activity_node,
    parse_artifact,
    parse_class_attribute,
    parse_class_method,
    parse_class_relation,
    parse_comm_path,
    parse_communication_message,
    parse_component_node,
    parse_component_relation,
    parse_composite_node,
    parse_deployment_node,
    parse_dfd_flow,
    parse_dfd_node,
    parse_er_column,
    parse_er_index,
    parse_er_relation,
    parse_er_trigger,
    parse_named_item,
    parse_object_instance,
    parse_object_link,
    parse_overview_node,
    parse_package_node,
    parse_profile_node,
    parse_sequence_lifeline,
    parse_sequence_message,
    parse_state_item,
    parse_state_transition,
    parse_timing_lifeline,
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
    CommunicationMessageModel,
    CommunicationParticipant,
    ComponentNode,
    ComponentRelation,
    CompositeNode,
    ConstraintNode,
    DBIndexModel,
    DBProcedureNode,
    DBSequenceNode,
    DBTriggerModel,
    DBViewNode,
    DeployNode,
    DeploymentRelation,
    DFDElementNode,
    EntityNode,
    ERRelation,
    InteractionOverviewNode,
    MethodModel,
    MethodParam,
    ObjectInstanceNode,
    PackageDiagramNode,
    ParamDirectionType,
    ProfileElementNode,
    RelationModel,
    SequenceFragment,
    SequenceLifeline,
    SequenceMessage,
    SequenceOperand,
    StateNode,
    StateType,
    TimingLifelineNode,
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
    get_vp_bridge_url,
    import_xmi_in_vp,
    inspect_vp_project,
    layout_in_visual_paradigm,
    patch_vp_live,
    query_vp_catalog,
    render_in_visual_paradigm,
)
from exporters.xmi_builder import XMIBuilder


# ---------------------------------------------------------
# Normalizers
# ---------------------------------------------------------

def _safe_filename(name: str, default: str = "diagram") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", (name or "").strip())
    cleaned = cleaned.replace("..", "_").strip(" ._")
    return (cleaned[:120] or default)


def _looks_like_fk_column(cname: str) -> bool:
    name = (cname or "").strip()
    low = name.lower()
    if low.endswith("_id") and len(low) > 3:
        return True
    if len(name) > 2 and name.endswith("Id") and name[-3].islower():
        return low not in ("uuid", "guid")
    return False


def _creates_parent_cycle(nodes_map: dict[str, Any], attr: str, child_id: str, parent_id: str) -> bool:
    if child_id == parent_id:
        return True
    curr: Optional[str] = parent_id
    seen: set[str] = set()
    while curr and curr in nodes_map and curr not in seen:
        if curr == child_id:
            return True
        seen.add(curr)
        curr = getattr(nodes_map[curr], attr, None)
    return False


def _norm_vis(vis: str) -> VisibilityType:
    m: dict[str, VisibilityType] = {
        "+": "public", "-": "private", "#": "protected", "~": "package",
        "public": "public", "private": "private", "protected": "protected", "package": "package",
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
        "packageimport": "PackageImport",
        "package_import": "PackageImport",
        "import": "PackageImport",
        "packagemerge": "PackageMerge",
        "package_merge": "PackageMerge",
        "merge": "PackageMerge",
        "elementimport": "ElementImport",
        "element_import": "ElementImport",
        "access": "ElementImport",
        "containment": "Containment",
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
    allowed: dict[str, StateType] = {
        "initial": "Initial", "state": "State", "final": "Final",
        "choice": "Choice", "junction": "Junction", "fork": "Fork", "join": "Join",
        "shallowhistory": "ShallowHistory", "shallow_history": "ShallowHistory", "h": "ShallowHistory",
        "deephistory": "DeepHistory", "deep_history": "DeepHistory", "h*": "DeepHistory",
        "entrypoint": "EntryPoint", "entry_point": "EntryPoint", "entry": "EntryPoint",
        "exitpoint": "ExitPoint", "exit_point": "ExitPoint", "exit": "ExitPoint",
        "terminate": "Terminate", "submachine": "Submachine", "region": "Region",
    }
    key = (st_type or "state").strip().lower().replace("-", "_").replace(" ", "_")
    if key not in allowed:
        raise ValueError(f"Invalid State type '{st_type}'. Allowed: {', '.join(sorted(set(allowed.values())))}")
    return allowed[key]


def _norm_diagram_type(dtype: str, vp_diagram_type: str = "") -> str:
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
        "object": "ObjectDiagram", "object_diagram": "ObjectDiagram", "objectdiagram": "ObjectDiagram",
        "package": "PackageDiagram", "package_diagram": "PackageDiagram", "packagediagram": "PackageDiagram",
        "composite": "CompositeStructureDiagram", "composite_structure": "CompositeStructureDiagram", "compositestructurediagram": "CompositeStructureDiagram",
        "communication": "CommunicationDiagram", "communication_diagram": "CommunicationDiagram", "communicationdiagram": "CommunicationDiagram",
        "interaction_overview": "InteractionOverviewDiagram", "overview": "InteractionOverviewDiagram", "interactionoverviewdiagram": "InteractionOverviewDiagram",
        "timing": "TimingDiagram", "timing_diagram": "TimingDiagram", "timingdiagram": "TimingDiagram",
        "profile": "ProfileDiagram", "profile_diagram": "ProfileDiagram", "profilediagram": "ProfileDiagram",
        "dfd": "DataFlowDiagram", "data_flow": "DataFlowDiagram", "dataflow": "DataFlowDiagram", "dataflowdiagram": "DataFlowDiagram",
        "batch": "Batch", "all": "Batch",
    }
    from core.business_design import BUSINESS_DIAGRAM_ALIASES
    mapping.update(BUSINESS_DIAGRAM_ALIASES)
    if norm in mapping:
        return mapping[norm]
    if norm == "raw" and vp_diagram_type and vp_diagram_type.strip():
        return vp_diagram_type.strip()
    raw = (dtype or "").strip()
    if raw and raw[0].isupper() and any(raw.endswith(sfx) for sfx in ("Diagram", "Chart", "Canvas", "Map", "Analysis", "Matrix", "Model")):
        return raw
    raise ValueError(
        f"Unknown diagram_type '{dtype}'. Use System Design (class, erd, use_case, state, activity, deployment, component, sequence, "
        "object, package, composite_structure, communication, interaction_overview, timing, profile, dfd), "
        "Business Design (bpmn, archimate, vsm, epc, process_map, org_chart, decision_model, decision_table, bmm, business_rules), "
        "'batch', or 'raw'."
    )


def _apply_node_meta(node: Any, raw: Any) -> None:
    if node is None or not isinstance(raw, dict):
        return
    if isinstance(raw.get("style"), dict):
        node.style.update(raw["style"])
    sts = raw.get("stereotypes")
    if sts is None and raw.get("stereotype"):
        sts = [raw["stereotype"]]
    if isinstance(sts, str):
        sts = [s.strip() for s in sts.split(",") if s.strip()]
    if isinstance(sts, list):
        for s in sts:
            sv = str(s).strip()
            if sv and sv not in node.stereotypes:
                node.stereotypes.append(sv)
    if isinstance(raw.get("tagged_values"), dict):
        node.tagged_values.update(raw["tagged_values"])
    if isinstance(raw.get("vp_properties"), dict):
        node.vp_properties.update(raw["vp_properties"])


def _populate_universal_extras(canonical: str, spec: dict[str, Any]) -> None:
    if not isinstance(spec, dict):
        return
    diag_style = spec.get("diagram_style") or spec.get("style")
    if isinstance(diag_style, dict) and diag_style:
        state.diagram_styles.setdefault(canonical, {}).update(diag_style)
    elem_styles = spec.get("element_styles")
    if isinstance(elem_styles, dict) and elem_styles:
        bucket = state.element_styles.setdefault(canonical, {})
        for k, v in elem_styles.items():
            if isinstance(v, dict):
                bucket[str(k)] = dict(v)
    raw_elems = spec.get("raw_elements")
    if isinstance(raw_elems, list) and raw_elems:
        state.raw_elements.setdefault(canonical, []).extend(e for e in raw_elems if isinstance(e, dict))
    raw_conns = spec.get("raw_connectors")
    if isinstance(raw_conns, list) and raw_conns:
        state.raw_connectors.setdefault(canonical, []).extend(c for c in raw_conns if isinstance(c, dict))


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
            _apply_node_meta(pkg, p)

    for c_raw in spec.get("classes", []):
        c = parse_named_item(c_raw)
        name = (c.get("name") or "").strip()
        if not name:
            continue

        raw_et = str(c.get("element_type", "")).strip().lower()
        et_map: dict[str, ClassElementType] = {
            "interface": "Interface",
            "enumeration": "Enumeration",
            "enum": "Enumeration",
            "datatype": "DataType",
            "data_type": "DataType",
            "primitivetype": "PrimitiveType",
            "primitive": "PrimitiveType",
            "signal": "Signal",
            "associationclass": "AssociationClass",
            "association_class": "AssociationClass",
        }
        elem_type: ClassElementType = (
            "Interface" if c.get("is_interface") else et_map.get(raw_et, "Class")
        )
        cls = state.find_class(name)
        if cls is None:
            cls = ClassNode(
                name=name,
                is_abstract=bool(c.get("is_abstract", False)),
                is_leaf=bool(c.get("is_leaf", False)),
                is_active=bool(c.get("is_active", False)),
                element_type=elem_type,
                literals=[str(x).strip() for x in (c.get("literals") or []) if str(x).strip()],
                template_params=[str(x).strip() for x in (c.get("template_params") or []) if str(x).strip()],
                description=c.get("description", ""),
            )
            state.add_node(cls)
        else:
            cls.is_abstract = bool(c.get("is_abstract", cls.is_abstract))
            cls.is_leaf = bool(c.get("is_leaf", cls.is_leaf))
            cls.is_active = bool(c.get("is_active", cls.is_active))
            cls.element_type = elem_type
            if c.get("literals"):
                cls.literals = [str(x).strip() for x in c["literals"] if str(x).strip()]
            if c.get("template_params"):
                cls.template_params = [str(x).strip() for x in c["template_params"] if str(x).strip()]
            if c.get("description"):
                cls.description = c["description"]
        _apply_node_meta(cls, c_raw if isinstance(c_raw, dict) else c)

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
                        is_static=bool(a.get("is_static", False)),
                        is_readonly=bool(a.get("is_readonly", False)),
                        is_derived=bool(a.get("is_derived", False)),
                        default_value=str(a.get("default_value", "")).strip(),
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
                    p_dir: ParamDirectionType = p_dir_raw if p_dir_raw in ("in", "out", "inout", "return") else "in"  # type: ignore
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
                        visibility=_norm_vis(m.get("visibility", "public")),
                        is_abstract=bool(m.get("is_abstract", False)),
                        is_static=bool(m.get("is_static", False)),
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
    if isinstance(spec.get("erd_options"), dict):
        state.erd_options.update(spec["erd_options"])

    raw_entities = spec.get("entities", spec.get("tables", []))
    for e_raw in raw_entities:
        e = parse_named_item(e_raw)
        ename = (e.get("name") or "").strip()
        if not ename:
            continue
        dm_raw = str(e.get("data_model", "physical")).strip().lower()
        dm_val = dm_raw if dm_raw in ("conceptual", "logical", "physical") else "physical"
        ent = state.find_entity(ename)
        if ent is None:
            ent = EntityNode(
                name=ename,
                schema_name=str(e.get("schema", e.get("schema_name", ""))).strip(),
                data_model=dm_val,  # type: ignore
                ddl_clauses=str(e.get("ddl_clauses", "")).strip(),
                description=e.get("description", ""),
            )
            state.add_node(ent)
        else:
            if e.get("description"):
                ent.description = e["description"]
            if e.get("schema") or e.get("schema_name"):
                ent.schema_name = str(e.get("schema", e.get("schema_name", ""))).strip()
            if e.get("data_model"):
                ent.data_model = dm_val  # type: ignore
        _apply_node_meta(ent, e_raw if isinstance(e_raw, dict) else e)

        for col_raw in e.get("columns", []):
            c = parse_er_column(col_raw)
            cname = (c.get("name") or "").strip()
            if not cname or any(ex.name == cname for ex in ent.columns):
                continue
            is_pk = bool(c.get("is_pk", c.get("is_primary_key", False)))
            is_fk = bool(c.get("is_fk", c.get("is_foreign_key", False)))

            # Auto-detect FK by naming convention if not explicitly set
            if not is_fk and _looks_like_fk_column(cname):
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
                    default_value=str(c.get("default_value", c.get("default", ""))).strip(),
                    check_constraint=str(c.get("check_constraint", "")).strip(),
                    id_generator=str(c.get("id_generator", "")).strip(),
                    unsigned=bool(c.get("unsigned", False)),
                    description=c.get("description", ""),
                )
            )

        for ix_raw in e.get("indexes", []):
            ix = parse_er_index(ix_raw)
            if ix.get("name") and not any(x.name == ix["name"] for x in ent.indexes):
                ent.indexes.append(DBIndexModel(name=ix["name"], columns=list(ix.get("columns", [])), is_unique=bool(ix.get("is_unique", False))))

        for tr_raw in e.get("triggers", []):
            tr = parse_er_trigger(tr_raw)
            if tr.get("name") and not any(x.name == tr["name"] for x in ent.triggers):
                ent.triggers.append(
                    DBTriggerModel(
                        name=tr["name"],
                        timing=str(tr.get("timing", "AFTER")),
                        events=str(tr.get("events", "INSERT")),
                        statement=str(tr.get("statement", "")),
                    )
                )

        for chk in e.get("check_constraints", []):
            cs = str(chk).strip()
            if cs and cs not in ent.check_constraints:
                ent.check_constraints.append(cs)

    # Views
    for v_raw in spec.get("views", []):
        v = parse_named_item(v_raw)
        vname = (v.get("name") or "").strip()
        if not vname or state.find_in(state.db_views, vname):
            continue
        vcols = [
            ColumnModel(
                name=(pc.get("name") or "col").strip(),
                type=str(pc.get("type", "varchar")).strip(),
                length=pc.get("length"),
                scale=pc.get("scale"),
            )
            for pc in (parse_er_column(cr) for cr in v.get("columns", []))
            if pc.get("name")
        ]
        vnode = DBViewNode(
            name=vname,
            sql=str(v.get("sql", v.get("query", ""))).strip(),
            columns=vcols,
            source_tables=[str(t).strip() for t in v.get("source_tables", []) if str(t).strip()],
            description=v.get("description", ""),
        )
        _apply_node_meta(vnode, v_raw if isinstance(v_raw, dict) else v)
        state.add_node(vnode)

    # Stored Procedures & Functions
    for p_raw in spec.get("procedures", spec.get("functions", [])):
        p = parse_named_item(p_raw)
        pname = (p.get("name") or "").strip()
        if not pname or state.find_in(state.db_procedures, pname):
            continue
        pkind = "function" if str(p.get("kind", "procedure")).strip().lower() == "function" else "procedure"
        pnode = DBProcedureNode(
            name=pname,
            kind=pkind,  # type: ignore
            params=[str(x).strip() for x in p.get("params", []) if str(x).strip()],
            return_type=str(p.get("return_type", "")).strip(),
            statement=str(p.get("statement", p.get("sql", ""))).strip(),
            description=p.get("description", ""),
        )
        _apply_node_meta(pnode, p_raw if isinstance(p_raw, dict) else p)
        state.add_node(pnode)

    # Sequences
    for s_raw in spec.get("sequences", []):
        s = parse_named_item(s_raw)
        sname = (s.get("name") or "").strip()
        if not sname or state.find_in(state.db_sequences, sname):
            continue
        snode = DBSequenceNode(
            name=sname,
            start_with=str(s.get("start_with", "1")),
            increment_by=str(s.get("increment_by", "1")),
            min_value=str(s.get("min_value", "")),
            max_value=str(s.get("max_value", "")),
            description=s.get("description", ""),
        )
        _apply_node_meta(snode, s_raw if isinstance(s_raw, dict) else s)
        state.add_node(snode)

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

        state.add_relation(
            ERRelation(
                source_id=src.id,
                target_id=tgt.id,
                type=rtype,
                name=str(r.get("name", "")).strip(),
                identifying=bool(r.get("identifying", False)),
                on_delete=str(r.get("on_delete", "")).strip(),
                on_update=str(r.get("on_update", "")).strip(),
                source_multiplicity=str(r.get("source_multiplicity", "")).strip(),
                target_multiplicity=str(r.get("target_multiplicity", "")).strip(),
            )
        )


def _populate_use_cases(spec: dict[str, Any], warnings: list[str]) -> None:
    for a_raw in spec.get("actors", []):
        a = parse_named_item(a_raw)
        if a.get("name"):
            act = state.find_actor(a["name"])
            if act is None:
                act = ActorNode(name=a["name"], description=a.get("description", ""))
                state.add_node(act)
            _apply_node_meta(act, a_raw if isinstance(a_raw, dict) else a)

    for uc_raw in spec.get("use_cases", []):
        uc = parse_named_item(uc_raw)
        if uc.get("name"):
            uc_node = state.find_use_case(uc["name"])
            if uc_node is None:
                uc_node = UseCaseNode(name=uc["name"], description=uc.get("description", ""))
                state.add_node(uc_node)
            _apply_node_meta(uc_node, uc_raw if isinstance(uc_raw, dict) else uc)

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
    raw_items = spec.get("states", [])
    parsed = [(s_raw, parse_state_item(s_raw)) for s_raw in raw_items]
    # Pass 1: create states (all 14 UML 2.5 vertex types)
    for s_raw, s in parsed:
        if not s.get("name"):
            continue
        st = state.find_state(s["name"])
        st_type = _norm_state_type(s.get("type", "State"))
        if st is None:
            st = StateNode(
                name=s["name"],
                type=st_type,
                entry_action=s.get("entry", ""),
                do_activity=s.get("do", ""),
                exit_action=s.get("exit", ""),
                description=s.get("description", ""),
            )
            state.add_node(st)
        else:
            if s.get("entry"): st.entry_action = s["entry"]
            if s.get("do"): st.do_activity = s["do"]
            if s.get("exit"): st.exit_action = s["exit"]
        _apply_node_meta(st, s_raw if isinstance(s_raw, dict) else s)

    # Pass 2: link nested composite parent states
    for _, s in parsed:
        parent_ref = s.get("parent") or s.get("parent_state")
        if s.get("name") and parent_ref:
            st = state.find_state(s["name"])
            parent = state.find_state(str(parent_ref).strip())
            if st and parent and not _creates_parent_cycle(state.states, "parent_state_id", st.id, parent.id):
                st.parent_state_id = parent.id

    for t_raw in spec.get("transitions", spec.get("relations", [])):
        t = parse_state_transition(t_raw)
        if not t.get("source") or not t.get("target"):
            continue
        src = state.find_state(t["source"])
        tgt = state.find_state(t["target"])
        if not src or not tgt or src.type in ("Final", "Terminate"):
            warnings.append(f"Skipped invalid transition: {t.get('source')} -> {t.get('target')}.")
            continue
        state.add_relation(
            TransitionModel(
                source_id=src.id,
                target_id=tgt.id,
                type="Transition",
                trigger_event=str(t.get("trigger", "")).strip(),
                guard_condition=str(t.get("guard", "")).strip(),
                effect=str(t.get("effect", "")).strip(),
            )
        )


def _populate_activity(spec: dict[str, Any], warnings: list[str]) -> None:
    for p_raw in spec.get("partitions", spec.get("activity_partitions", spec.get("swimlanes", []))):
        p = parse_named_item(p_raw)
        if p.get("name") and not state.find_activity_partition(p["name"]):
            part = ActivityPartitionNode(name=p["name"], description=p.get("description", ""))
            _apply_node_meta(part, p_raw if isinstance(p_raw, dict) else p)
            state.add_node(part)

    valid_types = (
        "Initial", "Action", "CallBehavior", "SendSignal", "AcceptEvent", "AcceptTimeEvent",
        "Decision", "Merge", "Fork", "Join", "ObjectNode", "DataStore", "CentralBuffer",
        "Final", "FlowFinal",
    )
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
        nt = next((v for v in valid_types if v.lower() == str(n.get("type", "Action")).strip().lower()), "Action")
        if node is None:
            node = ActivityNode(
                name=name,
                type=nt,  # type: ignore
                partition_id=part_obj.id if part_obj else None,
                description=n.get("description", ""),
            )
            state.add_node(node)
        _apply_node_meta(node, n_raw if isinstance(n_raw, dict) else n)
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
    parsed_nodes = [(n, parse_deployment_node(n)) for n in raw_nodes]

    # Pass 1: create all nodes
    nt_map = {
        "device": "Device",
        "env": "ExecutionEnvironment",
        "executionenvironment": "ExecutionEnvironment",
        "spec": "DeploymentSpecification",
        "deploymentspecification": "DeploymentSpecification",
        "component": "Component",
    }
    for n_raw, n in parsed_nodes:
        name = (n.get("name") or "").strip()
        if not name or state.find_deploy_node(name):
            continue
        nt_raw = str(n.get("node_type", n.get("type", "Node"))).strip().lower()
        nt = nt_map.get(nt_raw, "Node")
        dnode = DeployNode(
            name=name,
            node_type=nt,  # type: ignore
            deployment_location=str(n.get("deployment_location", "")).strip(),
            execution_location=str(n.get("execution_location", "")).strip(),
            description=n.get("description", ""),
        )
        _apply_node_meta(dnode, n_raw if isinstance(n_raw, dict) else n)
        state.add_node(dnode)

    # Pass 2: link parent_node hierarchy
    for _, n in parsed_nodes:
        name = (n.get("name") or "").strip()
        parent_ref = n.get("parent_node") or n.get("parent")
        if name and parent_ref:
            node = state.find_deploy_node(name)
            parent = state.find_deploy_node(str(parent_ref).strip())
            if node and parent and not _creates_parent_cycle(state.deployment_nodes, "parent_node_id", node.id, parent.id):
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
            if comp and parent and not _creates_parent_cycle(state.components, "parent_component_id", comp.id, parent.id):
                comp.parent_component_id = parent.id

    for c in parsed:
        name = (c.get("name") or "").strip()
        parent_ref = c.get("parent") or c.get("parent_component") or c.get("package")
        if name and parent_ref:
            comp = state.find_component(name)
            parent = state.find_component(str(parent_ref).strip())
            if comp and parent and not _creates_parent_cycle(state.components, "parent_component_id", comp.id, parent.id):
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


def _populate_constraints(spec: dict[str, Any]) -> None:
    for c_raw in spec.get("constraints", []):
        if isinstance(c_raw, str) and c_raw.strip():
            state.add_node(ConstraintNode(name="Constraint", expression=c_raw.strip()))
        elif isinstance(c_raw, dict) and (c_raw.get("expression") or c_raw.get("name")):
            expr = str(c_raw.get("expression") or c_raw.get("name")).strip()
            t_ids: list[str] = []
            for tref in c_raw.get("targets", c_raw.get("attached_to", [])) or []:
                node = state.find_node_by_name(str(tref).strip())
                if node:
                    t_ids.append(node.id)
            state.add_node(ConstraintNode(name=str(c_raw.get("name", "Constraint")), expression=expr, target_ids=t_ids))


def _populate_objects(spec: dict[str, Any], warnings: list[str]) -> None:
    for o_raw in spec.get("objects", spec.get("instances", [])):
        o = parse_object_instance(o_raw)
        name = (o.get("name") or "").strip()
        if not name:
            continue
        node = state.find_in(state.objects, name)
        if node is None:
            node = ObjectInstanceNode(
                name=name,
                classifier=str(o.get("classifier", "")).strip(),
                slots=[str(s).strip() for s in o.get("slots", []) if str(s).strip()],
                description=o.get("description", ""),
            )
            state.add_node(node)
        _apply_node_meta(node, o_raw if isinstance(o_raw, dict) else o)

    for l_raw in spec.get("links", spec.get("relations", [])):
        lk = parse_object_link(l_raw)
        src = state.find_in(state.objects, lk.get("source", ""))
        tgt = state.find_in(state.objects, lk.get("target", ""))
        if src and tgt:
            state.add_relation(RelationModel(source_id=src.id, target_id=tgt.id, type="Link", name=lk.get("name", "")))
        elif lk.get("source") or lk.get("target"):
            warnings.append(f"Skipped object link: {lk.get('source')} -- {lk.get('target')}")


def _populate_package_diagram(spec: dict[str, Any], warnings: list[str]) -> None:
    parsed = [(p_raw, parse_package_node(p_raw)) for p_raw in spec.get("packages", spec.get("nodes", []))]
    for p_raw, p in parsed:
        name = (p.get("name") or "").strip()
        if not name or state.find_in(state.package_nodes, name):
            continue
        kind = p.get("kind", "Package")
        if kind not in ("Package", "Model", "Subsystem"):
            kind = "Package"
        node = PackageDiagramNode(name=name, kind=kind, description=p.get("description", ""))  # type: ignore
        _apply_node_meta(node, p_raw if isinstance(p_raw, dict) else p)
        state.add_node(node)
    for _, p in parsed:
        if p.get("name") and p.get("parent"):
            ch = state.find_in(state.package_nodes, p["name"])
            par = state.find_in(state.package_nodes, str(p["parent"]).strip())
            if ch and par and not _creates_parent_cycle(state.package_nodes, "parent_id", ch.id, par.id):
                ch.parent_id = par.id
    for r_raw in spec.get("relations", []):
        r = parse_class_relation(r_raw)
        src = state.find_in(state.package_nodes, r.get("source", ""))
        tgt = state.find_in(state.package_nodes, r.get("target", ""))
        if src and tgt:
            state.add_relation(RelationModel(source_id=src.id, target_id=tgt.id, type=r.get("type", "Dependency"), name=r.get("name", "")))


def _populate_composite(spec: dict[str, Any], warnings: list[str]) -> None:
    parsed = [(n_raw, parse_composite_node(n_raw)) for n_raw in spec.get("nodes", spec.get("parts", []))]
    for n_raw, n in parsed:
        name = (n.get("name") or "").strip()
        if not name or state.find_in(state.composite_nodes, name):
            continue
        kind = n.get("kind", "Part")
        if kind not in ("StructuredClass", "Part", "Port", "Collaboration", "CollaborationUse"):
            kind = "Part"
        node = CompositeNode(
            name=name,
            kind=kind,  # type: ignore
            classifier=str(n.get("classifier", "")).strip(),
            multiplicity=str(n.get("multiplicity", "")).strip(),
            description=n.get("description", ""),
        )
        _apply_node_meta(node, n_raw if isinstance(n_raw, dict) else n)
        state.add_node(node)
    for _, n in parsed:
        if n.get("name") and n.get("parent"):
            ch = state.find_in(state.composite_nodes, n["name"])
            par = state.find_in(state.composite_nodes, str(n["parent"]).strip())
            if ch and par and not _creates_parent_cycle(state.composite_nodes, "parent_id", ch.id, par.id):
                ch.parent_id = par.id
    for c_raw in spec.get("connectors", spec.get("relations", [])):
        c = parse_object_link(c_raw)
        src = state.find_in(state.composite_nodes, c.get("source", ""))
        tgt = state.find_in(state.composite_nodes, c.get("target", ""))
        if src and tgt:
            state.add_relation(RelationModel(source_id=src.id, target_id=tgt.id, type="Connector", name=c.get("name", "")))


def _populate_communication(spec: dict[str, Any], warnings: list[str]) -> None:
    for p_raw in spec.get("participants", spec.get("lifelines", [])):
        p = parse_sequence_lifeline(p_raw)
        name = (p.get("name") or "").strip()
        if not name or state.find_in(state.comm_participants, name):
            continue
        kind = "Actor" if str(p.get("type", "")).lower() == "actor" else "Lifeline"
        node = CommunicationParticipant(name=name, kind=kind, description=p.get("description", ""))  # type: ignore
        _apply_node_meta(node, p_raw if isinstance(p_raw, dict) else p)
        state.add_node(node)
    for idx, m_raw in enumerate(spec.get("messages", []), start=1):
        m = parse_communication_message(m_raw)
        src = state.find_in(state.comm_participants, m.get("source", ""))
        tgt = state.find_in(state.comm_participants, m.get("target", ""))
        if src and tgt:
            state.comm_messages.append(
                CommunicationMessageModel(
                    source_id=src.id,
                    target_id=tgt.id,
                    seq_no=str(m.get("seq_no") or idx),
                    label=str(m.get("label", m.get("name", ""))).strip(),
                )
            )


def _populate_overview(spec: dict[str, Any], warnings: list[str]) -> None:
    for n_raw in spec.get("nodes", []):
        n = parse_overview_node(n_raw)
        name = (n.get("name") or "").strip()
        if not name or state.find_in(state.overview_nodes, name):
            continue
        node = InteractionOverviewNode(name=name, kind=n.get("kind", "InteractionUse"), description=n.get("description", ""))  # type: ignore
        _apply_node_meta(node, n_raw if isinstance(n_raw, dict) else n)
        state.add_node(node)
    for f_raw in spec.get("flows", spec.get("relations", [])):
        f = parse_activity_flow(f_raw)
        src = state.find_in(state.overview_nodes, f.get("source", ""))
        tgt = state.find_in(state.overview_nodes, f.get("target", ""))
        if src and tgt:
            g = str(f.get("guard", "")).strip()
            state.add_relation(RelationModel(source_id=src.id, target_id=tgt.id, type="ControlFlow", name=g, guard_condition=g))


def _populate_timing(spec: dict[str, Any], warnings: list[str]) -> None:
    for lf_raw in spec.get("lifelines", []):
        lf = parse_timing_lifeline(lf_raw)
        name = (lf.get("name") or "").strip()
        if not name or state.find_in(state.timing_lifelines, name):
            continue
        node = TimingLifelineNode(
            name=name,
            kind=lf.get("kind", "StateLifeline"),  # type: ignore
            states=list(lf.get("states", [])),
            timeline=list(lf.get("timeline", [])),
            description=lf.get("description", ""),
        )
        _apply_node_meta(node, lf_raw if isinstance(lf_raw, dict) else lf)
        state.add_node(node)
    for m_raw in spec.get("messages", []):
        if isinstance(m_raw, str) and m_raw.strip():
            state.timing_messages.append({"name": m_raw.strip()})
        elif isinstance(m_raw, dict) and m_raw.get("name"):
            state.timing_messages.append(dict(m_raw))


def _populate_profile(spec: dict[str, Any], warnings: list[str]) -> None:
    parsed = [(n_raw, parse_profile_node(n_raw)) for n_raw in spec.get("nodes", spec.get("elements", []))]
    for n_raw, n in parsed:
        name = (n.get("name") or "").strip()
        if not name or state.find_in(state.profile_nodes, name):
            continue
        node = ProfileElementNode(
            name=name,
            kind=n.get("kind", "Stereotype"),  # type: ignore
            attributes=list(n.get("attributes", [])),
            description=n.get("description", ""),
        )
        _apply_node_meta(node, n_raw if isinstance(n_raw, dict) else n)
        state.add_node(node)
    for _, n in parsed:
        if n.get("name") and n.get("parent"):
            ch = state.find_in(state.profile_nodes, n["name"])
            par = state.find_in(state.profile_nodes, str(n["parent"]).strip())
            if ch and par and not _creates_parent_cycle(state.profile_nodes, "parent_id", ch.id, par.id):
                ch.parent_id = par.id
    for r_raw in spec.get("relations", []):
        r = parse_class_relation(r_raw)
        src = state.find_in(state.profile_nodes, r.get("source", ""))
        tgt = state.find_in(state.profile_nodes, r.get("target", ""))
        if src and tgt:
            rtype = "Generalization" if r.get("type") == "Generalization" else "Extension"
            state.add_relation(RelationModel(source_id=src.id, target_id=tgt.id, type=rtype, name=r.get("name", "")))


def _populate_dfd(spec: dict[str, Any], warnings: list[str]) -> None:
    # Accept either unified 'nodes' list or grouped 'entities'/'processes'/'data_stores'
    all_raw: list[tuple[Any, str]] = [(x, "") for x in spec.get("nodes", [])]
    all_raw += [(x, "ExternalEntity") for x in spec.get("entities", spec.get("external_entities", []))]
    all_raw += [(x, "Process") for x in spec.get("processes", [])]
    all_raw += [(x, "DataStore") for x in spec.get("data_stores", spec.get("stores", []))]

    for raw_item, forced_kind in all_raw:
        n = parse_dfd_node(raw_item)
        name = (n.get("name") or "").strip()
        if not name or state.find_in(state.dfd_nodes, name):
            continue
        kind = forced_kind or n.get("kind", "Process")
        node = DFDElementNode(
            name=name,
            kind=kind,  # type: ignore
            df_id=str(n.get("df_id", "")).strip(),
            location=str(n.get("location", "")).strip(),
            description=n.get("description", ""),
        )
        _apply_node_meta(node, raw_item if isinstance(raw_item, dict) else n)
        state.add_node(node)

    for f_raw in spec.get("flows", spec.get("relations", [])):
        f = parse_dfd_flow(f_raw)
        src = state.find_in(state.dfd_nodes, f.get("source", ""))
        tgt = state.find_in(state.dfd_nodes, f.get("target", ""))
        if src and tgt:
            state.add_relation(
                RelationModel(
                    source_id=src.id,
                    target_id=tgt.id,
                    type="DataFlow",
                    name=str(f.get("name", "")).strip(),
                    bidirectional=bool(f.get("bidirectional", False)),
                )
            )
        elif f.get("source") or f.get("target"):
            warnings.append(f"Skipped DFD flow: {f.get('source')} -> {f.get('target')}")


def _encode_png_image_content(png_path: str, max_width: int = 1024) -> Any:
    """Load PNG from disk, optionally downscale to <= max_width px, and return MCP ImageContent."""
    from mcp.types import ImageContent

    with open(png_path, "rb") as f:
        raw = f.read()

    try:
        from PIL import Image

        with Image.open(io.BytesIO(raw)) as im:
            if im.width > max_width:
                ratio = max_width / float(im.width)
                im = im.resize((max_width, max(1, int(im.height * ratio))), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, format="PNG", optimize=True)
                raw = buf.getvalue()
    except Exception:
        pass

    return ImageContent(type="image", data=base64.b64encode(raw).decode("ascii"), mimeType="image/png")


def _wrap_with_vision_image(text: str, png_path: str) -> Any:
    try:
        from mcp.types import TextContent

        img = _encode_png_image_content(png_path)
        return [TextContent(type="text", text=text), img]
    except Exception:
        return text


def _maybe_attach_vision(text: str, bridge: Optional[dict[str, Any]], diagram_name: str = "") -> Any:
    if not bridge or not bridge.get("vision_enabled"):
        return text
    fd, tmp_png = tempfile.mkstemp(prefix="vp_mcp_vision_", suffix=".png")
    os.close(fd)
    try:
        exp = export_vp_image(diagram_name=diagram_name or None, output_path=tmp_png)
        if exp and exp.get("success") and exp.get("image_path") and os.path.exists(exp["image_path"]):
            return _wrap_with_vision_image(text + "\nAI Vision: attached PNG preview.", exp["image_path"])
        return text
    finally:
        try:
            if os.path.exists(tmp_png):
                os.remove(tmp_png)
        except OSError:
            pass


def _state_has_elements() -> bool:
    return bool(
        state.classes or state.packages or state.entities or state.db_views
        or state.db_procedures or state.db_sequences or state.actors or state.use_cases
        or state.states or state.activity_nodes or state.deployment_nodes or state.components
        or state.seq_lifelines or state.objects or state.package_nodes or state.composite_nodes
        or state.comm_participants or state.overview_nodes or state.timing_lifelines
        or state.profile_nodes or state.dfd_nodes or state.raw_elements or state.raw_connectors
    )


def _sync_or_export(
    diagram_types: Optional[list[str]],
    layout: str,
    connector_style: str,
    export_path: str = "",
    preserve_layout: bool = True,
) -> tuple[str, Optional[dict[str, Any]], str]:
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
            preserve_layout=preserve_layout,
        )
        if res and res.get("success"):
            rendered_parts = []
            audit_parts = []
            vp_warnings: list[str] = []
            last_diag_name = ""
            for d in res.get("diagrams", []):
                last_diag_name = d.get("name", last_diag_name)
                rendered_parts.append(f"{d['name']} ({d['elements']} elems)")
                for w in d.get("warnings") or []:
                    vp_warnings.append(str(w))
                aud = d.get("audit")
                if isinstance(aud, dict):
                    ov = aud.get("overlaps", 0)
                    oop = aud.get("out_of_parent", 0)
                    bnds = aud.get("bounds", "")
                    if ov == 0 and oop == 0:
                        audit_parts.append(f"{d['name']}: OK ({bnds})")
                    else:
                        detail = []
                        if ov:
                            detail.append(f"overlaps={ov} {aud.get('overlap_pairs', [])[:3]}")
                        if oop:
                            detail.append(f"out_of_parent={oop} {aud.get('out_of_parent_names', [])[:3]}")
                        audit_parts.append(f"{d['name']}: WARN {', '.join(detail)}")
            messages.append(f"Live Sync (Native OpenAPI + Auto-Layout): {', '.join(rendered_parts)}")
            if audit_parts:
                messages.append("Geometry Audit: " + " | ".join(audit_parts))
            if vp_warnings:
                messages.append("VP Engine Notes: " + "; ".join(vp_warnings[:8]))
            return "\n".join(messages), bridge, last_diag_name
        err = res.get("error", "unknown error") if res else "connection failed"
        messages.append(f"Live Sync warning ({err}); falling back to XMI.")

    # Offline fallback or legacy plugin fallback
    if not export_path:
        fallback_path = os.path.abspath(f"{_safe_filename(state.name, 'ProjectModel')}.xmi")
        abs_xmi = XMIBuilder(state).export(fallback_path)
        if bridge:
            imp = import_xmi_in_vp(abs_xmi)
            if imp and imp.get("success"):
                messages.append(f"Live Sync (XMI import fallback): {abs_xmi}")
                return "\n".join(messages), bridge, ""
        messages.append(
            f"Visual Paradigm bridge offline ({get_vp_bridge_url()}). Saved standalone XMI: {abs_xmi} "
            f"(Import via Project > Import > XMI... or click Connect in VP's MCP menu)."
        )
    return "\n".join(messages), bridge, ""


# ---------------------------------------------------------
# Shared Memory Singletons
# ---------------------------------------------------------

style_memory = StyleMemory()
arch_graph = ArchitectureKnowledgeGraph()

DSL_GUIDE_TEXT = """# MCP Visual Paradigm — Compact 1-Line DSL Reference (14 UML 2.5 + Full ERD + DFD)

Pass these shorthands directly inside `build_diagram(diagram_type, spec)`:

- **class**:
  packages: ["Client", {"name": "pages", "parent": "Client"}]
  classes: [{name, package, element_type: "Class|Interface|Enumeration|DataType|Signal", literals: ["PAID"], template_params: ["T"], attributes: ["- id: UUID = gen() {readonly}"], methods: ["+ run(out ok: bool): void {abstract}"]}]
  relations: ["Order *-- 1..* OrderItem", "Cart o-- 0..* Item", "Sub --|> Base", "Impl ..|> IFace", "A ..> B <<use>>", "PkgA ..> PkgB <<import>>"]
- **erd** (Conceptual / Logical / Physical):
  erd_options: {data_model: "physical|logical|conceptual", show_column_types: true, show_triggers: true}
  entities: [{name: "order_items", columns: ["order_id: int4 PK FK", "product_id: int4 PK FK", "qty: int4 NOT NULL DEFAULT 1 CHECK(qty > 0)"], indexes: ["idx_prod (product_id) UNIQUE"], triggers: ["trg_audit AFTER INSERT : ..."]}]
  views: [{name: "v_active_orders", sql: "SELECT ...", columns: ["id: int4", "total: numeric(12,2)"]}]
  procedures: [{name: "sp_recalc", params: ["IN order_id INT"], statement: "..."}]
  sequences: [{name: "seq_orders", start_with: "1000", increment_by: "1"}]
  relations: ["users 1:N orders [identifying, on_delete=CASCADE] : places"]
- **use_case**:
  actors: ["Accountant"], use_cases: ["PayDividends"], system_boundary: {name: "System", use_cases: [...]}
  relations: ["Accountant -- PayDividends", "PayDividends ..> Audit <<include>>", "Filter ..> PayDividends <<extend: Filter data>>", "SubUC --|> BaseUC"]
- **state** (all 14 UML 2.5 vertex types):
  states: ["Init [initial]", "Draft", "Valid? [choice]", "J [junction]", "Active", "In [entry] @Active", "H [h] @Active", "F [fork] @Active", "Pack @Active (entry: load)", "Jn [join] @Active", "Out [exit] @Active", "Ship [submachine]", "Abort [terminate]", "Done [final]"]
  transitions: ["Draft -> Valid? : submit [valid] / notify()"]
- **activity** (all 15 UML 2.5 node types):
  partitions: ["User", "API"], nodes: ["Start [initial] @User", "Wait 5m [timer] @API", "Notify [signal] @API", "Order [object]", "DB [datastore]", "Valid? [decision] @API", "End [final] @User"]
  flows: ["Valid? -> End [yes]"]
- **deployment**:
  nodes: ["Client PC [device]", "App Server [device]", ".NET 8 [env] @App Server", "appsettings.json [spec] @.NET 8"]
  artifacts: ["api.dll @.NET 8"], paths: ["Client PC -- App Server : HTTPS (443)"]
- **component**:
  components: ["Web [package]", "api @Web (ports: HTTP)", "REST API [interface]", "Backend [package]", "Controllers @Backend"]
  relations: ["api ..> REST API : HTTPS/JSON", "Controllers ..|> REST API", "api ..> models <<use>>"]
- **sequence** (all 12 CombinedFragment operators + Async/Destroy):
  lifelines: ["User [actor]", "LoginPage", "AuthController"]
  messages: ["User -> LoginPage : submit()", "AuthController ->> Audit : logAsync()", "AuthController --> LoginPage : JWT", "AuthController ->x Session : destroy()"]
  fragments: [{operator: "alt|opt|loop|par|break|critical|neg|assert|strict|seq|ignore|consider", operands: [{guard: "[ok]", messages: [...]}]}]
- **object**:
  objects: ["order1 : Order (total = 1500, status = 'paid')", "item1 : OrderItem (qty = 2)"]
  links: ["order1 -- item1 : items"]
- **package**:
  packages: ["Enterprise [model]", "Billing [subsystem] @Enterprise", "Web @Enterprise"]
  relations: ["Web ..> Billing <<import>>"]
- **composite_structure**:
  nodes: ["Car [structured]", "engine : Engine [1] @Car", "wheels : Wheel [4] @Car", "fuelIn [port] @Car"]
  connectors: ["fuelIn -- engine : fuel", "engine -- wheels : drive"]
- **communication**:
  participants: ["Customer [actor]", "OrderUI", "OrderService"]
  messages: ["Customer -> OrderUI : 1: submitOrder()", "OrderUI -> OrderService : 1.1: create()"]
- **interaction_overview**:
  nodes: ["Start [initial]", "sd Authenticate [ref]", "Valid? [decision]", "sd Checkout [ref]", "End [final]"]
  flows: ["Start -> sd Authenticate", "sd Authenticate -> Valid?", "Valid? -> sd Checkout [ok]", "sd Checkout -> End"]
- **timing**:
  lifelines: ["Order [state]: Idle, Pending, Paid @ 0s=Idle, 10s=Pending, 25s=Paid"]
  messages: ["pay()"]
- **profile**:
  nodes: ["Class [metaclass]", "CloudProfile [profile]", "Microservice [stereotype] @CloudProfile (tier: String, replicas: int)"]
  relations: ["Microservice ..> Class"]
- **dfd** (Data Flow Diagram — Yourdon / Gane & Sarson):
  nodes: ["Customer [entity] (E1)", "Receive Order [process] (1.0 | API Gateway)", "Orders DB [store] (1)"]
  flows: ["Customer -> Receive Order : Order Request", "Receive Order <-> Orders DB : Save / Read"]
- **bpmn** (BPMN 2.0 Business Process):
  pools: ["Customer [blackbox]", {"name": "Company", "lanes": ["Sales", "Warehouse"]}]
  nodes: ["Order Received [start:message] @Sales", "Check Stock [service] @Sales", "In Stock? [xor] @Sales", "Pack [user] @Warehouse", "Shipped [end:message] @Warehouse"]
  flows: ["Customer ==> Order Received : Request", "Order Received -> Check Stock -> In Stock?", "In Stock? -> Pack [yes]", "In Stock? -> Notify [no / default]"]
- **archimate** / **vsm** (ArchiMate 3.x & Value Stream Mapping):
  elements: ["Goal [Goal]", "Capability [Capability]", "Actor [BusinessActor]", "Process [BusinessProcess]", "API [ApplicationService]", "Backend [ApplicationComponent]", "PostgreSQL [SystemSoftware]"]
  relations: ["Process --|> Capability [Realization]", "API -> Process [Serving]", "Backend -> Data [Access:rw]"]
- **epc**: nodes: ["Order Received [event]", "Verify [function]", "OK? [xor]", "Sales [role]", "ERP [system]"], flows: ["Order Received -> Verify -> OK?", "Sales -- Verify [org]", "ERP ..> Verify [info]"]
- **process_map**: processes: ["Governance [management]", "Order Fulfillment [core]", "IT Ops [support]"], links: ["Order Fulfillment -> Billing"]
- **org_chart**: units: ["CEO", "CTO [Engineering] @CEO", "CFO [Finance] @CEO", "Backend Lead @CTO"]
- **decision_model**: decisions: ["Approve Payout"], rule_families: ["Tax Rules : Residency, Income => Rate"], relations: ["Tax Rules -> Approve Payout [rule_family]"]
- **decision_table**: conditions: ["Residency", "Profit > 0"], actions: ["Rate", "Status"], rules: ["R1: Resident | Yes => 13% | Approve"]
- **bmm** / **business_rules**: elements: ["Zero Errors [Vision]", "Automate [Mission]", "Compliance [Goal]", "Web App [Strategy]", "RBAC [Policy]"], rules: ["BR-01: Payout cannot precede accrual"], relations: ["Automate -> Zero Errors : realizes"]
- **notes & constraints** (any diagram): notes: ["Comment"], constraints: [{expression: "{xor}", targets: ["A", "B"]}]
- **styling & universal VP objects** (any diagram): read `vp://styling-guide` or call `vp_catalog(...)`.
"""

STYLING_GUIDE_TEXT = """# MCP Visual Paradigm — 1-to-1 Styling, Metadata & Universal VP Objects

Any element dict in `build_diagram`, or `diagram_style` / `element_styles` at diagram level, or `patch_diagram` live ops supports native Visual Paradigm formatting:

## Element `style` object
```json
{
  "fill": "#E8F4FD",
  "fill_gradient": {"color1": "#FFFFFF", "color2": "#D6ECFA", "style": "vertical", "transparency": 0},
  "line": {"color": "#2B6CB0", "weight": 2.0, "dash": "solid|dashed|dotted|dashdot|Style1..Style22", "cap": "round"},
  "font": {"name": "Segoe UI", "size": 11, "bold": true, "italic": false, "color": "#1A202C"},
  "caption_side": "north|south|east|west|center|none",
  "presentation": "standard|stereotype_icon|image|primitive|follow_diagram",
  "primitive_shape": "rectangle|rounded_rectangle|oval",
  "z_order": "front|back",
  "connector_style": "rectilinear|oblique|curve|round_rectilinear",
  "compartments": {"show_attributes": true, "show_operations": true, "show_columns_mode": "all|pk_only|pk_fk_only|none", "interface_ball": false},
  "ui_properties": {}
}
```

## Diagram `diagram_style`
`{"background": "#FAFAFA", "grid_visible": false, "show_stereotypes": true, "show_tagged_values": true, "show_constraints": true}`

## Universal Metadata (any element)
- `stereotypes`: `["entity", "aggregateRoot"]`
- `tagged_values`: `{"owner": "billing", "sla": "99.95%"}`
- `vp_properties`: any native setter from `vp_catalog(scope="inspect_type", query="<Type>")`

## Raw VP Elements & Connectors (all 1,318 openapi.jar types & 89 diagram types)
Pass `raw_elements` / `raw_connectors` inside any `build_diagram` spec (or `diagram_type="raw"` with `spec["vp_diagram_type"]`):
```json
{
  "vp_diagram_type": "ObjectDiagram",
  "raw_elements": [
    {"id": "o1", "vp_model_type": "InstanceSpecification", "name": "order1 : Order", "x": 100, "y": 100, "style": {"fill": "#FEFCE8"}}
  ],
  "raw_connectors": [
    {"vp_model_type": "Link", "source_id": "o1", "target_id": "o2", "name": "items"}
  ]
}
```

## Instant In-Place Live Patch (`patch_diagram` without full redraw)
`set_style`, `set_diagram_style`, `set_property`, `add_stereotype`, `remove_stereotype`, `set_tagged_value`, `add_element`, `add_connector`, `delete_element`.
"""


# ---------------------------------------------------------
# 9 Focused MCP Tools (Lean Schemas)
# ---------------------------------------------------------

def read_requirements(
    filepath: Annotated[
        str,
        Field(description="Absolute or relative path to a local requirements file (.docx, .md, .txt, or .json)."),
    ],
) -> str:
    """Parse a local requirements specification file (.docx, .md, .txt, or .json) into structured Markdown text.

    Use before `build_diagram` when starting from a specification document; do not use for source code repositories (use `scan_codebase` instead).
    Read-only local file access with no side effects. Returns extracted Markdown content and character count, or an error if the file cannot be read.
    """
    try:
        content = RequirementsDocReader.read_document(filepath)
        return f"Read '{filepath}' ({len(content)} chars):\n\n{content}"
    except Exception as e:
        raise _MCPToolError(str(e)) from e


def build_diagram(
    diagram_type: Annotated[
        str,
        Field(description="Target diagram type: System Design ('class', 'erd', 'use_case', 'state', 'activity', 'deployment', 'component', 'sequence', 'object', 'package', 'composite_structure', 'communication', 'interaction_overview', 'timing', 'profile', 'dfd'), Business Design ('bpmn', 'archimate', 'vsm', 'epc', 'process_map', 'org_chart', 'decision_model', 'decision_table', 'bmm', 'business_rules'), 'batch', 'raw' (with spec['vp_diagram_type']), or any VP diagram type from vp_catalog(scope='diagrams')."),
    ],
    spec: Annotated[
        dict[str, Any],
        Field(description="Diagram specification dict using compact 1-line DSL (read vp://dsl-guide or call get_blueprint first for exact keys)."),
    ],
    mode: Annotated[
        Literal["append", "replace"],
        Field(description="'append' merges into the current in-memory model; 'replace' clears in-memory state first before building."),
    ] = "append",
    diagram_name: Annotated[
        str,
        Field(description="Optional custom diagram title in Visual Paradigm; ignored when diagram_type='batch'."),
    ] = "",
    layout: Annotated[
        Literal["auto", "hierarchical", "orthogonal", "tree", "organic", "route_only"],
        Field(description="Visual Paradigm layout algorithm; 'auto' inherits the user's saved style profile."),
    ] = "auto",
    connector_style: Annotated[
        Literal["", "rectilinear", "straight", "curved"],
        Field(description="Connector routing style; empty string inherits the saved style profile (default 'rectilinear')."),
    ] = "",
    export_path: Annotated[
        str,
        Field(description="Optional file path to also save a standalone XMI 2.1 export (.xmi extension added if omitted)."),
    ] = "",
    preserve_layout: Annotated[
        bool,
        Field(description="When true (default), preserves existing manual shape positions and connector waypoints in Visual Paradigm if updating an existing diagram; set false for a fresh auto-layout."),
    ] = True,
) -> Any:
    """Build a complete UML or ER diagram in one call and render it natively in Visual Paradigm (or save standalone XMI 2.1 if VP is offline).

    Use to create or regenerate full diagrams from a spec; use `patch_diagram` for small incremental edits, and `scan_codebase` for local source code repositories.
    Side effects: saves an undo snapshot, mutates in-memory model (`mode='replace'` clears prior state), updates `.vp-mcp/architecture_graph.json`, renders into an open Visual Paradigm project via 127.0.0.1:19842 (preserving manual layout when `preserve_layout=true`), or writes a `.xmi` file when offline or `export_path` is set.
    Returns sync status, graph counts, automatic Geometry Audit (overlaps and out_of_parent), linter summary, and optionally a PNG preview if VP's AI Vision toggle is enabled.
    """
    if not isinstance(spec, dict):
        raise _MCPToolError("'spec' must be a dict.")

    snap_taken = False
    try:
        canonical = _norm_diagram_type(diagram_type, str(spec.get("vp_diagram_type", "")))
        state.snapshot(f"build {canonical}")
        snap_taken = True

        # Apply saved user style defaults when not explicitly overridden
        prof = style_memory.load()
        eff_layout = layout if layout and layout != "auto" else prof.get("layout_mode", "auto")
        eff_conn = connector_style or prof.get("connector_style", "rectilinear")

        proj_name = str(spec.get("project_name") or state.name or "ArchitectureProject").strip() or "ArchitectureProject"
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
        elif canonical == "ObjectDiagram":
            _populate_objects(spec, warnings)
        elif canonical == "PackageDiagram":
            _populate_package_diagram(spec, warnings)
        elif canonical == "CompositeStructureDiagram":
            _populate_composite(spec, warnings)
        elif canonical == "CommunicationDiagram":
            _populate_communication(spec, warnings)
        elif canonical == "InteractionOverviewDiagram":
            _populate_overview(spec, warnings)
        elif canonical == "TimingDiagram":
            _populate_timing(spec, warnings)
        elif canonical == "ProfileDiagram":
            _populate_profile(spec, warnings)
        elif canonical == "DataFlowDiagram":
            _populate_dfd(spec, warnings)
        elif canonical == "Batch":
            _populate_classes(spec, warnings)
            _populate_erd(spec, warnings)
            _populate_use_cases(spec, warnings)
            _populate_states(spec, warnings)
            _populate_activity(spec, warnings)
            _populate_deployment(spec, warnings)
            _populate_components(spec, warnings)
            _populate_sequence(spec, warnings)
            _populate_objects(spec, warnings)
            _populate_package_diagram(spec, warnings)
            _populate_composite(spec, warnings)
            _populate_communication(spec, warnings)
            _populate_overview(spec, warnings)
            _populate_timing(spec, warnings)
            _populate_profile(spec, warnings)
            _populate_dfd(spec, warnings)
            from core.business_design import BUSINESS_DIAGRAM_ALIASES, parse_business_spec
            for b_key, b_canon in BUSINESS_DIAGRAM_ALIASES.items():
                if b_key in spec and isinstance(spec[b_key], dict):
                    b_payload, b_warn = parse_business_spec(b_canon, b_key, spec[b_key])
                    state.set_business_diagram(b_canon, b_payload)
                    warnings.extend(b_warn)
        else:
            from core.business_design import BUSINESS_CANONICAL_TYPES, parse_business_spec
            if canonical in BUSINESS_CANONICAL_TYPES:
                b_payload, b_warn = parse_business_spec(canonical, diagram_type, spec)
                state.set_business_diagram(canonical, b_payload)
                warnings.extend(b_warn)
        _populate_universal_extras(canonical, spec)
        _populate_constraints(spec)
        _populate_notes(spec)

        lint_report = ArchitectureLinter(state).lint(auto_fix=True)
        target_types = None if canonical == "Batch" else [canonical]
        g_stats = arch_graph.sync_from_state(state, action_note=f"build {canonical}", diagram_types=target_types)
        sync_msg, bridge, last_diag = _sync_or_export(
            target_types,
            layout=eff_layout,
            connector_style=eff_conn,
            export_path=export_path,
            preserve_layout=preserve_layout,
        )

        out = [
            f"OK [{canonical}] Project='{state.name}' | Graph(nodes={g_stats['nodes']}, cross_links={g_stats['cross_links']})",
            sync_msg,
        ]
        if lint_report.fixed_count or lint_report.error_count:
            out.append(f"Linter: errors={lint_report.error_count}, warnings={lint_report.warning_count}, auto_fixed={lint_report.fixed_count}")
        if warnings:
            out.append("Notes: " + "; ".join(warnings[:6]))
        return _maybe_attach_vision("\n".join(out), bridge, diagram_name=last_diag or diagram_name)
    except _MCPToolError:
        if snap_taken:
            state.undo()
        raise
    except Exception as e:
        if snap_taken:
            state.undo()
        raise _MCPToolError(str(e)) from e


def patch_diagram(
    ops: Annotated[
        list[dict[str, Any]],
        Field(description="Ordered list of edit operations; each dict requires 'op' in {'add_attribute','add_method','add_column','add_relation','add_note','set_doc','remove','clear','undo','set_style','set_diagram_style','set_property','add_stereotype','remove_stereotype','set_tagged_value','add_element','add_connector','delete_element'} plus target fields."),
    ],
    sync: Annotated[
        bool,
        Field(description="When true (default), applies live edits or re-renders touched diagrams in Visual Paradigm immediately."),
    ] = True,
    layout: Annotated[
        Literal["auto", "hierarchical", "orthogonal", "tree", "organic", "route_only"],
        Field(description="Visual Paradigm layout algorithm applied when sync=true."),
    ] = "auto",
    connector_style: Annotated[
        Literal["", "rectilinear", "straight", "curved"],
        Field(description="Connector routing style when sync=true; empty string uses saved style profile."),
    ] = "",
    preserve_layout: Annotated[
        bool,
        Field(description="When true (default), preserves existing manual shape positions and connector waypoints in Visual Paradigm."),
    ] = True,
    diagram_name: Annotated[
        str,
        Field(description="Optional open Visual Paradigm diagram title targeted by live in-place ops (set_style, set_property, add_element, etc.); empty targets the active diagram."),
    ] = "",
) -> Any:
    """Apply incremental model edits or instant live in-place styling/property/stereotype/raw-element patches on an open Visual Paradigm diagram.

    Use for targeted changes, 1-to-1 styling tweaks (`set_style`, `set_property`, `add_stereotype`, `set_tagged_value`, `add_element`), or reverting (`op='undo'`); use `build_diagram` when creating a new diagram from scratch.
    Side effects: saves an undo snapshot before mutating in-memory state, updates `.vp-mcp/architecture_graph.json`, and either patches the open VP diagram in-place via `POST /patch` (without redrawing) or re-renders touched diagrams via 127.0.0.1:19842 when `sync=true`.
    Returns applied operations, warnings, Live Sync / Geometry Audit output, and optionally a PNG preview if VP's AI Vision toggle is enabled.
    """
    _LIVE_OPS = {
        "set_style", "set_diagram_style", "set_property",
        "add_stereotype", "remove_stereotype", "set_tagged_value",
        "add_element", "add_connector", "delete_element",
    }
    snap_taken = False
    try:
        prof = style_memory.load()
        eff_conn = connector_style or prof.get("connector_style", "rectilinear")
        applied: list[str] = []
        warnings: list[str] = []
        touched: set[str] = set()
        live_ops: list[dict[str, Any]] = []
        has_structural_ops = False

        has_non_undo = any(isinstance(i, dict) and str(i.get("op", "")).strip().lower() != "undo" for i in (ops or []))
        if has_non_undo:
            state.snapshot("patch")
            snap_taken = True

        for item in ops or []:
            if not isinstance(item, dict):
                continue
            op = str(item.get("op", "")).strip().lower()

            if op in _LIVE_OPS:
                # Mirror style/metadata changes into in-memory state when target node exists locally
                tgt_ref = str(item.get("target") or item.get("name") or item.get("element") or "").strip()
                node = state.find_node_by_name(tgt_ref) if tgt_ref else None
                if node is not None:
                    if op == "set_style" and isinstance(item.get("style"), dict):
                        node.style.update(item["style"])
                    elif op == "set_property":
                        if isinstance(item.get("vp_properties"), dict):
                            node.vp_properties.update(item["vp_properties"])
                        elif item.get("property") and "value" in item:
                            node.vp_properties[str(item["property"])] = item["value"]
                    elif op == "add_stereotype" and item.get("stereotype"):
                        st_val = str(item["stereotype"]).strip()
                        if st_val and st_val not in node.stereotypes:
                            node.stereotypes.append(st_val)
                    elif op == "remove_stereotype" and item.get("stereotype"):
                        st_val = str(item["stereotype"]).strip()
                        node.stereotypes = [s for s in node.stereotypes if s.lower() != st_val.lower()]
                    elif op == "set_tagged_value":
                        if isinstance(item.get("tagged_values"), dict):
                            node.tagged_values.update(item["tagged_values"])
                        elif item.get("key"):
                            node.tagged_values[str(item["key"])] = item.get("value", "")
                live_ops.append(item)
                applied.append(f"{op}({tgt_ref or 'diagram'})")
                continue

            has_structural_ops = True
            if op == "undo":
                restored_label = state.undo()
                if restored_label is None:
                    raise _MCPToolError("No previous snapshot available to undo.")
                applied.append(f"undo ({restored_label})")
                touched.clear()
            elif op == "clear":
                state.clear(name=str(item.get("project_name", "ProjectModel")))
                applied.append("cleared project")
            elif op == "add_attribute":
                cls_ref = str(item.get("class", "")).strip()
                cls = state.find_class(cls_ref)
                if not cls:
                    warnings.append(f"Class '{cls_ref}' not found.")
                    continue
                a = parse_class_attribute(item.get("attribute", item))
                aname = (a.get("name") or "").strip()
                if not aname:
                    continue
                if any(ex.name == aname for ex in cls.attributes):
                    warnings.append(f"Attribute '{cls.name}.{aname}' already exists.")
                    continue
                vis = _norm_vis(a.get("visibility", "public"))
                if cls.element_type == "Interface" and vis == "private":
                    vis = "public"
                    warnings.append(f"Interface '{cls.name}.{aname}': forced visibility to public.")
                cls.attributes.append(
                    AttributeModel(
                        name=aname,
                        type=str(a.get("type", "string")).strip(),
                        visibility=vis,
                        multiplicity=str(a.get("multiplicity", "")).strip(),
                    )
                )
                applied.append(f"+attr {cls.name}.{aname}")
                touched.add("ClassDiagram")
            elif op == "add_method":
                cls_ref = str(item.get("class", "")).strip()
                cls = state.find_class(cls_ref)
                if not cls:
                    warnings.append(f"Class '{cls_ref}' not found.")
                    continue
                m = parse_class_method(item.get("method", item))
                mname = (m.get("name") or "").strip()
                if not mname:
                    continue
                if any(ex.name == mname for ex in cls.methods):
                    warnings.append(f"Method '{cls.name}.{mname}()' already exists.")
                    continue
                params = [MethodParam(name=p["name"], type=p.get("type", "string")) for p in m.get("params", []) if isinstance(p, dict) and p.get("name")]
                cls.methods.append(MethodModel(name=mname, return_type=str(m.get("return_type", "void")).strip(), params=params))
                applied.append(f"+method {cls.name}.{mname}()")
                touched.add("ClassDiagram")
            elif op == "add_column":
                ent_ref = str(item.get("entity", item.get("table", ""))).strip()
                ent = state.find_entity(ent_ref)
                if not ent:
                    warnings.append(f"Entity '{ent_ref}' not found.")
                    continue
                c = parse_er_column(item.get("column", item))
                cname = (c.get("name") or "").strip()
                if not cname:
                    continue
                if any(ex.name == cname for ex in ent.columns):
                    warnings.append(f"Column '{ent.name}.{cname}' already exists.")
                    continue
                is_pk = bool(c.get("is_pk", c.get("is_primary_key", False)))
                if is_pk and any(ex.is_pk for ex in ent.columns):
                    warnings.append(f"Entity '{ent.name}': ignored duplicate PK flag on '{cname}'.")
                    is_pk = False
                is_fk = bool(c.get("is_fk", c.get("is_foreign_key", False)))
                if not is_pk and not is_fk and _looks_like_fk_column(cname):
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
                    )
                )
                applied.append(f"+col {ent.name}.{cname}")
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
                elif diag == "SequenceDiagram":
                    _populate_sequence({"messages": [rel_val]}, warnings)
                applied.append(f"+rel ({diag})")
                touched.add(diag)
            elif op == "add_note":
                if item.get("text"):
                    state.add_note(text=str(item["text"]), target=item.get("target") or item.get("attached_to"))
                    applied.append("+note")
            elif op == "set_doc":
                ref = str(item.get("element", "")).strip()
                node = state.update_element_description(ref, str(item.get("documentation", "")))
                if node:
                    applied.append(f"doc {getattr(node, 'name', '')}")
                else:
                    warnings.append(f"Element '{ref}' not found.")
            elif op == "remove":
                ref = str(item.get("element", "")).strip()
                node, rem_touched = state.remove_element(ref)
                if node:
                    touched.update(rem_touched)
                    applied.append(f"-removed {getattr(node, 'name', ref)}")
                else:
                    warnings.append(f"Element '{ref}' not found.")
            else:
                warnings.append(f"Unknown patch op '{op}'.")

        if applied and has_structural_ops:
            arch_graph.sync_from_state(state, action_note=f"patch ({len(applied)} ops)")
        res_lines = [f"Applied {len(applied)} patch op(s): {', '.join(applied)}"]
        if warnings:
            res_lines.append("Warnings: " + "; ".join(warnings))
        if sync and applied:
            bridge = None
            last_diag = diagram_name
            if has_structural_ops and _state_has_elements():
                sync_msg, bridge, last_diag = _sync_or_export(
                    list(touched) if touched else None,
                    layout=layout,
                    connector_style=eff_conn,
                    preserve_layout=preserve_layout,
                )
                res_lines.append(sync_msg)
            if live_ops:
                p_res = patch_vp_live(live_ops, diagram_name=diagram_name or last_diag or None)
                if p_res and p_res.get("success"):
                    last_diag = str(p_res.get("diagram") or last_diag or "")
                    res_lines.append(f"Live Patch (in-place on '{last_diag}'): {', '.join(p_res.get('applied') or [])}")
                    if p_res.get("warnings"):
                        res_lines.append("VP Patch Notes: " + "; ".join(str(w) for w in p_res["warnings"][:8]))
                    if bridge is None:
                        bridge = check_vp_bridge()
                elif p_res is not None:
                    res_lines.append(f"Live Patch error: {p_res.get('error', 'unknown')}")
                elif not has_structural_ops:
                    res_lines.append(f"Visual Paradigm bridge offline ({get_vp_bridge_url()}); in-memory metadata updated where matched.")
            return _maybe_attach_vision("\n".join(res_lines), bridge, diagram_name=last_diag)
        return "\n".join(res_lines)
    except _MCPToolError:
        if snap_taken:
            state.undo()
        raise
    except Exception as e:
        if snap_taken:
            state.undo()
        raise _MCPToolError(str(e)) from e


def layout_diagram(
    diagram_name: Annotated[
        str,
        Field(description="Exact title of an open Visual Paradigm diagram to re-layout; empty targets the active diagram."),
    ] = "",
    layout: Annotated[
        Literal["auto", "hierarchical", "orthogonal", "tree", "organic", "route_only"],
        Field(description="Visual Paradigm layout algorithm; 'route_only' reroutes connectors without moving shapes."),
    ] = "auto",
    connector_style: Annotated[
        Literal["rectilinear", "straight", "curved"],
        Field(description="Connector routing style applied to all connectors on the diagram."),
    ] = "rectilinear",
) -> str:
    """Re-layout shapes and reroute connectors on an open Visual Paradigm diagram without altering its model elements.

    Use to fix overlapping shapes or tangled connectors flagged by Geometry Audit; do not use to add or edit model elements (use `patch_diagram` or `build_diagram`).
    Prerequisite: requires Visual Paradigm Live Sync on 127.0.0.1:19842. Side effects: updates visual bounds and connector routing in the open diagram.
    Returns the laid-out diagram title and updated Geometry Audit (overlaps, out_of_parent, bounds).
    """
    res = layout_in_visual_paradigm(diagram_name=diagram_name or None, layout=layout, connector_style=connector_style)
    if not res:
        raise _MCPToolError(f"Visual Paradigm Live Sync server is not reachable at {get_vp_bridge_url()}.")
    if res.get("success"):
        aud = res.get("audit") or {}
        aud_str = f" | audit: overlaps={aud.get('overlaps', 0)}, out_of_parent={aud.get('out_of_parent', 0)}, bounds={aud.get('bounds', '')}" if aud else ""
        return f"OK: Laid out '{res.get('diagram', 'active diagram')}' (layout={layout}, connectors={connector_style}){aud_str}"
    raise _MCPToolError(res.get("error", "Layout failed"))


def inspect_project(
    source: Annotated[
        Literal["auto", "memory", "vp"],
        Field(description="'vp' reads open diagrams from Visual Paradigm (127.0.0.1:19842); 'memory' reads in-memory state; 'auto' inspects both."),
    ] = "auto",
    diagram_name: Annotated[
        str,
        Field(description="Optional diagram title filter; providing a name automatically enables detailed shape and connector output."),
    ] = "",
    detailed: Annotated[
        bool,
        Field(description="When true, includes columns (types, PK/FK/UQ), attributes, methods, parent containers, and connectors (capped at 40 shapes and 35 connectors per diagram)."),
    ] = False,
) -> str:
    """Inspect elements, relations, and geometry audits from the in-memory model and/or live open Visual Paradigm diagrams.

    Use before generating code from VP diagrams (`detailed=true`) or auditing layout issues; use `project_memory` instead to search cross-session history, decisions, or task checklists.
    Read-only inspection with no side effects; requires Visual Paradigm Live Sync on 127.0.0.1:19842 when reading live VP diagrams.
    Returns a compact summary or detailed schema dump with per-diagram overlap and containment audit counts.
    """
    lines: list[str] = []
    src = (source or "auto").strip().lower()
    show_deep = detailed or bool(diagram_name.strip())

    if src in ("auto", "memory"):
        lines.append(
            f"[Memory] Project='{state.name}' | "
            f"Classes={len(state.classes)} (Pkgs={len(state.packages)}, Rels={len(state.class_relations)}) | "
            f"ERD={len(state.entities)} (FKs={len(state.er_relations)}) | "
            f"UC={len(state.actors)}/{len(state.use_cases)} | "
            f"States={len(state.states)} | Activity={len(state.activity_nodes)} | Deploy={len(state.deployment_nodes)} | Comp={len(state.components)}"
        )
        if state.classes:
            lines.append("  Classes: " + ", ".join(c.name for c in state.classes.values()))
        if state.entities:
            lines.append("  Tables: " + ", ".join(f"{e.name}({len(e.columns)})" for e in state.entities.values()))

    if src in ("auto", "vp"):
        vp_data = inspect_vp_project(diagram_name=diagram_name or None, include_styles=show_deep)
        if vp_data and vp_data.get("success"):
            lines.append(f"[VP Live] Project='{vp_data.get('project')}' ({len(vp_data.get('diagrams', []))} diagrams):")
            for d in vp_data.get("diagrams", []):
                aud = d.get("audit") or {}
                aud_tag = f" | overlaps={aud.get('overlaps', 0)} out_of_parent={aud.get('out_of_parent', 0)}" if aud else ""
                lines.append(f"  - {d['name']} [{d['type']}]: {d['shape_count']} shapes, {d['connector_count']} conns{aud_tag}")
                if show_deep:
                    for s in d.get("shapes", [])[:40]:
                        sname = s.get("name", "")
                        stype = s.get("type", "")
                        par = f" @{s['parent']}" if s.get("parent") else ""
                        meta_bits: list[str] = []
                        if s.get("stereotypes"):
                            meta_bits.append("<<" + ",".join(s["stereotypes"]) + ">>")
                        if s.get("tagged_values"):
                            tvs = ", ".join(f"{k}={v}" for k, v in list(s["tagged_values"].items())[:4])
                            meta_bits.append("{" + tvs + "}")
                        if s.get("style"):
                            st_obj = s["style"]
                            st_parts: list[str] = []
                            if st_obj.get("fill"):
                                st_parts.append(f"fill={st_obj['fill']}")
                            elif st_obj.get("fill_gradient"):
                                g = st_obj["fill_gradient"]
                                st_parts.append(f"grad={g.get('color1','')}->{g.get('color2','')}")
                            if isinstance(st_obj.get("line"), dict) and st_obj["line"].get("color"):
                                st_parts.append(f"line={st_obj['line']['color']}")
                            if st_parts:
                                meta_bits.append("[" + " ".join(st_parts) + "]")
                        meta_str = (" " + " ".join(meta_bits)) if meta_bits else ""
                        if s.get("columns"):
                            cols = ", ".join(
                                f"{c['name']}:{c.get('type','')}"
                                + (" PK" if c.get("is_pk") else "")
                                + (" FK" if c.get("is_fk") else "")
                                + (" UQ" if c.get("is_unique") else "")
                                for c in s["columns"]
                            )
                            lines.append(f"      [{stype}] {sname}{par}{meta_str} ({cols})")
                        elif s.get("attributes") or s.get("methods"):
                            mems = [f"{a['name']}:{a.get('type','')}" for a in s.get("attributes", [])] + [
                                f"{m['name']}():{m.get('return_type','void')}" for m in s.get("methods", [])
                            ]
                            lines.append(f"      [{stype}] {sname}{par}{meta_str} ({', '.join(mems[:12])})")
                        elif sname:
                            lines.append(f"      [{stype}] {sname}{par}{meta_str}")
                    for c in d.get("connectors", [])[:35]:
                        lbl = f" : {c['name']}" if c.get("name") else ""
                        lines.append(f"      -- {c.get('from','')} -[{c.get('type','')}]-> {c.get('to','')}{lbl}")
                else:
                    shape_names = [s["name"] for s in d.get("shapes", []) if s.get("name")]
                    preview = ", ".join(shape_names[:15]) + ("..." if len(shape_names) > 15 else "")
                    if preview:
                        lines.append(f"      ({preview})")
        elif src == "vp":
            raise _MCPToolError(f"Visual Paradigm Live Sync is not reachable at {get_vp_bridge_url()}.")

    return "\n".join(lines) if lines else "Project is empty."


def export_diagram(
    format: Annotated[
        Literal["live", "xmi", "png"],
        Field(description="'live' renders populated diagrams natively into VP; 'xmi' writes standalone XMI 2.1; 'png' captures an open VP diagram as an image."),
    ] = "live",
    diagram_name: Annotated[
        str,
        Field(description="Target VP diagram title when format='png'; empty exports the active diagram."),
    ] = "",
    filepath: Annotated[
        str,
        Field(description="Optional output file path for format='xmi' or format='png'; defaults to a file in the current working directory."),
    ] = "",
    layout: Annotated[
        Literal["auto", "hierarchical", "orthogonal", "tree", "organic", "route_only"],
        Field(description="Layout mode applied when format='live'."),
    ] = "auto",
    connector_style: Annotated[
        Literal["rectilinear", "straight", "curved"],
        Field(description="Connector routing style applied when format='live'."),
    ] = "rectilinear",
    return_image: Annotated[
        Optional[bool],
        Field(description="When format='png': true returns the PNG image directly to the model (resized to <=1024px), false returns file path only, null/omitted follows VP's AI Vision toolbar toggle (default off)."),
    ] = None,
) -> Any:
    """Sync the current model to Visual Paradigm (`live`), write a standalone XMI 2.1 file (`xmi`), or export an open VP diagram to a PNG image (`png`).

    Use when you need a standalone file artifact, explicit re-sync, or a visual PNG inspection (`format='png'`); prefer `build_diagram` for initial creation (which already syncs automatically).
    Side effects: writes a local `.xmi` or `.png` file, or renders into an open Visual Paradigm project (`live` and `png` require VP Live Sync on 127.0.0.1:19842).
    Returns the exported file path, Live Sync / Geometry Audit result, and the PNG image content when `return_image=true` (or VP's AI Vision toggle is enabled).
    """
    try:
        fmt = (format or "live").strip().lower()
        if fmt == "live":
            sync_msg, bridge, last_diag = _sync_or_export(None, layout=layout, connector_style=connector_style)
            return _maybe_attach_vision(sync_msg, bridge, diagram_name=last_diag or diagram_name)
        if fmt == "xmi":
            out_path = filepath.strip() if filepath else f"{_safe_filename(state.name, 'ProjectModel')}.xmi"
            if not out_path.lower().endswith(".xmi"):
                out_path += ".xmi"
            abs_path = XMIBuilder(state).export(out_path)
            return f"Exported XMI 2.1: {abs_path}"
        if fmt == "png":
            safe_base = f"{_safe_filename(state.name, 'ProjectModel')}_{_safe_filename(diagram_name or 'diagram', 'diagram')}.png"
            target = os.path.abspath(filepath.strip()) if filepath and filepath.strip() else os.path.abspath(safe_base)
            if not target.lower().endswith(".png"):
                target += ".png"
            res = export_vp_image(diagram_name=diagram_name or None, output_path=target)
            if not res:
                raise _MCPToolError(f"Visual Paradigm Live Sync plugin is not running at {get_vp_bridge_url()}.")
            if res.get("success"):
                img_path = str(res.get("image_path") or target)
                msg = f"Exported PNG '{res.get('diagram')}': {img_path}"
                if return_image is None:
                    bridge = check_vp_bridge()
                    want_img = bool(bridge and bridge.get("vision_enabled"))
                else:
                    want_img = bool(return_image)
                if want_img and os.path.exists(img_path):
                    return _wrap_with_vision_image(msg, img_path)
                return msg
            raise _MCPToolError(res.get("error", "PNG export failed"))
        raise _MCPToolError(f"Unknown format '{format}'. Use 'live', 'xmi', or 'png'.")
    except _MCPToolError:
        raise
    except Exception as e:
        raise _MCPToolError(str(e)) from e


def get_blueprint(
    diagram_type: Annotated[
        Literal[
            "class", "erd", "use_case", "state", "activity", "deployment", "component", "sequence",
            "object", "package", "composite_structure", "communication", "interaction_overview",
            "timing", "profile", "dfd",
        ],
        Field(description="Diagram type to fetch a canonical reference JSON specification for (all 14 UML 2.5 + ERD + DFD)."),
    ],
    domain: Annotated[
        str,
        Field(description="Example domain theme used for sample entity names (default 'enterprise')."),
    ] = "enterprise",
) -> str:
    """Return a canonical example JSON specification for any of the 16 supported UML 2.5, ERD, and DFD diagram types.

    Use when you need a complete reference payload for `build_diagram`; read the `vp://dsl-guide` resource instead for compact 1-line syntax shorthands.
    Read-only in-memory lookup with no side effects or Visual Paradigm dependency. Returns formatted JSON ready to adapt for `build_diagram`.
    """
    try:
        bp = _get_blueprint_dict(diagram_type, domain=domain)
        return json.dumps(bp, ensure_ascii=False, indent=2)
    except Exception as e:
        raise _MCPToolError(str(e)) from e


def scan_codebase(
    path: Annotated[
        str,
        Field(description="Local directory or source file path to parse (Python, C#, TypeScript/JS, Prisma, or SQL DDL)."),
    ],
    diagram_type: Annotated[
        Literal["class", "erd", "component"],
        Field(description="Architecture diagram type to extract from the codebase."),
    ] = "class",
    diagram_name: Annotated[
        str,
        Field(description="Optional custom diagram title in Visual Paradigm."),
    ] = "",
    mode: Annotated[
        Literal["append", "replace"],
        Field(description="'append' merges into the current model; 'replace' clears in-memory state first."),
    ] = "append",
    max_files: Annotated[
        int,
        Field(ge=1, le=500, description="Maximum number of source files to scan (1-500, default 60)."),
    ] = 60,
) -> Any:
    """Reverse-engineer a local codebase folder or file (Python, C#, TypeScript/JS, Prisma, SQL) into a Class, ERD, or Component diagram in Visual Paradigm with near-zero LLM tokens.

    Use instead of reading source files into context before `build_diagram`; for Word/Markdown specifications use `read_requirements` instead.
    Side effects: reads local source files, updates in-memory state (`mode='replace'` clears prior state), updates `.vp-mcp/architecture_graph.json`, and renders into Visual Paradigm via 127.0.0.1:19842 (or writes `.xmi` if offline).
    Returns file scan statistics, Live Sync status, and automatic Geometry Audit.
    """
    try:
        spec, stats = scan_codebase_to_spec(path, diagram_type=diagram_type, max_files=max_files)
        dname = diagram_name or f"{spec.get('project_name', 'Codebase')} ({diagram_type.upper()})"
        res = build_diagram(diagram_type=diagram_type, spec=spec, mode=mode, diagram_name=dname)
        header = f"Scanned '{path}' {stats}\n"
        if isinstance(res, list) and res:
            from mcp.types import TextContent

            first = res[0]
            if isinstance(first, TextContent):
                return [TextContent(type="text", text=header + first.text), *res[1:]]
        return header + str(res)
    except _MCPToolError:
        raise
    except Exception as e:
        raise _MCPToolError(str(e)) from e


def project_memory(
    action: Annotated[
        Literal["summary", "query", "impact", "remember", "tasks", "timeline", "set_style", "learn_style", "sync_vp", "clear"],
        Field(description="Operation: read ('summary','query','impact','timeline'), write ('remember','tasks','set_style'), VP sync ('learn_style','sync_vp'), or reset ('clear')."),
    ] = "summary",
    target: Annotated[
        str,
        Field(description="Search text for 'query', entity name for 'impact'/'timeline', status filter for 'tasks', diagram filter for 'learn_style'/'sync_vp', or plain note for 'remember'."),
    ] = "",
    data: Annotated[
        Optional[dict[str, Any]],
        Field(description="Structured payload for 'set_style' ({'language','db_dialect','add_rule'}), 'remember' ({'content','category','entity','supersede'}), or 'tasks' ({'add'/'pending'/'done'/'skipped': [...]})."),
    ] = None,
    scope: Annotated[
        Literal["global", "project"],
        Field(description="Where to persist style updates for 'set_style'/'learn_style'/'remember': 'global' (~/.vp-mcp/style_profile.json) or 'project' (.vp-mcp/style_profile.json)."),
    ] = "global",
) -> str:
    """Query or update the persistent JSON Architecture Knowledge Graph, episodic work log, task checklist, and user style profile.

    Use `summary` at session start to load conventions and done/pending tasks, `query`/`impact`/`timeline` for cross-diagram lookup and history, `remember`/`tasks` to save decisions and progress, and `sync_vp`/`learn_style` to ingest manual VP edits; use `inspect_project` for live shape details.
    Side effects: read-only for `summary`/`query`/`impact`/`timeline`; writes to `.vp-mcp/architecture_graph.json` or `style_profile.json` for mutating actions (`clear` wipes the project graph; `learn_style`/`sync_vp` require VP Live Sync on 127.0.0.1:19842).
    Returns a compact text report tailored to the selected action.
    """
    try:
        return _run_project_memory(action=action, target=target, data=data, scope=scope)
    except _MCPToolError:
        raise
    except Exception as e:
        raise _MCPToolError(str(e)) from e


def _run_project_memory(
    action: str,
    target: str,
    data: Optional[dict[str, Any]],
    scope: str,
) -> str:
    act = (action or "summary").strip().lower()
    if act == "summary":
        return style_memory.to_compact_text() + "\n\n" + arch_graph.to_compact_summary()
    if act == "query":
        res = arch_graph.search(target)
        lines: list[str] = []
        if res["nodes"]:
            lines.append(f"Nodes ({len(res['nodes'])}):")
            for n in res["nodes"][:12]:
                mems = ", ".join(n.get("members", [])[:6])
                lines.append(f"  - [{n['kind']}] {n['name']} (diagrams={n['diagrams']})" + (f" :: {mems}" if mems else ""))
        if res["neighbors"]:
            lines.append("Relations:")
            for nb in res["neighbors"][:10]:
                lines.append(f"  - {nb}")
        if res["observations"]:
            lines.append("Notes/Decisions:")
            for o in res["observations"][:6]:
                lines.append(f"  - ({o['category']}) {o['content']}")
        if res["tasks"]:
            lines.append("Tasks:")
            for t in res["tasks"][:6]:
                lines.append(f"  - [{t['status']}] {t['title']}")
        if res["episodes"]:
            lines.append("History:")
            for ep in res["episodes"][:5]:
                lines.append(f"  - [{ep['created_at']}] {ep['kind']}: {ep['summary']}")
        return "\n".join(lines) if lines else f"No memory matches for '{target}'."
    if act == "impact":
        res = arch_graph.impact_analysis(target)
        if not res["matched"]:
            return f"Entity '{target}' not found in Architecture Graph."
        return (
            f"Impact for {res['matched']}: {len(res['impacted_nodes'])} node(s) across {len(res['impacted_diagrams'])} diagram(s)\n"
            f"  Diagrams: {', '.join(res['impacted_diagrams'])}\n"
            f"  Nodes: {', '.join(res['impacted_nodes'][:25])}"
        )
    if act == "remember":
        payload = data if isinstance(data, dict) else {}
        content = str(payload.get("content") or target or "").strip()
        if not content:
            raise _MCPToolError("Pass observation text in 'target' or data={'content': '...', 'category': 'decision|correction|fact', 'entity': '...'}.")
        category = str(payload.get("category", "decision")).strip().lower()
        entity = str(payload.get("entity") or (target if payload.get("content") else "")).strip()
        supersede = bool(payload.get("supersede", False))
        res = arch_graph.add_observation(
            content=content,
            category=category,
            entity=entity,
            source=str(payload.get("source", "agent")),
            supersede_previous=supersede,
        )
        if category in ("correction", "style") and payload.get("save_as_rule", True):
            style_memory.update({"add_rule": content}, scope=scope)
        extra = f" (superseded {res['superseded']})" if res["superseded"] else ""
        return f"Saved {res['category']} #{res['id']}{extra}: {content}"
    if act == "tasks":
        if isinstance(data, dict):
            updated: list[str] = []
            for st_key in ("pending", "in_progress", "done", "skipped"):
                items = data.get(st_key)
                if isinstance(items, str):
                    items = [items]
                for item in items or []:
                    if isinstance(item, dict) and item.get("title"):
                        t = arch_graph.upsert_task(
                            item["title"],
                            status=st_key,
                            diagram_type=str(item.get("diagram_type", "")),
                            notes=str(item.get("notes", "")),
                        )
                    else:
                        t = arch_graph.upsert_task(str(item), status=st_key)
                    updated.append(f"[{t['status']}] {t['title']}")
            for item in data.get("add", []) or []:
                if isinstance(item, dict) and item.get("title"):
                    t = arch_graph.upsert_task(
                        item["title"],
                        status=str(item.get("status", "pending")),
                        diagram_type=str(item.get("diagram_type", "")),
                        notes=str(item.get("notes", "")),
                    )
                else:
                    t = arch_graph.upsert_task(str(item), status="pending")
                updated.append(f"[{t['status']}] {t['title']}")
            if data.get("title"):
                t = arch_graph.upsert_task(
                    str(data["title"]),
                    status=str(data.get("status", "pending")),
                    diagram_type=str(data.get("diagram_type", "")),
                    notes=str(data.get("notes", "")),
                )
                updated.append(f"[{t['status']}] {t['title']}")
            if updated:
                return "Updated tasks:\n" + "\n".join(f"  - {u}" for u in updated)
        items = arch_graph.list_tasks(status=target)
        if not items:
            return "No tasks tracked yet."
        return "Tasks:\n" + "\n".join(
            f"  - [{t['status']}] {t['title']}" + (f" ({t['diagram_type']})" if t["diagram_type"] else "")
            for t in items
        )
    if act == "timeline":
        return "\n".join(arch_graph.timeline(entity_name=target))
    if act == "set_style":
        if not isinstance(data, dict):
            raise _MCPToolError("Pass 'data' dict (e.g. {'language':'ru','db_dialect':'postgresql','add_rule':'...'}).")
        style_memory.update(data, scope=scope)
        return "Saved Style Profile:\n" + style_memory.to_compact_text()
    if act == "learn_style":
        vp_data = inspect_vp_project(diagram_name=target or None)
        if not vp_data or not vp_data.get("success"):
            raise _MCPToolError(f"Visual Paradigm Live Sync is not reachable at {get_vp_bridge_url()}.")
        _, findings = style_memory.learn_from_vp_project(vp_data, scope=scope)
        return "Learned style from Visual Paradigm (" + ", ".join(findings) + "):\n" + style_memory.to_compact_text()
    if act == "sync_vp":
        vp_data = inspect_vp_project(diagram_name=target or None)
        if not vp_data or not vp_data.get("success"):
            raise _MCPToolError(f"Visual Paradigm Live Sync is not reachable at {get_vp_bridge_url()}.")
        stats = arch_graph.sync_from_vp_project(vp_data)
        drift_lines = stats.get("drift") or []
        drift_msg = ("\nDetected manual VP edits:\n  " + "\n  ".join(drift_lines[:12])) if drift_lines else ""
        return (
            f"Synced VP diagrams into Architecture Graph (nodes={stats['nodes']}, edges={stats['edges']}, cross_links={stats['cross_links']})"
            f"{drift_msg}\n\n{arch_graph.to_compact_summary()}"
        )
    if act == "clear":
        arch_graph.clear()
        return "Cleared project Architecture Knowledge Graph."
    raise _MCPToolError(
        f"Unknown action '{action}'. Use summary, query, impact, remember, tasks, timeline, "
        "set_style, learn_style, sync_vp, or clear."
    )


def vp_catalog(
    scope: Annotated[
        Literal["summary", "diagrams", "elements", "shapes", "inspect_type"],
        Field(description="Catalog lookup mode: 'summary' (counts by category), 'diagrams' (all 89 VP diagram types), 'elements' (1,318 factory model types), 'shapes' (UI shape constants), or 'inspect_type' (exact setters, child creators, constants, and UI properties for one VP type)."),
    ] = "summary",
    query: Annotated[
        str,
        Field(description="Substring filter for 'diagrams'/'elements'/'shapes', or exact/partial VP type name for 'inspect_type' (e.g. 'DBTable', 'DBTrigger', 'Class', 'State2', 'TimingFrame')."),
    ] = "",
    limit: Annotated[
        int,
        Field(ge=1, le=200, description="Maximum number of catalog entries returned for list scopes (1-200, default 40)."),
    ] = 40,
) -> str:
    """Query Visual Paradigm's live OpenAPI SDK catalog to discover exact diagram types, model element types, shape constants, and native property setters.

    Use before creating advanced or uncommon Visual Paradigm objects via `raw_elements`/`raw_connectors`, `vp_properties`, or `patch_diagram(op='add_element'|'set_property')`; read `vp://styling-guide` for 1-to-1 formatting keys.
    Read-only introspection with no side effects; requires Visual Paradigm Live Sync on 127.0.0.1:19842.
    Returns compact JSON listing matching VP OpenAPI types or exact property/setter signatures for `inspect_type`.
    """
    res = query_vp_catalog(scope=scope, query=query, limit=limit)
    if not res:
        raise _MCPToolError(
            f"Visual Paradigm Live Sync is not reachable at {get_vp_bridge_url()}. "
            "Open Visual Paradigm and click MCP -> Connect to query its live OpenAPI catalog."
        )
    if not res.get("success"):
        raise _MCPToolError(str(res.get("error", "Catalog query failed.")))
    return json.dumps(res, ensure_ascii=False, indent=2)


def _make_annotations(
    title: str,
    *,
    read_only: bool = False,
    destructive: bool = False,
    idempotent: bool = False,
    open_world: bool = False,
) -> Any:
    try:
        from mcp.types import ToolAnnotations
        return ToolAnnotations.model_validate({
            "title": title,
            "readOnlyHint": read_only,
            "destructiveHint": destructive,
            "idempotentHint": idempotent,
            "openWorldHint": open_world,
        })
    except Exception:
        return None


def register_all_tools(mcp: Any) -> None:
    """Register the 10 focused MCP tools, 5 MCP Resources, and 4 MCP Prompts."""
    tool_specs = (
        (read_requirements, _make_annotations("Read Requirements Document", read_only=True, idempotent=True)),
        (build_diagram, _make_annotations("Build UML, ER, or Universal VP Diagram", destructive=True)),
        (patch_diagram, _make_annotations("Patch Diagram Model or Live Style", destructive=True)),
        (layout_diagram, _make_annotations("Auto-Layout VP Diagram", idempotent=True)),
        (inspect_project, _make_annotations("Inspect Project and VP Diagrams", read_only=True, idempotent=True)),
        (export_diagram, _make_annotations("Export or Sync Diagram", idempotent=True)),
        (get_blueprint, _make_annotations("Get Diagram Spec Blueprint", read_only=True, idempotent=True)),
        (scan_codebase, _make_annotations("Scan Codebase to Diagram", destructive=True)),
        (project_memory, _make_annotations("Manage Project Graph & Style Memory", destructive=True)),
        (vp_catalog, _make_annotations("Inspect Visual Paradigm OpenAPI Catalog", read_only=True, idempotent=True)),
    )
    for fn, ann in tool_specs:
        try:
            mcp.tool(annotations=ann)(fn)
        except TypeError:
            mcp.tool()(fn)

    # Register MCP Resources (zero-overhead on-demand reference context)
    if hasattr(mcp, "resource"):
        @mcp.resource("vp://dsl-guide")
        def resource_dsl_guide() -> str:
            """Compact 1-line DSL syntax reference for all UML and ERD diagram types."""
            return DSL_GUIDE_TEXT

        @mcp.resource("vp://styling-guide")
        def resource_styling_guide() -> str:
            """Reference for 1-to-1 Visual Paradigm colors, gradients, fonts, compartments, stereotypes, tagged values, and raw VP elements."""
            return STYLING_GUIDE_TEXT

        @mcp.resource("vp://style-profile")
        def resource_style_profile() -> str:
            """Saved user diagramming conventions (language, SQL dialect, connector style, rules)."""
            return style_memory.to_compact_text()

        @mcp.resource("vp://architecture-graph")
        def resource_architecture_graph() -> str:
            """Persistent cross-diagram project entity and relationship graph."""
            return arch_graph.to_compact_summary()

        @mcp.resource("vp://work-log")
        def resource_work_log() -> str:
            """Done/pending diagram tasks and recent architectural timeline."""
            return arch_graph.to_work_log()

    # Register MCP Prompts (reusable workflow templates)
    if hasattr(mcp, "prompt"):
        @mcp.prompt()
        def spec_to_architecture(filepath: str) -> str:
            """Convert a requirements document (.docx/.md/.txt) into a coordinated UML & ERD suite in Visual Paradigm."""
            return (
                f"1. Call read_requirements('{filepath}') and project_memory(action='summary') to load saved user style conventions.\n"
                "2. Propose a concise architectural plan covering ERD, Class, Use Case, Component, and Deployment diagrams.\n"
                "3. After confirmation, build each diagram via build_diagram(...) using compact 1-line DSL (see vp://dsl-guide) "
                "keeping entity names consistent across the Architecture Knowledge Graph."
            )

        @mcp.prompt()
        def code_to_diagrams(path: str) -> str:
            """Reverse-engineer a local repository into Class, ERD, and Component diagrams with near-zero tokens."""
            return (
                f"Run scan_codebase(path='{path}', diagram_type='class'), "
                f"scan_codebase(path='{path}', diagram_type='erd'), and "
                f"scan_codebase(path='{path}', diagram_type='component'), then summarize the Architecture Knowledge Graph."
            )

        @mcp.prompt()
        def vp_to_code(diagram_name: str = "", target_stack: str = "PostgreSQL + Python Pydantic") -> str:
            """Read an open Visual Paradigm diagram deeply and generate production code or SQL migrations."""
            return (
                f"Call inspect_project(source='vp', diagram_name='{diagram_name}', detailed=True) to read exact tables/classes, "
                f"columns, types, PK/FK constraints, and relations, then generate clean {target_stack} code matching the diagram."
            )

        @mcp.prompt()
        def audit_diagram(diagram_name: str = "") -> str:
            """Audit an open Visual Paradigm diagram for overlaps, escaped containers, and architectural drift."""
            return (
                f"Call inspect_project(source='vp', diagram_name='{diagram_name}', detailed=True) and project_memory(action='summary'). "
                "Report any geometry overlaps, out-of-parent shapes, or naming mismatches across diagrams, and fix them via layout_diagram or patch_diagram."
            )
