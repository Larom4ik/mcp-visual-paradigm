"""Native Visual Paradigm OpenAPI JSON payload builder and Live Sync HTTP client.

Converts ProjectState directly into compact JSON payloads consumed by the
Java plugin's POST /render endpoint, bypassing XMI import completely in Live Sync mode.
"""

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Optional

from core.linter import ArchitectureLinter
from core.sanitizer import (
    sanitize_activity_flow,
    sanitize_class_relation,
    sanitize_deployment_relation,
    sanitize_use_case_relation,
)
from core.state import ProjectState
from exporters.layout_engine import (
    ActivityFlowLayout,
    CommunicationLayout,
    ComponentArchitectureLayout,
    CompositeStructureLayout,
    DeploymentTopologyLayout,
    DFDLayeredLayout,
    ERDClusterLayout,
    HierarchicalClassLayout,
    InteractionOverviewLayout,
    NodePlacement,
    ObjectDiagramLayout,
    PackageDiagramLayout,
    ProfileDiagramLayout,
    StateMachineFlowLayout,
    UseCaseTierLayout,
)
from exporters.xmi_builder import XMIBuilder

DEFAULT_VP_PORT = 19842


def get_vp_bridge_url() -> str:
    host = (os.environ.get("VP_MCP_HOST") or "127.0.0.1").strip() or "127.0.0.1"
    raw_port = (os.environ.get("VP_MCP_PORT") or "").strip()
    port = DEFAULT_VP_PORT
    if raw_port:
        try:
            parsed = int(raw_port)
            if 1 <= parsed <= 65535:
                port = parsed
        except ValueError:
            pass
    return f"http://{host}:{port}"


VP_BRIDGE_URL = get_vp_bridge_url()


def _bounds_dict(p: Optional[NodePlacement]) -> dict[str, int]:
    if not p:
        return {}
    return {"x": int(p.x), "y": int(p.y), "w": int(p.width), "h": int(p.height)}


