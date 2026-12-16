"""Business Design suite (v2.2.0): 1-line DSL parsers, standards linter, zero-overlap layouts, and native VP payloads.

Covers all 8 Business Design diagram families in Visual Paradigm's openapi.jar:
  1. BPMN 2.0 (BusinessProcessDiagram)
  2. ArchiMate 3.x & Value Stream Mapping (ArchiMateDiagram)
  3. EPC (EPCDiagram)
  4. Process Map (ProcessMapDiagram)
  5. Organization Chart (OrganizationChart)
  6. Decision Model (DecisionModelDiagram)
  7. Decision Table (DTBDecisionTableEditorDiagram)
  8. Business Motivation Model & Business Rules (BusinessMotivationModelDiagram)
"""

from __future__ import annotations

import re
from collections import deque
from typing import Any


BUSINESS_DIAGRAM_ALIASES: dict[str, str] = {
    "bpmn": "BusinessProcessDiagram",
    "bpmn2": "BusinessProcessDiagram",
    "business_process": "BusinessProcessDiagram",
    "business_process_diagram": "BusinessProcessDiagram",
    "businessprocessdiagram": "BusinessProcessDiagram",
    "archimate": "ArchiMateDiagram",
    "archimate3": "ArchiMateDiagram",
    "archimate_diagram": "ArchiMateDiagram",
    "archimatediagram": "ArchiMateDiagram",
    "vsm": "ArchiMateDiagram",
    "value_stream": "ArchiMateDiagram",
    "value_stream_map": "ArchiMateDiagram",
    "epc": "EPCDiagram",
    "epc_diagram": "EPCDiagram",
    "epcdiagram": "EPCDiagram",
    "process_map": "ProcessMapDiagram",
    "processmap": "ProcessMapDiagram",
    "process_map_diagram": "ProcessMapDiagram",
    "processmapdiagram": "ProcessMapDiagram",
    "org_chart": "OrganizationChart",
    "orgchart": "OrganizationChart",
    "organization_chart": "OrganizationChart",
    "organizationchart": "OrganizationChart",
    "decision_model": "DecisionModelDiagram",
    "decisionmodel": "DecisionModelDiagram",
    "decision_model_diagram": "DecisionModelDiagram",
    "decisionmodeldiagram": "DecisionModelDiagram",
    "dmn": "DecisionModelDiagram",
    "decision_table": "DTBDecisionTableEditorDiagram",
    "decisiontable": "DTBDecisionTableEditorDiagram",
    "dtbdecisiontableeditordiagram": "DTBDecisionTableEditorDiagram",
    "bmm": "BusinessMotivationModelDiagram",
    "business_motivation": "BusinessMotivationModelDiagram",
    "business_motivation_model": "BusinessMotivationModelDiagram",
    "businessmotivationmodeldiagram": "BusinessMotivationModelDiagram",
    "business_rules": "BusinessMotivationModelDiagram",
    "business_rule": "BusinessMotivationModelDiagram",
    "rules": "BusinessMotivationModelDiagram",
}

BUSINESS_CANONICAL_TYPES: set[str] = set(BUSINESS_DIAGRAM_ALIASES.values())


def _slug_id(prefix: str, name: str, idx: int) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_]+", "_", name.strip()).strip("_").lower()
    return f"{prefix}_{clean or idx}"


def _extract_meta(item: Any) -> dict[str, Any]:
    if not isinstance(item, dict):
        return {}
    out: dict[str, Any] = {}
    for k in ("description", "style", "stereotypes", "stereotype", "tagged_values", "vp_properties"):
        if k in item and item[k]:
            out[k] = item[k]
    return out


# ---------------------------------------------------------
# 1. BPMN 2.0 Parser, Linter & Horizontal Pool/Lane Layout
# ---------------------------------------------------------

_BPMN_KIND_MAP = {
    "start": "start", "start_event": "start",
    "intermediate": "intermediate", "intermediate_event": "intermediate", "catch": "intermediate", "throw": "intermediate",
    "end": "end", "end_event": "end",
    "task": "task", "user": "user", "user_task": "user",
    "service": "service", "service_task": "service",
    "script": "script", "script_task": "script",
    "rule": "business_rule", "business_rule": "business_rule", "business_rule_task": "business_rule",
    "send": "send", "send_task": "send",
    "receive": "receive", "receive_task": "receive",
    "manual": "manual", "manual_task": "manual",
    "subprocess": "subprocess", "sub_process": "subprocess",
    "adhoc": "adhoc_subprocess", "adhoc_subprocess": "adhoc_subprocess",
    "event_subprocess": "event_subprocess",
    "call": "call_activity", "call_activity": "call_activity",
    "xor": "xor", "exclusive": "xor", "gateway": "xor",
    "and": "and", "parallel": "and",
    "or": "or", "inclusive": "or",
    "event_xor": "event_xor", "event_gateway": "event_xor",
    "complex": "complex",
    "data": "data_object", "data_object": "data_object",
    "data_store": "data_store", "datastore": "data_store", "db": "data_store",
    "group": "group", "annotation": "annotation", "text_annotation": "annotation",
}