def _node_meta(node: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if getattr(node, "style", None):
        out["style"] = node.style
    if getattr(node, "stereotypes", None):
        out["stereotypes"] = list(node.stereotypes)
    if getattr(node, "tagged_values", None):
        out["tagged_values"] = dict(node.tagged_values)
    if getattr(node, "vp_properties", None):
        out["vp_properties"] = dict(node.vp_properties)
    return out


def _attach_diagram_extras(diag_dict: dict[str, Any], state: ProjectState, dtype: str) -> dict[str, Any]:
    if state.diagram_styles.get(dtype):
        diag_dict["diagram_style"] = state.diagram_styles[dtype]
    if state.element_styles.get(dtype):
        diag_dict["element_styles"] = state.element_styles[dtype]
    if state.raw_elements.get(dtype):
        diag_dict["raw_elements"] = state.raw_elements[dtype]
    if state.raw_connectors.get(dtype):
        diag_dict["raw_connectors"] = state.raw_connectors[dtype]
    return diag_dict


def _wrap_note_text(text: str, width: int = 34) -> str:
    """Wrap long single-line note text so sticky notes render as compact boxes instead of wide strips."""
    if "\n" in text or len(text) <= width:
        return text
    words = text.split()
    lines: list[str] = []
    curr = ""
    for w in words:
        if curr and len(curr) + 1 + len(w) > width:
            lines.append(curr)
            curr = w
        else:
            curr = f"{curr} {w}".strip()
    if curr:
        lines.append(curr)
    return "\n".join(lines)


def _collect_notes(
    state: ProjectState,
    target_ids: set[str],
    placements: dict[str, NodePlacement],
    include_unattached: bool = False,
) -> list[dict[str, Any]]:
    notes_out: list[dict[str, Any]] = []
    relevant = [
        n for n in state.notes.values()
        if (n.target_id and n.target_id in target_ids) or (include_unattached and not n.target_id)
    ]
    if not relevant:
        return notes_out

    max_x = max((p.x + p.width for p in placements.values()), default=60)
    note_x = max_x + 70
    curr_y = 60

    for note in relevant:
        tgt_p = placements.get(note.target_id) if note.target_id else None
        wrapped = _wrap_note_text(note.text)
        line_count = wrapped.count("\n") + 1
        nh = max(64, min(180, 28 + line_count * 18))
        ny = max(curr_y, tgt_p.y) if tgt_p else curr_y
        curr_y = ny + nh + 24
        notes_out.append({
            "id": note.id,
            "text": wrapped,
            "target_id": note.target_id or "",
            "x": note_x,
            "y": ny,
            "w": 240,
            "h": nh,
        })
    return notes_out


def build_native_render_payload(
    state: ProjectState,
    diagram_types: Optional[list[str]] = None,
    layout: str = "auto",
    connector_style: str = "rectilinear",
    replace: bool = True,
    preserve_layout: bool = True,
) -> dict[str, Any]:
    """Build JSON payload for POST /render covering requested (or all populated) diagrams."""
    ArchitectureLinter(state).lint(auto_fix=True)

    wanted = {d.lower() for d in diagram_types} if diagram_types else None
    diagrams: list[dict[str, Any]] = []
    sql_mapper = XMIBuilder(state)

    # 1. Class Diagram
    if (state.classes or state.packages) and (wanted is None or "classdiagram" in wanted or "class" in wanted):
        placements = HierarchicalClassLayout(start_x=60, start_y=60, gap_x=60, gap_y=100).layout(state)
        pkg_list = []
        for pid, pkg in state.packages.items():
            item: dict[str, Any] = {
                "id": pid,
                "name": pkg.name,
                "parent_id": pkg.parent_package_id or "",
                "description": pkg.description,
            }
            item.update(_bounds_dict(placements.get(pid)))
            item.update(_node_meta(pkg))
            pkg_list.append(item)

        cls_list = []
        for cid, cls in state.classes.items():
            item = {
                "id": cid,
                "name": cls.name,
                "element_type": cls.element_type,
                "is_abstract": cls.is_abstract,
                "is_leaf": getattr(cls, "is_leaf", False),
                "is_active": getattr(cls, "is_active", False),
                "literals": list(getattr(cls, "literals", [])),
                "template_params": list(getattr(cls, "template_params", [])),
                "package_id": cls.package_id or "",
                "description": cls.description,
                "attributes": [
                    {
                        "name": a.name,
                        "type": a.type,
                        "visibility": a.visibility,
                        "multiplicity": a.multiplicity,
                        "is_static": getattr(a, "is_static", False),
                        "is_readonly": getattr(a, "is_readonly", False),
                        "is_derived": getattr(a, "is_derived", False),
                        "default_value": getattr(a, "default_value", ""),
                        "description": a.description,
                    }
                    for a in cls.attributes
                ],
                "methods": [
                    {
                        "name": m.name,
                        "return_type": m.return_type,
                        "visibility": getattr(m, "visibility", "public"),
                        "is_abstract": getattr(m, "is_abstract", False),
                        "is_static": getattr(m, "is_static", False),
                        "description": m.description,
                        "params": [
                            {"name": p.name, "type": p.type, "direction": p.direction}
                            for p in m.params
                        ],
                    }
                    for m in cls.methods
                ],
            }
            item.update(_bounds_dict(placements.get(cid)))
            item.update(_node_meta(cls))
            cls_list.append(item)

        rel_list = []
        for rel in state.class_relations:
            clean_name, s_mult, t_mult = sanitize_class_relation(
                rel.type, rel.name, rel.source_multiplicity, rel.target_multiplicity
            )
            rel_list.append({
                "source_id": rel.source_id,
                "target_id": rel.target_id,
                "type": rel.type,
                "name": clean_name,
                "source_multiplicity": s_mult,
                "target_multiplicity": t_mult,
            })

        diagrams.append({
            "type": "ClassDiagram",
            "name": state.diagram_names.get("ClassDiagram", "Class Diagram"),
            "layout": layout,
            "connector_style": connector_style,
            "replace": replace,
            "packages": pkg_list,
            "classes": cls_list,
            "relations": rel_list,
            "notes": _collect_notes(
                state,
                set(state.classes.keys()) | set(state.packages.keys()),
                placements,
                include_unattached=True,
            ),
        })

    # 2. ER Diagram (Full Conceptual / Logical / Physical ERD)
    if (state.entities or state.db_views or state.db_procedures or state.db_sequences) and (
        wanted is None or "erdiagram" in wanted or "erd" in wanted
    ):
        placements = ERDClusterLayout(start_x=60, start_y=60, gap_x=90, gap_y=110).layout(state)
        ent_list = []
        for eid, ent in state.entities.items():
            cols_out = []
            for col in ent.columns:
                vp_int, vp_name, vp_len = sql_mapper._map_sql_type_to_vp(col.type)
                if col.length:
                    vp_len = col.length
                cols_out.append({
                    "name": col.name,
                    "type": col.type,
                    "vp_type": vp_int,
                    "type_name": vp_name,
                    "length": vp_len,
                    "scale": col.scale or 0,
                    "is_pk": col.is_pk,
                    "is_fk": col.is_fk,
                    "is_nullable": col.is_nullable,
                    "is_unique": col.is_unique,
                    "default_value": getattr(col, "default_value", ""),
                    "check_constraint": getattr(col, "check_constraint", ""),
                    "id_generator": getattr(col, "id_generator", ""),
                    "description": col.description,
                })
            item = {
                "id": eid,
                "name": ent.name,
                "schema_name": getattr(ent, "schema_name", ""),
                "data_model": getattr(ent, "data_model", "physical"),
                "ddl_clauses": getattr(ent, "ddl_clauses", ""),
                "check_constraints": list(getattr(ent, "check_constraints", [])),
                "indexes": [
                    {"name": ix.name, "columns": list(ix.columns), "is_unique": ix.is_unique}
                    for ix in getattr(ent, "indexes", [])
                ],
                "triggers": [
                    {"name": tr.name, "timing": tr.timing, "events": tr.events, "statement": tr.statement}
                    for tr in getattr(ent, "triggers", [])
                ],
                "description": ent.description,
                "columns": cols_out,
            }
            item.update(_bounds_dict(placements.get(eid)))
            item.update(_node_meta(ent))
            ent_list.append(item)

        views_out = []
        for vid, v in state.db_views.items():
            vcols = []
            for vc in v.columns:
                vp_int, vp_name, vp_len = sql_mapper._map_sql_type_to_vp(vc.type)
                vcols.append({"name": vc.name, "type": vc.type, "type_name": vp_name, "length": vc.length or vp_len, "scale": vc.scale or 0})
            vitem = {"id": vid, "name": v.name, "sql": v.sql, "columns": vcols, "description": v.description}
            vitem.update(_bounds_dict(placements.get(vid)))
            vitem.update(_node_meta(v))
            views_out.append(vitem)

        procs_out = []
        for pid, p in state.db_procedures.items():
            pitem = {"id": pid, "name": p.name, "kind": p.kind, "params": list(p.params), "return_type": p.return_type, "statement": p.statement, "description": p.description}
            pitem.update(_bounds_dict(placements.get(pid)))
            pitem.update(_node_meta(p))
            procs_out.append(pitem)

        seqs_out = []
        for sid, s in state.db_sequences.items():
            sitem = {"id": sid, "name": s.name, "start_with": s.start_with, "increment_by": s.increment_by, "min_value": s.min_value, "max_value": s.max_value, "description": s.description}
            sitem.update(_bounds_dict(placements.get(sid)))
            sitem.update(_node_meta(s))
            seqs_out.append(sitem)

        rel_list = [
            {
                "source_id": rel.source_id,
                "target_id": rel.target_id,
                "type": rel.type,
                "name": rel.name,
                "identifying": getattr(rel, "identifying", False),
                "on_delete": getattr(rel, "on_delete", ""),
                "on_update": getattr(rel, "on_update", ""),
                "source_multiplicity": rel.source_multiplicity,
                "target_multiplicity": rel.target_multiplicity,
                "description": rel.description,
            }
            for rel in state.er_relations
        ]

        diagrams.append({
            "type": "ERDiagram",
            "name": state.diagram_names.get("ERDiagram", "Entity Relationship Diagram"),
            "layout": layout,
            "connector_style": connector_style,
            "replace": replace,
            "erd_options": dict(state.erd_options),
            "entities": ent_list,
            "views": views_out,
            "procedures": procs_out,
            "sequences": seqs_out,
            "relations": rel_list,
            "notes": _collect_notes(state, set(state.entities.keys()) | set(state.db_views.keys()), placements),
        })

    # 3. Use Case Diagram
    if (state.actors or state.use_cases) and (wanted is None or "usecasediagram" in wanted or "use_case" in wanted or "usecase" in wanted):
        placements = UseCaseTierLayout(col1_x=80, col2_x=340, start_y=60).layout(state)
        actors_out = []
        for aid, act in state.actors.items():
            item = {"id": aid, "name": act.name, "description": act.description}
            item.update(_bounds_dict(placements.get(aid)))
            item.update(_node_meta(act))
            actors_out.append(item)

        ucs_out = []
        for uid, uc in state.use_cases.items():
            item = {"id": uid, "name": uc.name, "description": uc.description}
            item.update(_bounds_dict(placements.get(uid)))
            item.update(_node_meta(uc))
            ucs_out.append(item)

        sb_out = None
        if state.system_boundary and state.use_cases:
            sb = state.system_boundary
            target_ucs = [placements[uid] for uid in sb.use_case_ids if uid in placements]
            if not target_ucs:
                target_ucs = [p for p in placements.values() if p.node_id in state.use_cases]
            sb_out = {
                "id": sb.id,
                "name": sb.name,
                "use_case_ids": list(sb.use_case_ids),
            }
            if target_ucs:
                min_x = min(p.x for p in target_ucs) - 45
                min_y = min(p.y for p in target_ucs) - 55
                max_x = max(p.x + p.width for p in target_ucs) + 45
                max_y = max(p.y + p.height for p in target_ucs) + 45
                sb_out.update({"x": min_x, "y": min_y, "w": max_x - min_x, "h": max_y - min_y})

        rel_list = [
            {
                "source_id": rel.source_id,
                "target_id": rel.target_id,
                "type": rel.type,
                "name": sanitize_use_case_relation(rel.type, rel.name),
                "extension_point": getattr(rel, "extension_point", "") or "",
            }
            for rel in state.uc_relations
        ]

        diagrams.append({
            "type": "UseCaseDiagram",
            "name": state.diagram_names.get("UseCaseDiagram", "Use Case Diagram"),
            "layout": layout,
            "connector_style": "oblique",
            "replace": replace,
            "actors": actors_out,
            "use_cases": ucs_out,
            "system_boundary": sb_out,
            "relations": rel_list,
            "notes": _collect_notes(state, set(state.actors.keys()) | set(state.use_cases.keys()), placements),
        })

    # 4. State Machine Diagram
    if state.states and (wanted is None or "statediagram" in wanted or "state" in wanted):
        placements = StateMachineFlowLayout(start_x=60, start_y=120, gap_x=150).layout(state)
        states_out = []
        for sid, st in state.states.items():
            item = {
                "id": sid,
                "name": st.name,
                "type": st.type,
                "parent_id": st.parent_state_id or "",
                "entry": st.entry_action,
                "do": st.do_activity,
                "exit": st.exit_action,
                "description": st.description,
            }
            item.update(_bounds_dict(placements.get(sid)))
            item.update(_node_meta(st))
            states_out.append(item)

        tr_out = [
            {
                "source_id": tr.source_id,
                "target_id": tr.target_id,
                "trigger": tr.trigger_event,
                "guard": tr.guard_condition,
                "effect": getattr(tr, "effect", ""),
            }
            for tr in state.transitions
        ]

        diagrams.append({
            "type": "StateDiagram",
            "name": state.diagram_names.get("StateDiagram", "State Machine Diagram"),
            "layout": layout,
            "connector_style": connector_style,
            "replace": replace,
            "states": states_out,
            "transitions": tr_out,
            "notes": _collect_notes(state, set(state.states.keys()), placements),
        })

    # 5. Activity Diagram
    if state.activity_nodes and (wanted is None or "activitydiagram" in wanted or "activity" in wanted):
        placements = ActivityFlowLayout(start_x=350, start_y=60, gap_y=65).layout(state)
        parts_out = []
        for pid, part in state.activity_partitions.items():
            item = {"id": pid, "name": part.name, "description": part.description}
            item.update(_bounds_dict(placements.get(pid)))
            item.update(_node_meta(part))
            parts_out.append(item)

        nodes_out = []
        for nid, node in state.activity_nodes.items():
            item = {
                "id": nid,
                "name": node.name,
                "type": node.type,
                "partition_id": node.partition_id or "",
                "description": node.description,
            }
            item.update(_bounds_dict(placements.get(nid)))
            item.update(_node_meta(node))
            nodes_out.append(item)

        flows_out = []
        for fl in state.activity_flows:
            src_node = state.find_activity_node(fl.source_id)
            src_type = src_node.type if src_node else "Action"
            raw_guard = getattr(fl, "guard", "") or getattr(fl, "guard_condition", "")
            clean_name, clean_guard = sanitize_activity_flow(src_type, fl.type, fl.name, raw_guard)
            flows_out.append({
                "source_id": fl.source_id,
                "target_id": fl.target_id,
                "type": fl.type,
                "name": clean_name,
                "guard": clean_guard,
            })

        diagrams.append({
            "type": "ActivityDiagram",
            "name": state.diagram_names.get("ActivityDiagram", "Activity Diagram"),
            "layout": layout,
            "connector_style": connector_style,
            "replace": replace,
            "partitions": parts_out,
            "nodes": nodes_out,
            "flows": flows_out,
            "notes": _collect_notes(state, set(state.activity_nodes.keys()), placements),
        })

    # 6. Deployment Diagram
    if state.deployment_nodes and (wanted is None or "deploymentdiagram" in wanted or "deployment" in wanted):
        placements = DeploymentTopologyLayout(start_x=60, start_y=80, tier_gap_x=140, node_gap_y=70).layout(state)
        nodes_out = []
        for nid, node in state.deployment_nodes.items():
            item = {
                "id": nid,
                "name": node.name,
                "node_type": node.node_type,
                "parent_id": node.parent_node_id or "",
                "deployment_location": getattr(node, "deployment_location", ""),
                "execution_location": getattr(node, "execution_location", ""),
                "description": node.description,
            }
            item.update(_bounds_dict(placements.get(nid)))
            item.update(_node_meta(node))
            nodes_out.append(item)

        arts_out = []
        for aid, art in state.deployment_artifacts.items():
            item = {
                "id": aid,
                "name": art.name,
                "file_name": art.file_name,
                "host_id": art.deployed_on_node_id or "",
                "description": art.description,
            }
            item.update(_bounds_dict(placements.get(aid)))
            item.update(_node_meta(art))
            arts_out.append(item)

        rels_out = []
        for rel in state.deployment_relations:
            clean_name, clean_proto = sanitize_deployment_relation(
                rel.type, rel.name, getattr(rel, "protocol", "")
            )
            rels_out.append({
                "source_id": rel.source_id,
                "target_id": rel.target_id,
                "type": rel.type,
                "name": clean_name,
                "protocol": clean_proto,
            })

        diagrams.append({
            "type": "DeploymentDiagram",
            "name": state.diagram_names.get("DeploymentDiagram", "Deployment Diagram"),
            "layout": layout,
            "connector_style": connector_style,
            "replace": replace,
            "nodes": nodes_out,
            "artifacts": arts_out,
            "relations": rels_out,
            "notes": _collect_notes(
                state,
                set(state.deployment_nodes.keys()) | set(state.deployment_artifacts.keys()),
                placements,
            ),
        })

    # 7. Component Diagram
    if state.components and (wanted is None or "componentdiagram" in wanted or "component" in wanted):
        placements = ComponentArchitectureLayout(start_x=60, start_y=80, col_gap_x=120, row_gap_y=65).layout(state)
        comps_out = []
        for cid, comp in state.components.items():
            item = {
                "id": cid,
                "name": comp.name,
                "component_type": comp.component_type,
                "stereotype": comp.stereotype,
                "parent_id": comp.parent_component_id or "",
                "ports": list(comp.ports),
                "description": comp.description,
            }
            item.update(_bounds_dict(placements.get(cid)))
            item.update(_node_meta(comp))
            comps_out.append(item)

        rels_out = [
            {
                "source_id": rel.source_id,
                "target_id": rel.target_id,
                "type": rel.type,
                "name": rel.name,
            }
            for rel in state.component_relations
        ]

        diagrams.append({
            "type": "ComponentDiagram",
            "name": state.diagram_names.get("ComponentDiagram", "Component Diagram"),
            "layout": layout,
            "connector_style": connector_style,
            "replace": replace,
            "components": comps_out,
            "relations": rels_out,
            "notes": _collect_notes(state, set(state.components.keys()), placements),
        })

    # 8. Sequence Diagram
    if state.seq_lifelines and (wanted is None or "sequencediagram" in wanted or "sequence" in wanted):
        lifelines_out = [
            {
                "id": lid,
                "name": lf.name,
                "type": lf.lifeline_type,
                "description": lf.description,
            }
            for lid, lf in state.seq_lifelines.items()
        ]
        frags_out = [
            {
                "id": fid,
                "operator": frag.operator,
                "operands": [{"guard": op.guard} for op in frag.operands],
            }
            for fid, frag in state.seq_fragments.items()
        ]
        msgs_out = [
            {
                "id": m.id,
                "source_id": m.source_id,
                "target_id": m.target_id,
                "name": m.name,
                "kind": m.kind,
                "fragment_id": m.fragment_id or "",
                "operand_index": m.operand_index,
            }
            for m in state.seq_messages
        ]
        diagrams.append({
            "type": "SequenceDiagram",
            "name": state.diagram_names.get("SequenceDiagram", "Sequence Diagram"),
            "layout": layout,
            "connector_style": "oblique",
            "replace": replace,
            "lifelines": lifelines_out,
            "fragments": frags_out,
            "messages": msgs_out,
        })

    # 9. UML Object Diagram
    if state.objects and (wanted is None or "objectdiagram" in wanted or "object" in wanted):
        placements = ObjectDiagramLayout().layout(state)
        objs_out = []
        for oid, o in state.objects.items():
            item = {"id": oid, "name": o.name, "classifier": o.classifier, "slots": list(o.slots), "description": o.description}
            item.update(_bounds_dict(placements.get(oid)))
            item.update(_node_meta(o))
            objs_out.append(item)
        links_out = [
            {"source_id": r.source_id, "target_id": r.target_id, "name": r.name}
            for r in state.relations
            if r.source_id in state.objects and r.target_id in state.objects
        ]
        diagrams.append({
            "type": "ObjectDiagram",
            "name": state.diagram_names.get("ObjectDiagram", "Object Diagram"),
            "layout": layout,
            "connector_style": connector_style,
            "replace": replace,
            "objects": objs_out,
            "links": links_out,
            "notes": _collect_notes(state, set(state.objects.keys()), placements),
        })

    # 10. UML Package Diagram
    if state.package_nodes and (wanted is None or "packagediagram" in wanted or "package" in wanted):
        placements = PackageDiagramLayout().layout(state)
        pkgs_out = []
        for pid, p in state.package_nodes.items():
            item = {"id": pid, "name": p.name, "kind": p.kind, "parent_id": p.parent_id or "", "description": p.description}
            item.update(_bounds_dict(placements.get(pid)))
            item.update(_node_meta(p))
            pkgs_out.append(item)
        rels_out = [
            {"source_id": r.source_id, "target_id": r.target_id, "type": r.type, "name": r.name}
            for r in state.relations
            if r.source_id in state.package_nodes and r.target_id in state.package_nodes
        ]
        diagrams.append({
            "type": "PackageDiagram",
            "name": state.diagram_names.get("PackageDiagram", "Package Diagram"),
            "layout": layout,
            "connector_style": connector_style,
            "replace": replace,
            "packages": pkgs_out,
            "relations": rels_out,
            "notes": _collect_notes(state, set(state.package_nodes.keys()), placements),
        })

    # 11. UML Composite Structure Diagram
    if state.composite_nodes and (wanted is None or "compositestructurediagram" in wanted or "composite" in wanted or "composite_structure" in wanted):
        placements = CompositeStructureLayout().layout(state)
        nodes_out = []
        for nid, n in state.composite_nodes.items():
            item = {
                "id": nid, "name": n.name, "kind": n.kind,
                "classifier": n.classifier, "multiplicity": n.multiplicity,
                "parent_id": n.parent_id or "", "description": n.description,
            }
            item.update(_bounds_dict(placements.get(nid)))
            item.update(_node_meta(n))
            nodes_out.append(item)
        conns_out = [
            {"source_id": r.source_id, "target_id": r.target_id, "name": r.name, "type": r.type}
            for r in state.relations
            if r.source_id in state.composite_nodes and r.target_id in state.composite_nodes
        ]
        diagrams.append({
            "type": "CompositeStructureDiagram",
            "name": state.diagram_names.get("CompositeStructureDiagram", "Composite Structure Diagram"),
            "layout": layout,
            "connector_style": connector_style,
            "replace": replace,
            "nodes": nodes_out,
            "connectors": conns_out,
            "notes": _collect_notes(state, set(state.composite_nodes.keys()), placements),
        })

    # 12. UML Communication Diagram
    if state.comm_participants and (wanted is None or "communicationdiagram" in wanted or "communication" in wanted):
        placements = CommunicationLayout().layout(state)
        parts_out = []
        for pid, p in state.comm_participants.items():
            item = {"id": pid, "name": p.name, "kind": p.kind, "description": p.description}
            item.update(_bounds_dict(placements.get(pid)))
            item.update(_node_meta(p))
            parts_out.append(item)
        msgs_out = [
            {"source_id": m.source_id, "target_id": m.target_id, "seq_no": m.seq_no, "label": m.label}
            for m in state.comm_messages
        ]
        diagrams.append({
            "type": "CommunicationDiagram",
            "name": state.diagram_names.get("CommunicationDiagram", "Communication Diagram"),
            "layout": layout,
            "connector_style": "oblique",
            "replace": replace,
            "participants": parts_out,
            "messages": msgs_out,
            "notes": _collect_notes(state, set(state.comm_participants.keys()), placements),
        })

    # 13. UML Interaction Overview Diagram
    if state.overview_nodes and (wanted is None or "interactionoverviewdiagram" in wanted or "interaction_overview" in wanted or "overview" in wanted):
        placements = InteractionOverviewLayout().layout(state)
        nodes_out = []
        for nid, n in state.overview_nodes.items():
            item = {"id": nid, "name": n.name, "kind": n.kind, "description": n.description}
            item.update(_bounds_dict(placements.get(nid)))
            item.update(_node_meta(n))
            nodes_out.append(item)
        flows_out = [
            {"source_id": r.source_id, "target_id": r.target_id, "guard": r.guard_condition or r.name, "name": r.name}
            for r in state.relations
            if r.source_id in state.overview_nodes and r.target_id in state.overview_nodes
        ]
        diagrams.append({
            "type": "InteractionOverviewDiagram",
            "name": state.diagram_names.get("InteractionOverviewDiagram", "Interaction Overview Diagram"),
            "layout": layout,
            "connector_style": connector_style,
            "replace": replace,
            "nodes": nodes_out,
            "flows": flows_out,
            "notes": _collect_notes(state, set(state.overview_nodes.keys()), placements),
        })

    # 14. UML Timing Diagram
    if state.timing_lifelines and (wanted is None or "timingdiagram" in wanted or "timing" in wanted):
        all_times: list[str] = []
        lfs_out = []
        for lid, lf in state.timing_lifelines.items():
            for ev in lf.timeline:
                t = str(ev.get("time", "")).strip()
                if t and t not in all_times:
                    all_times.append(t)
            item = {"id": lid, "name": lf.name, "kind": lf.kind, "states": list(lf.states), "timeline": list(lf.timeline), "description": lf.description}
            item.update(_node_meta(lf))
            lfs_out.append(item)
        diagrams.append({
            "type": "TimingDiagram",
            "name": state.diagram_names.get("TimingDiagram", "Timing Diagram"),
            "frame_name": state.diagram_names.get("TimingDiagram", "Timing"),
            "layout": "none",
            "connector_style": connector_style,
            "replace": replace,
            "time_units": all_times,
            "lifelines": lfs_out,
            "messages": list(state.timing_messages),
        })

    # 15. UML Profile Diagram
    if state.profile_nodes and (wanted is None or "profilediagram" in wanted or "profile" in wanted):
        placements = ProfileDiagramLayout().layout(state)
        nodes_out = []
        for nid, n in state.profile_nodes.items():
            item = {"id": nid, "name": n.name, "kind": n.kind, "attributes": list(n.attributes), "parent_id": n.parent_id or "", "description": n.description}
            item.update(_bounds_dict(placements.get(nid)))
            item.update(_node_meta(n))
            nodes_out.append(item)
        rels_out = [
            {"source_id": r.source_id, "target_id": r.target_id, "type": r.type, "name": r.name}
            for r in state.relations
            if r.source_id in state.profile_nodes and r.target_id in state.profile_nodes
        ]
        diagrams.append({
            "type": "ProfileDiagram",
            "name": state.diagram_names.get("ProfileDiagram", "Profile Diagram"),
            "layout": layout,
            "connector_style": connector_style,
            "replace": replace,
            "nodes": nodes_out,
            "relations": rels_out,
            "notes": _collect_notes(state, set(state.profile_nodes.keys()), placements),
        })

    # 16. Data Flow Diagram (DFD)
    if state.dfd_nodes and (wanted is None or "dataflowdiagram" in wanted or "dfd" in wanted or "data_flow" in wanted):
        placements = DFDLayeredLayout().layout(state)
        nodes_out = []
        for nid, n in state.dfd_nodes.items():
            item = {"id": nid, "name": n.name, "kind": n.kind, "df_id": n.df_id, "location": n.location, "description": n.description}
            item.update(_bounds_dict(placements.get(nid)))
            item.update(_node_meta(n))
            nodes_out.append(item)
        flows_out = [
            {"source_id": r.source_id, "target_id": r.target_id, "name": r.name, "bidirectional": getattr(r, "bidirectional", False)}
            for r in state.relations
            if r.source_id in state.dfd_nodes and r.target_id in state.dfd_nodes
        ]
        diagrams.append({
            "type": "DataFlowDiagram",
            "name": state.diagram_names.get("DataFlowDiagram", "Data Flow Diagram"),
            "layout": "route_only" if layout == "auto" else layout,
            "connector_style": connector_style,
            "replace": replace,
            "nodes": nodes_out,
            "flows": flows_out,
            "notes": _collect_notes(state, set(state.dfd_nodes.keys()), placements),
        })

    # 17. Business Design Diagrams (BPMN 2.0, ArchiMate 3.x / VSM, EPC, Process Map, Org Chart, Decision Model/Table, BMM / Rules)
    for b_type, b_payload in state.business_diagrams.items():
        if wanted is not None and b_type.lower() not in wanted:
            continue
        b_diag = dict(b_payload)
        b_diag["type"] = b_type
        b_diag["name"] = state.diagram_names.get(b_type, b_diag.get("name", b_type))
        b_diag["layout"] = "route_only" if layout == "auto" else layout
        b_diag["connector_style"] = connector_style
        b_diag["replace"] = replace
        if b_type == "DTBDecisionTableEditorDiagram":
            b_diag["layout"] = "none"
        diagrams.append(b_diag)

    # Attach universal styles, constraints, and raw elements to all populated diagrams
    emitted_types = set()
    all_constraints_out = [
        {"id": c.id, "name": c.name, "expression": c.expression, "target_ids": list(c.target_ids)}
        for c in state.constraints.values()
    ]
    for d in diagrams:
        dt = d["type"]
        emitted_types.add(dt)
        if all_constraints_out and "constraints" not in d:
            d["constraints"] = all_constraints_out
        _attach_diagram_extras(d, state, dt)

    # 9. Any standalone universal/raw diagrams (any of the 89 VP IDiagramTypeConstants)
    extra_types = set(state.raw_elements.keys()) | set(state.raw_connectors.keys())
    for dt in sorted(extra_types):
        if dt in emitted_types:
            continue
        if wanted is not None and dt.lower() not in wanted:
            continue
        raw_diag: dict[str, Any] = {
            "type": dt,
            "name": state.diagram_names.get(dt, dt),
            "layout": layout,
            "connector_style": connector_style,
            "replace": replace,
        }
        _attach_diagram_extras(raw_diag, state, dt)
        diagrams.append(raw_diag)

    return {
        "project_name": state.name,
        "replace": replace,
        "preserve_layout": preserve_layout,
        "layout": layout,
        "connector_style": connector_style,
        "diagrams": diagrams,
    }


# ---------------------------------------------------------
# Visual Paradigm Bridge HTTP Helpers
# ---------------------------------------------------------

def _http_json(
    path: str,
    method: str = "GET",
    payload: Optional[dict[str, Any]] = None,
    timeout: float = 10.0,
) -> Optional[dict[str, Any]]:
    url = f"{get_vp_bridge_url()}{path}"
    data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json; charset=UTF-8"} if data_bytes is not None else {}
    req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else {"success": True}
    except Exception:
        return None


def check_vp_bridge() -> Optional[dict[str, Any]]:
    """Ping Visual Paradigm Live Sync plugin and return capabilities."""
    return _http_json("/health", method="GET", timeout=0.6)


def render_in_visual_paradigm(
    state: ProjectState,
    diagram_types: Optional[list[str]] = None,
    layout: str = "auto",
    connector_style: str = "rectilinear",
    replace: bool = True,
    preserve_layout: bool = True,
) -> Optional[dict[str, Any]]:
    """Send native OpenAPI render payload directly to Visual Paradigm (no XMI)."""
    payload = build_native_render_payload(
        state,
        diagram_types=diagram_types,
        layout=layout,
        connector_style=connector_style,
        replace=replace,
        preserve_layout=preserve_layout,
    )
    if not payload["diagrams"]:
        return {"success": False, "error": "No diagram elements in project state."}
    return _http_json("/render", method="POST", payload=payload, timeout=15.0)


def layout_in_visual_paradigm(
    diagram_name: Optional[str] = None,
    layout: str = "auto",
    connector_style: str = "rectilinear",
) -> Optional[dict[str, Any]]:
    """Trigger Visual Paradigm's built-in layout & orthogonal edge router on an open diagram."""
    payload: dict[str, Any] = {
        "layout": layout,
        "connector_style": connector_style,
    }
    if diagram_name:
        payload["diagram"] = diagram_name
    return _http_json("/layout", method="POST", payload=payload, timeout=12.0)


def inspect_vp_project(
    diagram_name: Optional[str] = None,
    include_styles: bool = False,
) -> Optional[dict[str, Any]]:
    """Read live diagram list, shapes, metadata, and optional 1-to-1 styles from Visual Paradigm."""
    params: list[str] = []
    if diagram_name:
        params.append(f"diagram={urllib.parse.quote(diagram_name)}")
    if include_styles:
        params.append("styles=true")
    q = ("?" + "&".join(params)) if params else ""
    return _http_json(f"/project{q}", method="GET", timeout=5.0)


def query_vp_catalog(
    scope: str = "summary",
    query: str = "",
    limit: int = 50,
) -> Optional[dict[str, Any]]:
    """Query the live cached Visual Paradigm OpenAPI catalog (GET /catalog)."""
    params = [
        f"scope={urllib.parse.quote(scope or 'summary')}",
        f"limit={int(limit)}",
    ]
    if query:
        params.append(f"query={urllib.parse.quote(query)}")
    return _http_json("/catalog?" + "&".join(params), method="GET", timeout=5.0)


def patch_vp_live(
    operations: list[dict[str, Any]],
    diagram_name: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """Apply live in-place style/property/stereotype/tagged-value/raw-element edits on an open VP diagram (POST /patch)."""
    payload: dict[str, Any] = {"operations": operations}
    if diagram_name:
        payload["diagram"] = diagram_name
    return _http_json("/patch", method="POST", payload=payload, timeout=12.0)


def export_vp_image(
    diagram_name: Optional[str] = None,
    output_path: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """Export an open diagram from Visual Paradigm to PNG."""
    payload: dict[str, Any] = {}
    if diagram_name:
        payload["diagram"] = diagram_name
    if output_path:
        payload["file"] = output_path
    return _http_json("/export_image", method="POST", payload=payload, timeout=10.0)


def import_xmi_in_vp(filepath: str) -> Optional[dict[str, Any]]:
    """Fallback: ask plugin to import an XMI 2.1 file."""
    return _http_json(f"/import?file={urllib.parse.quote(filepath)}", method="POST", timeout=5.0)