def parse_bpmn_spec(spec: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    pools_out: list[dict[str, Any]] = []
    pool_by_name: dict[str, dict[str, Any]] = {}
    lane_by_name: dict[str, dict[str, Any]] = {}
    lane_to_pool: dict[str, str] = {}

    for idx, raw_p in enumerate(spec.get("pools") or []):
        if isinstance(raw_p, str):
            s = raw_p.strip()
            black_box = False
            bm = re.search(r"\[\s*(blackbox|black_box|external)\s*\]", s, flags=re.IGNORECASE)
            if bm:
                black_box = True
                s = (s[:bm.start()] + s[bm.end():]).strip()
            p_obj: dict[str, Any] = {
                "id": _slug_id("pool", s, idx),
                "name": s,
                "black_box": black_box,
                "lanes": [],
            }
        elif isinstance(raw_p, dict):
            pname = str(raw_p.get("name", f"Pool {idx + 1}")).strip()
            p_obj = {
                "id": str(raw_p.get("id") or _slug_id("pool", pname, idx)),
                "name": pname,
                "black_box": bool(raw_p.get("black_box", False)),
                "lanes": [],
            }
            p_obj.update(_extract_meta(raw_p))
            for l_idx, raw_l in enumerate(raw_p.get("lanes") or []):
                if isinstance(raw_l, str):
                    lname = raw_l.strip()
                    l_obj: dict[str, Any] = {"id": _slug_id("lane", lname, l_idx), "name": lname}
                elif isinstance(raw_l, dict):
                    lname = str(raw_l.get("name", f"Lane {l_idx + 1}")).strip()
                    l_obj = {"id": str(raw_l.get("id") or _slug_id("lane", lname, l_idx)), "name": lname}
                    l_obj.update(_extract_meta(raw_l))
                else:
                    continue
                p_obj["lanes"].append(l_obj)
                lane_by_name[l_obj["name"].lower()] = l_obj
                lane_by_name[l_obj["id"].lower()] = l_obj
                lane_to_pool[l_obj["id"]] = p_obj["id"]
        else:
            continue
        pools_out.append(p_obj)
        pool_by_name[p_obj["name"].lower()] = p_obj
        pool_by_name[p_obj["id"].lower()] = p_obj

    nodes_out: list[dict[str, Any]] = []
    node_by_key: dict[str, dict[str, Any]] = {}

    for idx, raw_n in enumerate(spec.get("nodes") or []):
        if isinstance(raw_n, str):
            s = raw_n.strip()
            container = ""
            am = re.search(r"@([^@\[]+)$", s)
            if am:
                container = am.group(1).strip()
                s = s[:am.start()].strip()
            kind = "task"
            trigger = "none"
            tm = re.search(r"\[([^\]]+)\]", s)
            if tm:
                tag = tm.group(1).strip().lower().replace("-", "_").replace(" ", "_")
                if ":" in tag:
                    k_part, t_part = tag.split(":", 1)
                    kind = _BPMN_KIND_MAP.get(k_part.strip(), "task")
                    trigger = t_part.strip()
                else:
                    kind = _BPMN_KIND_MAP.get(tag, "task")
                s = (s[:tm.start()] + s[tm.end():]).strip()
            n_obj: dict[str, Any] = {
                "id": _slug_id("bp", s, idx),
                "name": s,
                "kind": kind,
                "trigger": trigger,
            }
            if container:
                ck = container.lower()
                if ck in lane_by_name:
                    n_obj["lane_id"] = lane_by_name[ck]["id"]
                    n_obj["pool_id"] = lane_to_pool.get(n_obj["lane_id"], "")
                elif ck in pool_by_name:
                    n_obj["pool_id"] = pool_by_name[ck]["id"]
        elif isinstance(raw_n, dict):
            nname = str(raw_n.get("name", f"Step {idx + 1}")).strip()
            raw_kind = str(raw_n.get("kind", raw_n.get("type", "task"))).strip().lower().replace("-", "_").replace(" ", "_")
            trigger = str(raw_n.get("trigger", "none")).strip().lower()
            if ":" in raw_kind:
                raw_kind, trigger = raw_kind.split(":", 1)
            n_obj = {
                "id": str(raw_n.get("id") or _slug_id("bp", nname, idx)),
                "name": nname,
                "kind": _BPMN_KIND_MAP.get(raw_kind, raw_kind),
                "trigger": trigger,
            }
            n_obj.update(_extract_meta(raw_n))
            for c_field in ("lane_id", "lane", "pool_id", "pool", "parent_id"):
                val = str(raw_n.get(c_field, "") or "").strip()
                if val:
                    vk = val.lower()
                    if vk in lane_by_name:
                        n_obj["lane_id"] = lane_by_name[vk]["id"]
                        n_obj["pool_id"] = lane_to_pool.get(n_obj["lane_id"], "")
                        break
                    if vk in pool_by_name:
                        n_obj["pool_id"] = pool_by_name[vk]["id"]
                        break
        else:
            continue
        nodes_out.append(n_obj)
        node_by_key[n_obj["name"].lower()] = n_obj
        node_by_key[n_obj["id"].lower()] = n_obj

    # Allow flows to reference black-box pools directly as endpoints
    endpoint_map: dict[str, str] = {}
    for k, v in pool_by_name.items():
        endpoint_map[k] = v["id"]
    for k, v in node_by_key.items():
        endpoint_map[k] = v["id"]

    flows_out: list[dict[str, Any]] = []
    raw_flows = spec.get("flows") or spec.get("relations") or []
    for raw_f in raw_flows:
        if isinstance(raw_f, str):
            flows_out.extend(_parse_bpmn_flow_shorthand(raw_f, endpoint_map))
        elif isinstance(raw_f, dict):
            src = str(raw_f.get("source_id") or raw_f.get("source") or raw_f.get("from") or "").strip()
            tgt = str(raw_f.get("target_id") or raw_f.get("target") or raw_f.get("to") or "").strip()
            src_id = endpoint_map.get(src.lower(), src)
            tgt_id = endpoint_map.get(tgt.lower(), tgt)
            if not src_id or not tgt_id:
                continue
            fl = {
                "source_id": src_id,
                "target_id": tgt_id,
                "type": str(raw_f.get("type", "sequence")).strip().lower(),
                "label": str(raw_f.get("label", raw_f.get("name", ""))).strip(),
                "condition": str(raw_f.get("condition", "")).strip(),
                "is_default": bool(raw_f.get("is_default", False)),
            }
            fl.update(_extract_meta(raw_f))
            flows_out.append(fl)

    # Lint BPMN 2.0 rules
    warnings = _lint_bpmn(pools_out, nodes_out, flows_out)
    _layout_bpmn(pools_out, nodes_out, flows_out)
    return {
        "type": "BusinessProcessDiagram",
        "pools": pools_out,
        "nodes": nodes_out,
        "flows": flows_out,
    }, warnings


def _parse_bpmn_flow_shorthand(raw: str, endpoint_map: dict[str, str]) -> list[dict[str, Any]]:
    """Support chained shorthands like 'A -> B -> C [yes]' and 'Customer ==> Receive : Request'."""
    s = raw.strip()
    if not s:
        return []
    label = ""
    condition = ""
    is_default = False

    # Trailing [guard] or [no / default]
    gm = re.search(r"\[([^\]]+)\]\s*$", s)
    if gm:
        g_txt = gm.group(1).strip()
        s = s[:gm.start()].strip()
        if "default" in g_txt.lower():
            is_default = True
            clean_g = re.sub(r"/?\s*default", "", g_txt, flags=re.IGNORECASE).strip(" /")
            label = clean_g
        else:
            condition = g_txt
            label = g_txt

    # Trailing : label
    if ":" in s:
        left, right = s.rsplit(":", 1)
        if any(op in left for op in ("==>", "->", "..>")):
            s = left.strip()
            if not label:
                label = right.strip()

    tokens = re.split(r"\s*(==>|->|\.\.>)\s*", s)
    results: list[dict[str, Any]] = []
    for i in range(0, len(tokens) - 2, 2):
        a = tokens[i].strip()
        op = tokens[i + 1].strip()
        b = tokens[i + 2].strip()
        src_id = endpoint_map.get(a.lower(), a)
        tgt_id = endpoint_map.get(b.lower(), b)
        if not src_id or not tgt_id:
            continue
        is_last = (i == len(tokens) - 3)
        ftype = "message" if op == "==>" else ("data" if op == "..>" else "sequence")
        results.append({
            "source_id": src_id,
            "target_id": tgt_id,
            "type": ftype,
            "label": label if is_last else "",
            "condition": condition if (is_last and ftype == "sequence") else "",
            "is_default": is_default if (is_last and ftype == "sequence") else False,
        })
    return results


def _lint_bpmn(pools: list[dict[str, Any]], nodes: list[dict[str, Any]], flows: list[dict[str, Any]]) -> list[str]:
    warnings: list[str] = []
    node_map = {n["id"]: n for n in nodes}
    pool_ids = {p["id"] for p in pools}
    in_seq: dict[str, int] = {n["id"]: 0 for n in nodes}
    out_seq: dict[str, list[dict[str, Any]]] = {n["id"]: [] for n in nodes}

    for fl in flows:
        src, tgt = fl["source_id"], fl["target_id"]
        if fl["type"] == "sequence":
            src_pool = node_map.get(src, {}).get("pool_id") or (src if src in pool_ids else "")
            tgt_pool = node_map.get(tgt, {}).get("pool_id") or (tgt if tgt in pool_ids else "")
            if src_pool and tgt_pool and src_pool != tgt_pool:
                fl["type"] = "message"
                warnings.append(f"BPMN auto-fix: cross-pool SequenceFlow '{src}->{tgt}' converted to MessageFlow")
                continue
            if tgt in in_seq:
                in_seq[tgt] += 1
            if src in out_seq:
                out_seq[src].append(fl)

    for nid, n in node_map.items():
        k = n["kind"]
        if k == "start" and in_seq.get(nid, 0) > 0:
            warnings.append(f"BPMN rule: StartEvent '{n['name']}' should not have incoming SequenceFlow")
        if k == "end" and len(out_seq.get(nid, [])) > 0:
            warnings.append(f"BPMN rule: EndEvent '{n['name']}' should not have outgoing SequenceFlow")
        if k in ("xor", "or") and len(out_seq.get(nid, [])) >= 2:
            unlabeled = [f for f in out_seq[nid] if not f.get("condition") and not f.get("label") and not f.get("is_default")]
            if unlabeled:
                warnings.append(f"BPMN rule: Gateway '{n['name']}' has {len(unlabeled)} unlabeled branch(es)")
    return warnings


def _layout_bpmn(pools: list[dict[str, Any]], nodes: list[dict[str, Any]], flows: list[dict[str, Any]]) -> None:
    """Horizontal Pool/Lane topological left-to-right layout guaranteeing out_of_parent=0 and overlaps=0."""
    node_map = {n["id"]: n for n in nodes}
    adj: dict[str, list[str]] = {n["id"]: [] for n in nodes}
    indeg: dict[str, int] = {n["id"]: 0 for n in nodes}

    for fl in flows:
        if fl["type"] == "sequence" and fl["source_id"] in adj and fl["target_id"] in adj:
            adj[fl["source_id"]].append(fl["target_id"])
            indeg[fl["target_id"]] += 1

    # Topological rank (column) via Kahn BFS
    rank: dict[str, int] = {}
    q = deque([nid for nid, d in indeg.items() if d == 0])
    for nid in q:
        rank[nid] = 0
    visited = 0
    while q:
        u = q.popleft()
        visited += 1
        for v in adj[u]:
            rank[v] = max(rank.get(v, 0), rank[u] + 1)
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    # Assign fallback ranks for any nodes in cycles
    for idx, n in enumerate(nodes):
        if n["id"] not in rank:
            rank[n["id"]] = idx

    def _node_size(n: dict[str, Any]) -> tuple[int, int]:
        k = n["kind"]
        if k in ("start", "intermediate", "end"):
            return 40, 40
        if k in ("xor", "and", "or", "event_xor", "complex"):
            return 46, 46
        if k in ("data_object", "data_store"):
            return 64, 64
        if k in ("subprocess", "adhoc_subprocess", "event_subprocess"):
            return 175, 80
        w = max(136, min(195, len(n["name"]) * 8 + 38))
        return w, 64

    col_gap = 215
    left_pad = 95
    pool_x = 50
    lane_header_w = 34
    curr_y = 50
    max_rank = max(rank.values()) if rank else 0
    pool_w = max(920, lane_header_w + left_pad + (max_rank + 1) * col_gap + 90)

    def _place_container_nodes(container_nodes: list[dict[str, Any]], base_x: int, base_y: int) -> int:
        if not container_nodes:
            return 150
        by_rank: dict[int, list[dict[str, Any]]] = {}
        for n in container_nodes:
            by_rank.setdefault(rank.get(n["id"], 0), []).append(n)
        max_stack = max(len(v) for v in by_rank.values())
        row_h = 96
        container_h = max(155, max_stack * row_h + 56)
        for r, group in sorted(by_rank.items()):
            total_h = len(group) * row_h
            start_y = base_y + max(28, (container_h - total_h) // 2 + 12)
            for idx, n in enumerate(group):
                w, h = _node_size(n)
                cx = base_x + left_pad + r * col_gap
                cy = start_y + idx * row_h + max(0, (row_h - h) // 2 - 12)
                n["x"], n["y"], n["w"], n["h"] = int(cx), int(cy), int(w), int(h)
        return container_h

    assigned: set[str] = set()
    for p in pools:
        if p.get("black_box"):
            p["x"], p["y"], p["w"], p["h"] = pool_x, curr_y, pool_w, 84
            curr_y += 84 + 70
            continue
        lanes = p.get("lanes") or []
        p_start_y = curr_y
        if lanes:
            lane_y = curr_y
            for l in lanes:
                lnodes = [n for n in nodes if n.get("lane_id") == l["id"]]
                for n in lnodes:
                    assigned.add(n["id"])
                lh = _place_container_nodes(lnodes, pool_x + lane_header_w, lane_y)
                l["x"] = pool_x + lane_header_w
                l["y"] = lane_y
                l["w"] = pool_w - lane_header_w
                l["h"] = lh
                lane_y += lh
            ph = max(160, lane_y - p_start_y)
        else:
            pnodes = [n for n in nodes if n.get("pool_id") == p["id"]]
            for n in pnodes:
                assigned.add(n["id"])
            ph = _place_container_nodes(pnodes, pool_x + lane_header_w, p_start_y)
        p["x"], p["y"], p["w"], p["h"] = pool_x, p_start_y, pool_w, ph
        curr_y = p_start_y + ph + 70

    # Place any unpooled nodes cleanly below
    free_nodes = [n for n in nodes if n["id"] not in assigned]
    if free_nodes:
        _place_container_nodes(free_nodes, pool_x, curr_y)


# ---------------------------------------------------------
# 2. ArchiMate 3.x & VSM Parser, Linter & Layered Layout
# ---------------------------------------------------------

_ARCHIMATE_LAYER_ORDER = {
    "motivation": 0,
    "strategy": 1,
    "business": 2,
    "application": 3,
    "technology": 4,
    "physical": 4,
    "implementation": 5,
    "composite": 6,
}


def _infer_archimate_layer(el_type: str) -> str:
    t = el_type.lower()
    if t.startswith("archimate"):
        t = t[9:]
    if any(k in t for k in ("stakeholder", "driver", "assessment", "goal", "outcome", "principle", "requirement", "constraint", "meaning")) or t == "value":
        return "motivation"
    if any(k in t for k in ("resource", "capability", "valuestream", "courseofaction")):
        return "strategy"
    if t.startswith("business") or t in ("contract", "product", "representation"):
        return "business"
    if t.startswith("application") or t == "dataobject":
        return "application"
    if t.startswith("technology") or t.startswith("infrastructure") or t in ("node", "device", "systemsoftware", "network", "artifact", "communicationpath", "equipment", "facility", "material", "distributionnetwork"):
        return "technology"
    if any(k in t for k in ("workpackage", "deliverable", "plateau", "gap", "implementation")):
        return "implementation"
    return "business"


def parse_archimate_spec(spec: dict[str, Any], is_vsm: bool = False) -> tuple[dict[str, Any], list[str]]:
    elems_out: list[dict[str, Any]] = []
    el_by_key: dict[str, dict[str, Any]] = {}
    warnings: list[str] = []

    raw_elems = spec.get("elements") or spec.get("stages") or []
    for idx, raw_e in enumerate(raw_elems):
        if isinstance(raw_e, str):
            s = raw_e.strip()
            parent = ""
            am = re.search(r"@([^@\[]+)$", s)
            if am:
                parent = am.group(1).strip()
                s = s[:am.start()].strip()
            el_type = "ValueStream" if is_vsm else "BusinessProcess"
            tm = re.search(r"\[([^\]]+)\]", s)
            if tm:
                el_type = tm.group(1).strip().replace(" ", "")
                s = (s[:tm.start()] + s[tm.end():]).strip()
            e_obj: dict[str, Any] = {
                "id": _slug_id("am", s, idx),
                "name": s,
                "element_type": el_type,
                "layer": _infer_archimate_layer(el_type),
                "parent_ref": parent,
            }
        elif isinstance(raw_e, dict):
            ename = str(raw_e.get("name", f"Element {idx + 1}")).strip()
            el_type = str(raw_e.get("element_type", raw_e.get("type", "ValueStream" if is_vsm else "BusinessProcess"))).strip()
            e_obj = {
                "id": str(raw_e.get("id") or _slug_id("am", ename, idx)),
                "name": ename,
                "element_type": el_type,
                "layer": str(raw_e.get("layer") or _infer_archimate_layer(el_type)).lower(),
                "parent_ref": str(raw_e.get("parent_id") or raw_e.get("parent") or "").strip(),
            }
            e_obj.update(_extract_meta(raw_e))
            # VSM metrics stored neatly in tagged_values
            metrics = {k: raw_e[k] for k in ("lead_time", "cycle_time", "process_time", "pct_ca", "wait_time") if k in raw_e}
            if metrics:
                e_obj.setdefault("tagged_values", {}).update(metrics)
        else:
            continue
        elems_out.append(e_obj)
        el_by_key[e_obj["name"].lower()] = e_obj
        el_by_key[e_obj["id"].lower()] = e_obj

    for e in elems_out:
        pref = e.pop("parent_ref", "")
        if pref and pref.lower() in el_by_key:
            e["parent_id"] = el_by_key[pref.lower()]["id"]

    rels_out: list[dict[str, Any]] = []
    for raw_r in spec.get("relations") or []:
        if isinstance(raw_r, str):
            parsed = _parse_archimate_rel_shorthand(raw_r, el_by_key)
            if parsed:
                rels_out.append(parsed)
        elif isinstance(raw_r, dict):
            src = str(raw_r.get("source_id") or raw_r.get("source") or raw_r.get("from") or "").strip()
            tgt = str(raw_r.get("target_id") or raw_r.get("target") or raw_r.get("to") or "").strip()
            src_id = el_by_key[src.lower()]["id"] if src.lower() in el_by_key else src
            tgt_id = el_by_key[tgt.lower()]["id"] if tgt.lower() in el_by_key else tgt
            if not src_id or not tgt_id:
                continue
            r_obj = {
                "source_id": src_id,
                "target_id": tgt_id,
                "type": str(raw_r.get("type", "Association")).strip(),
                "label": str(raw_r.get("label", raw_r.get("name", ""))).strip(),
                "access_type": str(raw_r.get("access_type", "")).strip(),
                "strength": str(raw_r.get("strength", "")).strip(),
                "direction": str(raw_r.get("direction", "")).strip(),
            }
            r_obj.update(_extract_meta(raw_r))
            rels_out.append(r_obj)

    if is_vsm:
        _layout_vsm(elems_out, rels_out)
    else:
        _layout_archimate(elems_out)

    return {
        "type": "ArchiMateDiagram",
        "elements": elems_out,
        "relations": rels_out,
    }, warnings


def _parse_archimate_rel_shorthand(raw: str, el_by_key: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    s = raw.strip()
    if not s:
        return None
    rel_type = ""
    extra_param = ""
    tm = re.search(r"\[([^\]]+)\]\s*$", s)
    if tm:
        tag = tm.group(1).strip()
        s = s[:tm.start()].strip()
        if ":" in tag:
            rel_type, extra_param = [x.strip() for x in tag.split(":", 1)]
        else:
            rel_type = tag
    label = ""
    if ":" in s:
        left, right = s.rsplit(":", 1)
        if re.search(r"(--\|>|\*--|o--|-->|->|--|\.\.>)", left):
            s = left.strip()
            label = right.strip()

    m = re.match(r"^(.+?)\s*(--\|>|\*--|o--|-->|->|\.\.>|--) \s*(.+)$", s) or re.match(r"^(.+?)\s*(--\|>|\*--|o--|-->|->|\.\.>|--)\s*(.+)$", s)
    if not m:
        return None
    a, op, b = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
    if not rel_type:
        rel_type = {"--|>": "Realization", "*--": "Composition", "o--": "Aggregation", "..>": "Access", "->": "Serving", "-->": "Flow"}.get(op, "Association")
    src_id = el_by_key[a.lower()]["id"] if a.lower() in el_by_key else a
    tgt_id = el_by_key[b.lower()]["id"] if b.lower() in el_by_key else b
    out: dict[str, Any] = {"source_id": src_id, "target_id": tgt_id, "type": rel_type, "label": label}
    if rel_type.lower() == "access" and extra_param:
        out["access_type"] = extra_param
    elif rel_type.lower() == "influence" and extra_param:
        out["strength"] = extra_param
    return out


def _layout_archimate(elements: list[dict[str, Any]]) -> None:
    """Layered ArchiMate 3.x top-down grid (Motivation -> Strategy -> Business -> Application -> Technology -> Implementation)."""
    top_level = [e for e in elements if not e.get("parent_id")]
    children_by_parent: dict[str, list[dict[str, Any]]] = {}
    for e in elements:
        pid = e.get("parent_id")
        if pid:
            children_by_parent.setdefault(pid, []).append(e)

    layers: dict[int, list[dict[str, Any]]] = {}
    for e in top_level:
        rk = _ARCHIMATE_LAYER_ORDER.get(e.get("layer", "business"), 2)
        layers.setdefault(rk, []).append(e)

    curr_y = 60
    gap_x = 46
    gap_y = 74
    for rk in sorted(layers.keys()):
        row = layers[rk]
        # Compute each top-level box size (expanding containers to wrap children cleanly)
        dims: list[tuple[int, int]] = []
        for e in row:
            ch = children_by_parent.get(e["id"], [])
            if ch:
                cw = max(180, len(ch) * 185 + 36)
                ch_h = 138
                dims.append((cw, ch_h))
            else:
                w = max(165, min(225, len(e["name"]) * 8 + 44))
                dims.append((w, 66))
        total_w = sum(w for w, _ in dims) + gap_x * max(0, len(row) - 1)
        start_x = max(60, (1120 - total_w) // 2)
        cx = start_x
        row_h = max(h for _, h in dims)
        for e, (w, h) in zip(row, dims):
            e["x"], e["y"], e["w"], e["h"] = int(cx), int(curr_y), int(w), int(h)
            ch = children_by_parent.get(e["id"], [])
            if ch:
                sub_x = cx + 20
                for c in ch:
                    c["x"], c["y"], c["w"], c["h"] = int(sub_x), int(curr_y + 46), 160, 64
                    sub_x += 180
            cx += w + gap_x
        curr_y += row_h + gap_y


def _layout_vsm(elements: list[dict[str, Any]], relations: list[dict[str, Any]]) -> None:
    """Horizontal Value Stream chain with supporting capabilities/resources aligned underneath."""
    streams = [e for e in elements if "valuestream" in e.get("element_type", "").lower()]
    others = [e for e in elements if e not in streams]
    cx = 60
    for e in streams:
        w = max(175, min(230, len(e["name"]) * 8 + 44))
        e["x"], e["y"], e["w"], e["h"] = cx, 80, w, 72
        cx += w + 55
    cx2 = 60
    for e in others:
        w = max(165, min(220, len(e["name"]) * 8 + 40))
        e["x"], e["y"], e["w"], e["h"] = cx2, 235, w, 66
        cx2 += w + 48


# ---------------------------------------------------------
# 3. EPC Parser, Linter (Event <-> Function) & Layout
# ---------------------------------------------------------

def parse_epc_spec(spec: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    nodes_out: list[dict[str, Any]] = []
    n_by_key: dict[str, dict[str, Any]] = {}
    for idx, raw_n in enumerate(spec.get("nodes") or []):
        if isinstance(raw_n, str):
            s = raw_n.strip()
            kind = "event"
            tm = re.search(r"\[([^\]]+)\]", s)
            if tm:
                kind = tm.group(1).strip().lower().replace("-", "_").replace(" ", "_")
                s = (s[:tm.start()] + s[tm.end():]).strip()
            n_obj: dict[str, Any] = {"id": _slug_id("epc", s, idx), "name": s, "kind": kind}
        elif isinstance(raw_n, dict):
            nname = str(raw_n.get("name", f"Node {idx + 1}")).strip()
            n_obj = {
                "id": str(raw_n.get("id") or _slug_id("epc", nname, idx)),
                "name": nname,
                "kind": str(raw_n.get("kind", raw_n.get("type", "event"))).strip().lower(),
            }
            n_obj.update(_extract_meta(raw_n))
        else:
            continue
        nodes_out.append(n_obj)
        n_by_key[n_obj["name"].lower()] = n_obj
        n_by_key[n_obj["id"].lower()] = n_obj

    flows_out: list[dict[str, Any]] = []
    for raw_f in spec.get("flows") or spec.get("relations") or []:
        if isinstance(raw_f, str):
            s = raw_f.strip()
            ftype = "control"
            tm = re.search(r"\[([^\]]+)\]\s*$", s)
            if tm:
                ftype = tm.group(1).strip().lower()
                s = s[:tm.start()].strip()
            tokens = re.split(r"\s*(->|\.\.>|--)\s*", s)
            for i in range(0, len(tokens) - 2, 2):
                a, op, b = tokens[i].strip(), tokens[i + 1].strip(), tokens[i + 2].strip()
                t = ftype
                if t == "control":
                    if op == "..>":
                        t = "info"
                    elif op == "--":
                        t = "org"
                src_id = n_by_key[a.lower()]["id"] if a.lower() in n_by_key else a
                tgt_id = n_by_key[b.lower()]["id"] if b.lower() in n_by_key else b
                flows_out.append({"source_id": src_id, "target_id": tgt_id, "type": t, "label": ""})
        elif isinstance(raw_f, dict):
            src = str(raw_f.get("source_id") or raw_f.get("source") or raw_f.get("from") or "").strip()
            tgt = str(raw_f.get("target_id") or raw_f.get("target") or raw_f.get("to") or "").strip()
            src_id = n_by_key[src.lower()]["id"] if src.lower() in n_by_key else src
            tgt_id = n_by_key[tgt.lower()]["id"] if tgt.lower() in n_by_key else tgt
            flows_out.append({
                "source_id": src_id,
                "target_id": tgt_id,
                "type": str(raw_f.get("type", "control")).strip().lower(),
                "label": str(raw_f.get("label", "")).strip(),
            })

    # EPC Linter: strict Event <-> Function alternation on ControlFlow
    warnings: list[str] = []
    id_map = {n["id"]: n for n in nodes_out}
    for fl in flows_out:
        if fl["type"] == "control":
            sk = id_map.get(fl["source_id"], {}).get("kind", "")
            tk = id_map.get(fl["target_id"], {}).get("kind", "")
            if sk == "event" and tk == "event":
                warnings.append(f"EPC rule violation: direct Event -> Event ('{id_map[fl['source_id']]['name']}' -> '{id_map[fl['target_id']]['name']}')")
            elif sk == "function" and tk == "function":
                warnings.append(f"EPC rule violation: direct Function -> Function ('{id_map[fl['source_id']]['name']}' -> '{id_map[fl['target_id']]['name']}')")

    # Vertical main spine + side-attached roles/org_units (left) & systems/info (right)
    main_kinds = {"event", "function", "and", "or", "xor", "process_path"}
    spine = [n for n in nodes_out if n["kind"] in main_kinds]
    left_side = [n for n in nodes_out if n["kind"] in ("org_unit", "orgunit", "organization", "role")]
    right_side = [n for n in nodes_out if n["kind"] in ("system", "it_system", "info", "info_resource", "document")]

    cy = 60
    for n in spine:
        is_op = n["kind"] in ("and", "or", "xor")
        w, h = (40, 40) if is_op else (max(175, min(230, len(n["name"]) * 8 + 40)), 58)
        n["x"], n["y"], n["w"], n["h"] = 400 - w // 2, cy, w, h
        cy += h + 52

    # Align side nodes next to their connected spine function if possible
    for side_nodes, sx in ((left_side, 60), (right_side, 620)):
        used_ys: list[int] = []
        for idx, sn in enumerate(side_nodes):
            target_y = 60 + idx * 100
            for fl in flows_out:
                other = fl["target_id"] if fl["source_id"] == sn["id"] else (fl["source_id"] if fl["target_id"] == sn["id"] else "")
                if other in id_map and "y" in id_map[other]:
                    target_y = id_map[other]["y"]
                    break
            while any(abs(target_y - uy) < 76 for uy in used_ys):
                target_y += 82
            used_ys.append(target_y)
            sn["x"], sn["y"], sn["w"], sn["h"] = sx, target_y, 170, 56

    return {"type": "EPCDiagram", "nodes": nodes_out, "flows": flows_out}, warnings


# ---------------------------------------------------------
# 4. Process Map Parser & Horizontal Value-Chain Layout
# ---------------------------------------------------------

def parse_process_map_spec(spec: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    procs_out: list[dict[str, Any]] = []
    p_by_key: dict[str, dict[str, Any]] = {}
    for idx, raw_p in enumerate(spec.get("processes") or []):
        if isinstance(raw_p, str):
            s = raw_p.strip()
            parent = ""
            am = re.search(r"@([^@\[]+)$", s)
            if am:
                parent = am.group(1).strip()
                s = s[:am.start()].strip()
            band = "core"
            tm = re.search(r"\[([^\]]+)\]", s)
            if tm:
                band = tm.group(1).strip().lower()
                s = (s[:tm.start()] + s[tm.end():]).strip()
            p_obj: dict[str, Any] = {"id": _slug_id("pm", s, idx), "name": s, "band": band, "parent_ref": parent}
        elif isinstance(raw_p, dict):
            pname = str(raw_p.get("name", f"Process {idx + 1}")).strip()
            p_obj = {
                "id": str(raw_p.get("id") or _slug_id("pm", pname, idx)),
                "name": pname,
                "band": str(raw_p.get("band", raw_p.get("category", "core"))).strip().lower(),
                "parent_ref": str(raw_p.get("parent_id") or raw_p.get("parent") or "").strip(),
            }
            p_obj.update(_extract_meta(raw_p))
        else:
            continue
        procs_out.append(p_obj)
        p_by_key[p_obj["name"].lower()] = p_obj
        p_by_key[p_obj["id"].lower()] = p_obj

    for p in procs_out:
        pref = p.pop("parent_ref", "")
        if pref and pref.lower() in p_by_key:
            p["parent_id"] = p_by_key[pref.lower()]["id"]

    links_out: list[dict[str, Any]] = []
    for raw_l in spec.get("links") or spec.get("relations") or []:
        if isinstance(raw_l, str):
            parts = [x.strip() for x in raw_l.split("->") if x.strip()]
            for i in range(len(parts) - 1):
                a, b = parts[i], parts[i + 1]
                links_out.append({
                    "source_id": p_by_key[a.lower()]["id"] if a.lower() in p_by_key else a,
                    "target_id": p_by_key[b.lower()]["id"] if b.lower() in p_by_key else b,
                    "label": "",
                })
        elif isinstance(raw_l, dict):
            src = str(raw_l.get("source_id") or raw_l.get("source") or raw_l.get("from") or "").strip()
            tgt = str(raw_l.get("target_id") or raw_l.get("target") or raw_l.get("to") or "").strip()
            links_out.append({
                "source_id": p_by_key[src.lower()]["id"] if src.lower() in p_by_key else src,
                "target_id": p_by_key[tgt.lower()]["id"] if tgt.lower() in p_by_key else tgt,
                "label": str(raw_l.get("label", "")).strip(),
            })

    band_order = {"management": 0, "core": 1, "support": 2}
    grouped: dict[int, list[dict[str, Any]]] = {}
    for p in procs_out:
        if not p.get("parent_id"):
            grouped.setdefault(band_order.get(p.get("band", "core"), 1), []).append(p)

    cy = 60
    for b in sorted(grouped.keys()):
        cx = 70
        for p in grouped[b]:
            w = max(185, min(240, len(p["name"]) * 8 + 48))
            p["x"], p["y"], p["w"], p["h"] = cx, cy, w, 74
            cx += w + 64
        cy += 140

    out = {"type": "ProcessMapDiagram", "processes": procs_out, "links": links_out}
    if "show_as_oval" in spec:
        out["show_as_oval"] = bool(spec["show_as_oval"])
    return out, []


# ---------------------------------------------------------
# 5. Organization Chart Parser, Cycle Linter & Tree Layout
# ---------------------------------------------------------

def parse_org_chart_spec(spec: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    units_out: list[dict[str, Any]] = []
    u_by_key: dict[str, dict[str, Any]] = {}

    for idx, raw_u in enumerate(spec.get("units") or []):
        if isinstance(raw_u, str):
            s = raw_u.strip()
            parent = ""
            am = re.search(r"@([^@\[]+)$", s)
            if am:
                parent = am.group(1).strip()
                s = s[:am.start()].strip()
            role = ""
            tm = re.search(r"\[([^\]]+)\]", s)
            if tm:
                role = tm.group(1).strip()
                s = (s[:tm.start()] + s[tm.end():]).strip()
            u_obj: dict[str, Any] = {"id": _slug_id("oc", s, idx), "name": s, "role": role, "parent_ref": parent}
        elif isinstance(raw_u, dict):
            uname = str(raw_u.get("name", f"Unit {idx + 1}")).strip()
            u_obj = {
                "id": str(raw_u.get("id") or _slug_id("oc", uname, idx)),
                "name": uname,
                "role": str(raw_u.get("role", raw_u.get("title", ""))).strip(),
                "parent_ref": str(raw_u.get("parent_id") or raw_u.get("parent") or raw_u.get("reports_to") or "").strip(),
            }
            u_obj.update(_extract_meta(raw_u))
        else:
            continue
        units_out.append(u_obj)
        u_by_key[u_obj["name"].lower()] = u_obj
        u_by_key[u_obj["id"].lower()] = u_obj

    for u in units_out:
        pref = u.pop("parent_ref", "")
        if pref and pref.lower() in u_by_key:
            u["parent_id"] = u_by_key[pref.lower()]["id"]

    # Detect cycles
    warnings: list[str] = []
    parent_map = {u["id"]: u.get("parent_id", "") for u in units_out}
    for u in units_out:
        seen = {u["id"]}
        cur = parent_map.get(u["id"], "")
        while cur:
            if cur in seen:
                warnings.append(f"OrgChart rule violation: cycle detected involving '{u['name']}'")
                u["parent_id"] = ""
                parent_map[u["id"]] = ""
                break
            seen.add(cur)
            cur = parent_map.get(cur, "")

    # Balanced top-down tree layout
    children: dict[str, list[dict[str, Any]]] = {u["id"]: [] for u in units_out}
    roots: list[dict[str, Any]] = []
    for u in units_out:
        pid = u.get("parent_id", "")
        if pid and pid in children:
            children[pid].append(u)
        else:
            roots.append(u)

    box_w, box_h, gap_x, gap_y = 180, 66, 44, 72

    def _subtree_w(uid: str) -> int:
        ch = children.get(uid, [])
        if not ch:
            return box_w
        return max(box_w, sum(_subtree_w(c["id"]) for c in ch) + gap_x * (len(ch) - 1))

    def _place(u: dict[str, Any], left_x: int, depth: int) -> None:
        sw = _subtree_w(u["id"])
        u["x"] = int(left_x + (sw - box_w) // 2)
        u["y"] = int(60 + depth * (box_h + gap_y))
        u["w"] = box_w
        u["h"] = box_h
        cx = left_x
        for c in children.get(u["id"], []):
            cw = _subtree_w(c["id"])
            _place(c, cx, depth + 1)
            cx += cw + gap_x

    cur_x = 60
    for r in roots:
        rw = _subtree_w(r["id"])
        _place(r, cur_x, 0)
        cur_x += rw + 70

    return {"type": "OrganizationChart", "units": units_out, "links": []}, warnings


# ---------------------------------------------------------
# 6. Decision Model Parser & Bottom-Up Tree Layout
# ---------------------------------------------------------

def parse_decision_model_spec(spec: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    decisions_out: list[dict[str, Any]] = []
    families_out: list[dict[str, Any]] = []
    by_key: dict[str, dict[str, Any]] = {}

    for idx, raw_d in enumerate(spec.get("decisions") or []):
        if isinstance(raw_d, str):
            dname = raw_d.strip()
            d_obj: dict[str, Any] = {"id": _slug_id("dec", dname, idx), "name": dname}
        elif isinstance(raw_d, dict):
            dname = str(raw_d.get("name", f"Decision {idx + 1}")).strip()
            d_obj = {"id": str(raw_d.get("id") or _slug_id("dec", dname, idx)), "name": dname}
            d_obj.update(_extract_meta(raw_d))
        else:
            continue
        decisions_out.append(d_obj)
        by_key[d_obj["name"].lower()] = d_obj
        by_key[d_obj["id"].lower()] = d_obj

    for idx, raw_rf in enumerate(spec.get("rule_families") or []):
        if isinstance(raw_rf, str):
            s = raw_rf.strip()
            conds, concs = [], []
            if ":" in s:
                rname, rest = [x.strip() for x in s.split(":", 1)]
                if "=>" in rest:
                    c_part, k_part = rest.split("=>", 1)
                    conds = [x.strip() for x in c_part.split(",") if x.strip()]
                    concs = [x.strip() for x in k_part.split(",") if x.strip()]
                else:
                    conds = [x.strip() for x in rest.split(",") if x.strip()]
            else:
                rname = s
            rf_obj: dict[str, Any] = {
                "id": _slug_id("rf", rname, idx),
                "name": rname,
                "conditions": conds,
                "conclusions": concs,
            }
        elif isinstance(raw_rf, dict):
            rname = str(raw_rf.get("name", f"Rule Family {idx + 1}")).strip()
            rf_obj = {
                "id": str(raw_rf.get("id") or _slug_id("rf", rname, idx)),
                "name": rname,
                "conditions": list(raw_rf.get("conditions") or []),
                "conclusions": list(raw_rf.get("conclusions") or []),
            }
            rf_obj.update(_extract_meta(raw_rf))
        else:
            continue
        families_out.append(rf_obj)
        by_key[rf_obj["name"].lower()] = rf_obj
        by_key[rf_obj["id"].lower()] = rf_obj

    rels_out: list[dict[str, Any]] = []
    for raw_r in spec.get("relations") or []:
        if isinstance(raw_r, str):
            s = raw_r.strip()
            rtype = "influence"
            tm = re.search(r"\[([^\]]+)\]\s*$", s)
            if tm:
                rtype = tm.group(1).strip().lower()
                s = s[:tm.start()].strip()
            m = re.match(r"^(.+?)\s*->\s*(.+)$", s)
            if m:
                a, b = m.group(1).strip(), m.group(2).strip()
                rels_out.append({
                    "source_id": by_key[a.lower()]["id"] if a.lower() in by_key else a,
                    "target_id": by_key[b.lower()]["id"] if b.lower() in by_key else b,
                    "type": rtype,
                    "label": "",
                })
        elif isinstance(raw_r, dict):
            src = str(raw_r.get("source_id") or raw_r.get("source") or raw_r.get("from") or "").strip()
            tgt = str(raw_r.get("target_id") or raw_r.get("target") or raw_r.get("to") or "").strip()
            rels_out.append({
                "source_id": by_key[src.lower()]["id"] if src.lower() in by_key else src,
                "target_id": by_key[tgt.lower()]["id"] if tgt.lower() in by_key else tgt,
                "type": str(raw_r.get("type", "influence")).strip().lower(),
                "label": str(raw_r.get("label", "")).strip(),
            })

    # Layout: Business Decisions on top row, Rule Families on bottom row
    cx = 80
    for d in decisions_out:
        w = max(210, min(260, len(d["name"]) * 8 + 50))
        d["x"], d["y"], d["w"], d["h"] = cx, 60, w, 72
        cx += w + 64
    cx = 80
    for rf in families_out:
        w = max(220, min(280, len(rf["name"]) * 8 + 56))
        h = max(92, 54 + 20 * max(len(rf["conditions"]), len(rf["conclusions"]), 1))
        rf["x"], rf["y"], rf["w"], rf["h"] = cx, 220, w, h
        cx += w + 64

    return {
        "type": "DecisionModelDiagram",
        "decisions": decisions_out,
        "rule_families": families_out,
        "relations": rels_out,
    }, []


# ---------------------------------------------------------
# 7. Decision Table Parser
# ---------------------------------------------------------

def parse_decision_table_spec(spec: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    conditions = [str(c).strip() for c in (spec.get("conditions") or []) if str(c).strip()]
    actions = [str(a).strip() for a in (spec.get("actions") or []) if str(a).strip()]
    rules_out: list[dict[str, Any]] = []

    for idx, raw_r in enumerate(spec.get("rules") or []):
        if isinstance(raw_r, str):
            s = raw_r.strip()
            rname = f"R{idx + 1}"
            if ":" in s and "=>" in s and s.index(":") < s.index("=>"):
                rname, s = [x.strip() for x in s.split(":", 1)]
            if "=>" in s:
                left, right = s.split("=>", 1)
                when_vals = [x.strip() for x in left.split("|")]
                then_vals = [x.strip() for x in right.split("|")]
            else:
                when_vals = [x.strip() for x in s.split("|")]
                then_vals = []
            rules_out.append({"name": rname, "when": when_vals, "then": then_vals})
        elif isinstance(raw_r, dict):
            rules_out.append({
                "name": str(raw_r.get("name", f"R{idx + 1}")).strip(),
                "when": [str(x).strip() for x in (raw_r.get("when") or raw_r.get("conditions") or [])],
                "then": [str(x).strip() for x in (raw_r.get("then") or raw_r.get("actions") or [])],
            })

    return {
        "type": "DTBDecisionTableEditorDiagram",
        "conditions": conditions,
        "actions": actions,
        "rules": rules_out,
    }, []


# ---------------------------------------------------------
# 8. Business Motivation Model & Business Rules Parser + Layout
# ---------------------------------------------------------

def parse_bmm_spec(spec: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    elems_out: list[dict[str, Any]] = []
    rules_out: list[dict[str, Any]] = []
    by_key: dict[str, dict[str, Any]] = {}

    for idx, raw_e in enumerate(spec.get("elements") or []):
        if isinstance(raw_e, str):
            s = raw_e.strip()
            etype = "Goal"
            tm = re.search(r"\[([^\]]+)\]", s)
            if tm:
                etype = tm.group(1).strip().replace(" ", "")
                s = (s[:tm.start()] + s[tm.end():]).strip()
            e_obj: dict[str, Any] = {"id": _slug_id("bmm", s, idx), "name": s, "element_type": etype}
        elif isinstance(raw_e, dict):
            ename = str(raw_e.get("name", f"Item {idx + 1}")).strip()
            e_obj = {
                "id": str(raw_e.get("id") or _slug_id("bmm", ename, idx)),
                "name": ename,
                "element_type": str(raw_e.get("element_type", raw_e.get("type", "Goal"))).strip(),
                "rule_text": str(raw_e.get("rule_text", "")).strip(),
            }
            e_obj.update(_extract_meta(raw_e))
        else:
            continue
        elems_out.append(e_obj)
        by_key[e_obj["name"].lower()] = e_obj
        by_key[e_obj["id"].lower()] = e_obj

    for idx, raw_r in enumerate(spec.get("rules") or []):
        if isinstance(raw_r, str):
            s = raw_r.strip()
            if ":" in s:
                rname, rtext = [x.strip() for x in s.split(":", 1)]
            else:
                rname, rtext = f"BR-{idx + 1:02d}", s
            r_obj: dict[str, Any] = {"id": _slug_id("br", rname, idx), "name": rname, "rule_text": rtext}
        elif isinstance(raw_r, dict):
            rname = str(raw_r.get("name", f"BR-{idx + 1:02d}")).strip()
            r_obj = {
                "id": str(raw_r.get("id") or _slug_id("br", rname, idx)),
                "name": rname,
                "rule_text": str(raw_r.get("rule_text", raw_r.get("text", rname))).strip(),
            }
            r_obj.update(_extract_meta(raw_r))
        else:
            continue
        rules_out.append(r_obj)
        by_key[r_obj["name"].lower()] = r_obj
        by_key[r_obj["id"].lower()] = r_obj

    rels_out: list[dict[str, Any]] = []
    for raw_rel in spec.get("relations") or []:
        if isinstance(raw_rel, str):
            s = raw_rel.strip()
            label = ""
            if ":" in s:
                left, right = s.rsplit(":", 1)
                if "->" in left or "--" in left:
                    s, label = left.strip(), right.strip()
            m = re.match(r"^(.+?)\s*(?:->|--)\s*(.+)$", s)
            if m:
                a, b = m.group(1).strip(), m.group(2).strip()
                rels_out.append({
                    "source_id": by_key[a.lower()]["id"] if a.lower() in by_key else a,
                    "target_id": by_key[b.lower()]["id"] if b.lower() in by_key else b,
                    "type": "relationship",
                    "label": label,
                })
        elif isinstance(raw_rel, dict):
            src = str(raw_rel.get("source_id") or raw_rel.get("source") or raw_rel.get("from") or "").strip()
            tgt = str(raw_rel.get("target_id") or raw_rel.get("target") or raw_rel.get("to") or "").strip()
            rels_out.append({
                "source_id": by_key[src.lower()]["id"] if src.lower() in by_key else src,
                "target_id": by_key[tgt.lower()]["id"] if tgt.lower() in by_key else tgt,
                "type": str(raw_rel.get("type", "relationship")).strip().lower(),
                "label": str(raw_rel.get("label", "")).strip(),
            })

    # 3-column BMM layout: Ends (left) | Means & Rules (center) | Influencers & Assessments (right)
    ends_types = {"vision", "goal", "objective", "end"}
    means_types = {"mission", "strategy", "tactic", "businesspolicy", "policy", "businessrule", "rule", "businessprocess", "process"}
    cols: list[list[dict[str, Any]]] = [[], [], []]
    for e in elems_out:
        t = e["element_type"].lower().replace("bmm", "")
        if t in ends_types:
            cols[0].append(e)
        elif t in means_types:
            cols[1].append(e)
        else:
            cols[2].append(e)
    cols[1].extend(rules_out)

    col_xs = [60, 390, 720]
    for c_idx, col_items in enumerate(cols):
        cy = 60
        for item in col_items:
            w = max(220, min(270, len(item["name"]) * 8 + 56))
            item["x"], item["y"], item["w"], item["h"] = col_xs[c_idx], cy, w, 68
            cy += 108

    return {
        "type": "BusinessMotivationModelDiagram",
        "elements": elems_out,
        "rules": rules_out,
        "relations": rels_out,
    }, []


# ---------------------------------------------------------
# Unified Dispatcher & Blueprints
# ---------------------------------------------------------

def parse_business_spec(canonical_type: str, raw_dtype: str, spec: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    norm = (raw_dtype or "").strip().lower().replace("-", "_").replace(" ", "_")
    if canonical_type == "BusinessProcessDiagram":
        return parse_bpmn_spec(spec)
    if canonical_type == "ArchiMateDiagram":
        return parse_archimate_spec(spec, is_vsm=(norm in ("vsm", "value_stream", "value_stream_map")))
    if canonical_type == "EPCDiagram":
        return parse_epc_spec(spec)
    if canonical_type == "ProcessMapDiagram":
        return parse_process_map_spec(spec)
    if canonical_type == "OrganizationChart":
        return parse_org_chart_spec(spec)
    if canonical_type == "DecisionModelDiagram":
        return parse_decision_model_spec(spec)
    if canonical_type == "DTBDecisionTableEditorDiagram":
        return parse_decision_table_spec(spec)
    if canonical_type == "BusinessMotivationModelDiagram":
        return parse_bmm_spec(spec)
    raise ValueError(f"Unsupported Business Design type: {canonical_type}")


BUSINESS_BLUEPRINTS: dict[str, dict[str, Any]] = {
    "bpmn": {
        "diagram_type": "bpmn",
        "diagram_name": "Order Fulfillment Process (BPMN 2.0)",
        "spec": {
            "pools": [
                "Customer [blackbox]",
                {"name": "Company", "lanes": ["Sales", "Warehouse"]},
            ],
            "nodes": [
                "Order Received [start:message] @Sales",
                "Validate Order [service] @Sales",
                "In Stock? [xor] @Sales",
                "Pack & Ship [user] @Warehouse",
                "Notify Backorder [send] @Sales",
                "Order Shipped [end:message] @Warehouse",
                "Backorder Sent [end] @Sales",
            ],
            "flows": [
                "Customer ==> Order Received : Order Request",
                "Order Received -> Validate Order -> In Stock?",
                "In Stock? -> Pack & Ship [yes]",
                "In Stock? -> Notify Backorder [no / default]",
                "Pack & Ship -> Order Shipped ==> Customer : Tracking Info",
                "Notify Backorder -> Backorder Sent",
            ],
        },
    },
    "archimate": {
        "diagram_type": "archimate",
        "diagram_name": "Enterprise Architecture (ArchiMate 3.x)",
        "spec": {
            "elements": [
                "Reduce Payout Errors [Goal]",
                "Dividend Accounting [Capability]",
                "Accountant [BusinessActor]",
                "Dividend Payout Process [BusinessProcess]",
                "Dividend Operations API [ApplicationService]",
                "ASP.NET Core Backend [ApplicationComponent]",
                "PostgreSQL 16 [SystemSoftware]",
                "Application Server [Node]",
            ],
            "relations": [
                "Dividend Accounting --|> Reduce Payout Errors [Realization]",
                "Dividend Payout Process --|> Dividend Accounting [Realization]",
                "Accountant -> Dividend Payout Process [Assignment]",
                "Dividend Operations API -> Dividend Payout Process [Serving]",
                "ASP.NET Core Backend --|> Dividend Operations API [Realization]",
                "PostgreSQL 16 -> ASP.NET Core Backend [Serving]",
                "Application Server *-- PostgreSQL 16 [Composition]",
            ],
        },
    },
    "vsm": {
        "diagram_type": "vsm",
        "diagram_name": "Dividend Payout Value Stream",
        "spec": {
            "elements": [
                {"name": "1. Profit Approval", "element_type": "ValueStream", "lead_time": "2d", "cycle_time": "1h"},
                {"name": "2. Tax Calculation", "element_type": "ValueStream", "lead_time": "15m", "cycle_time": "2m"},
                {"name": "3. Bank Payout", "element_type": "ValueStream", "lead_time": "4h", "cycle_time": "10m"},
                {"name": "4. Audit & Reporting", "element_type": "ValueStream", "lead_time": "5m", "cycle_time": "1m"},
                "Tax Compliance [Capability]",
                "Automated Ledger [Capability]",
            ],
            "relations": [
                "1. Profit Approval -> 2. Tax Calculation [Flow]",
                "2. Tax Calculation -> 3. Bank Payout [Flow]",
                "3. Bank Payout -> 4. Audit & Reporting [Flow]",
                "Tax Compliance -> 2. Tax Calculation [Serving]",
                "Automated Ledger -> 4. Audit & Reporting [Serving]",
            ],
        },
    },
    "epc": {
        "diagram_type": "epc",
        "diagram_name": "Dividend Accrual (EPC)",
        "spec": {
            "nodes": [
                "Board Resolution Issued [event]",
                "Calculate Dividend & NDFL [function]",
                "Balance Check [xor]",
                "Post Journal Entries [function]",
                "Dividend Accrued [event]",
                "Accountant [role]",
                "Accounting API [system]",
            ],
            "flows": [
                "Board Resolution Issued -> Calculate Dividend & NDFL -> Balance Check -> Post Journal Entries -> Dividend Accrued",
                "Accountant -- Calculate Dividend & NDFL [org]",
                "Accounting API ..> Post Journal Entries [info]",
            ],
        },
    },
    "process_map": {
        "diagram_type": "process_map",
        "diagram_name": "Enterprise Process Map",
        "spec": {
            "processes": [
                "Financial Governance [management]",
                "Compliance & Audit [management]",
                "Dividend Accrual [core]",
                "Tax Withholding [core]",
                "Bank Payout [core]",
                "IT Operations [support]",
                "Identity & Access [support]",
            ],
            "links": [
                "Dividend Accrual -> Tax Withholding -> Bank Payout",
            ],
        },
    },
    "org_chart": {
        "diagram_type": "org_chart",
        "diagram_name": "Company Organization Chart",
        "spec": {
            "units": [
                "Director [Executive]",
                "Chief Accountant [Finance] @Director",
                "CTO [Engineering] @Director",
                "Payroll & Dividends @Chief Accountant",
                "Audit & Reporting @Chief Accountant",
                "Backend Team @CTO",
                "Frontend Team @CTO",
            ],
        },
    },
    "decision_model": {
        "diagram_type": "decision_model",
        "diagram_name": "Dividend Payout Decision Model",
        "spec": {
            "decisions": ["Approve Dividend Payout", "Determine NDFL Tax Rate"],
            "rule_families": [
                "Tax Rate Rules : Tax Residency, Annual Income => NDFL Rate",
                "Payout Eligibility : Retained Profit, Chronology => Approved",
            ],
            "relations": [
                "Tax Rate Rules -> Determine NDFL Tax Rate [rule_family]",
                "Determine NDFL Tax Rate -> Approve Dividend Payout [influence]",
                "Payout Eligibility -> Approve Dividend Payout [rule_family]",
            ],
        },
    },
    "decision_table": {
        "diagram_type": "decision_table",
        "diagram_name": "NDFL Dividend Tax Decision Table",
        "spec": {
            "conditions": ["Tax Residency", "Annual Income > 5M RUB", "Profit Available"],
            "actions": ["NDFL Rate", "Payout Status"],
            "rules": [
                "R1: Resident | No | Yes => 13% | Approve",
                "R2: Resident | Yes | Yes => 15% | Approve",
                "R3: Non-Resident | Any | Yes => 15% | Approve",
                "R4: Any | Any | No => N/A | Reject",
            ],
        },
    },
    "bmm": {
        "diagram_type": "bmm",
        "diagram_name": "Dividend Automation Motivation Model (BMM)",
        "spec": {
            "elements": [
                "Zero-Error Dividend Accounting [Vision]",
                "100% Tax & Audit Compliance [Goal]",
                "Sub-2s Report Generation [Objective]",
                "Automate Account 75.2 Settlements [Mission]",
                "3-Tier Web Accounting Platform [Strategy]",
                "PostgreSQL ACID Journal Postings [Tactic]",
                "Strict Role-Based Access Policy [Policy]",
                "RF Tax Code Art. 214 & 224 [ExternalInfluencer]",
                "Manual Spreadsheet Error Risk [Risk]",
            ],
            "rules": [
                "BR-01: Payout cannot be posted before dividend accrual date",
                "BR-02: Sum of all founder shares must not exceed 100%",
            ],
            "relations": [
                "Automate Account 75.2 Settlements -> Zero-Error Dividend Accounting : realizes",
                "3-Tier Web Accounting Platform -> 100% Tax & Audit Compliance : achieves",
                "PostgreSQL ACID Journal Postings -> Sub-2s Report Generation : supports",
                "BR-01 -> Strict Role-Based Access Policy : enforces",
                "RF Tax Code Art. 214 & 224 -> 100% Tax & Audit Compliance : governs",
            ],
        },
    },
}
BUSINESS_BLUEPRINTS["business_rules"] = BUSINESS_BLUEPRINTS["bmm"]
