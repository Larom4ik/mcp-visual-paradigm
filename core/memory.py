"""Persistent Architecture Knowledge Graph and User Style Memory.

Provides two token-efficient memory layers:
1. StyleProfile (global ~/.vp-mcp/style_profile.json with optional project override):
   Remembers user diagram conventions (language, SQL dialect, connector style, package
   layout, custom rules) and can learn them directly from an open Visual Paradigm diagram.
2. ArchitectureKnowledgeGraph (.vp-mcp/architecture_graph.json):
   Maintains a unified cross-diagram entity & relationship graph across all 8 UML/ERD
   diagram types, infers cross-diagram bridges (e.g. Table <-> Class <-> Component),
   and supports impact analysis and drift detection.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from core.state import ProjectState


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _norm_key(name: str) -> str:
    return re.sub(r"[^a-z0-9а-яё]+", "_", (name or "").strip().lower()).strip("_")


def _has_cyrillic(text: str) -> bool:
    return bool(re.search(r"[а-яА-ЯёЁ]", text or ""))


def _stem_tokens(name: str) -> set[str]:
    tokens: set[str] = set()
    # Split camelCase / PascalCase / snake_case / spaces
    spaced = re.sub(r"([a-zа-яё])([A-ZА-ЯЁ])", r"\1 \2", name or "")
    for tok in re.split(r"[^a-zA-Z0-9а-яА-ЯёЁ]+", spaced.lower()):
        if len(tok) < 3 or tok in ("dto", "model", "entity", "table", "service", "controller", "impl", "base", "id"):
            continue
        # Basic singularization / Russian declension stem
        if len(tok) >= 5:
            tokens.add(tok[: min(5, len(tok) - 1)])
        else:
            tokens.add(tok.rstrip("s"))
    return tokens


# ---------------------------------------------------------
# 1. User Style Memory
# ---------------------------------------------------------

DEFAULT_STYLE: dict[str, Any] = {
    "language": "auto",
    "db_dialect": "postgresql",
    "connector_style": "rectilinear",
    "layout_mode": "auto",
    "package_layout": "vertical_compact",
    "prefer_usage_stereotype": True,
    "naming_conventions": {
        "tables": "auto",
        "classes": "PascalCase",
    },
    "custom_rules": [],
    "updated_at": "",
}


class StyleMemory:
    """Loads, updates, and learns user diagram styling preferences."""

    def __init__(self, project_dir: Optional[str] = None) -> None:
        self.project_dir = Path(project_dir) if project_dir else Path.cwd()
        self.global_path = Path.home() / ".vp-mcp" / "style_profile.json"
        self.project_path = self.project_dir / ".vp-mcp" / "style_profile.json"

    def _active_read_path(self) -> Optional[Path]:
        if self.project_path.exists():
            return self.project_path
        if self.global_path.exists():
            return self.global_path
        return None

    def load(self) -> dict[str, Any]:
        data = json.loads(json.dumps(DEFAULT_STYLE))
        path = self._active_read_path()
        if path and path.exists():
            try:
                stored = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(stored, dict):
                    for k, v in stored.items():
                        if k == "naming_conventions" and isinstance(v, dict):
                            data["naming_conventions"].update(v)
                        elif k == "custom_rules" and isinstance(v, list):
                            data["custom_rules"] = [str(r).strip() for r in v if str(r).strip()]
                        else:
                            data[k] = v
            except (OSError, json.JSONDecodeError):
                pass
        return data

    def save(self, profile: dict[str, Any], scope: str = "global") -> Path:
        target = self.project_path if scope == "project" else self.global_path
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.loads(json.dumps(DEFAULT_STYLE))
        payload.update(profile)
        payload["updated_at"] = _utc_now()
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return target

    def update(self, patch: dict[str, Any], scope: str = "global") -> dict[str, Any]:
        current = self.load()
        for k, v in patch.items():
            if k == "add_rule" and v:
                rule = str(v).strip()
                if rule and rule not in current["custom_rules"]:
                    current["custom_rules"].append(rule)
            elif k == "remove_rule" and v:
                needle = str(v).strip().lower()
                current["custom_rules"] = [r for r in current["custom_rules"] if needle not in r.lower()]
            elif k == "custom_rules" and isinstance(v, list):
                current["custom_rules"] = [str(r).strip() for r in v if str(r).strip()]
            elif k == "naming_conventions" and isinstance(v, dict):
                current["naming_conventions"].update(v)
            elif k in DEFAULT_STYLE and v is not None:
                current[k] = v
        self.save(current, scope=scope)
        return current

    def learn_from_vp_project(self, vp_data: dict[str, Any], scope: str = "global") -> tuple[dict[str, Any], list[str]]:
        """Infer user conventions from live Visual Paradigm diagrams."""
        diagrams = vp_data.get("diagrams", []) if isinstance(vp_data, dict) else []
        if not diagrams:
            return self.load(), ["No diagrams open in Visual Paradigm to learn from."]

        findings: list[str] = []
        all_names: list[str] = []
        table_names: list[str] = []
        class_names: list[str] = []
        col_types: list[str] = []
        usage_count = 0
        dep_count = 0
        vertical_pkgs = 0
        wide_pkgs = 0

        for diag in diagrams:
            shapes = diag.get("shapes", [])
            conns = diag.get("connectors", [])
            for s in shapes:
                name = str(s.get("name", "")).strip()
                stype = str(s.get("type", ""))
                if name:
                    all_names.append(name)
                if "DBTable" in stype or "Table" in stype:
                    if name:
                        table_names.append(name)
                    for col in s.get("columns", []):
                        ct = str(col.get("type", "")).lower()
                        if ct:
                            col_types.append(ct)
                elif stype == "Class":
                    if name:
                        class_names.append(name)
                elif stype == "Package":
                    w = int(s.get("w") or 0)
                    h = int(s.get("h") or 0)
                    if w > 0 and h > 0:
                        if h >= w:
                            vertical_pkgs += 1
                        else:
                            wide_pkgs += 1
            for c in conns:
                ct = str(c.get("type", "")).lower()
                if "usage" in ct:
                    usage_count += 1
                elif "dependency" in ct:
                    dep_count += 1

        patch: dict[str, Any] = {}
        if all_names:
            cyr_ratio = sum(1 for n in all_names if _has_cyrillic(n)) / len(all_names)
            lang = "ru" if cyr_ratio >= 0.25 else "en"
            patch["language"] = lang
            findings.append(f"language={lang} ({int(cyr_ratio * 100)}% Cyrillic labels)")

        if col_types:
            joined = " ".join(col_types)
            if any(t in joined for t in ("int4", "int2", "int8", "serial", "timestamptz", "jsonb")):
                patch["db_dialect"] = "postgresql"
            elif any(t in joined for t in ("nvarchar", "uniqueidentifier", "datetime2")):
                patch["db_dialect"] = "mssql"
            elif any(t in joined for t in ("tinyint", "mediumtext", "enum")):
                patch["db_dialect"] = "mysql"
            if "db_dialect" in patch:
                findings.append(f"db_dialect={patch['db_dialect']}")

        naming: dict[str, str] = {}
        if table_names:
            if any(_has_cyrillic(t) and " " in t for t in table_names):
                naming["tables"] = "Russian Title Case"
            elif all("_" in t or t.islower() for t in table_names):
                naming["tables"] = "snake_case"
            else:
                naming["tables"] = "PascalCase"
            findings.append(f"table_naming={naming['tables']}")

        if class_names:
            if any("_" in c for c in class_names):
                naming["classes"] = "snake_case"
            else:
                naming["classes"] = "PascalCase"
        if naming:
            patch["naming_conventions"] = naming

        if vertical_pkgs + wide_pkgs > 0:
            pkg_layout = "vertical_compact" if vertical_pkgs >= wide_pkgs else "grid"
            patch["package_layout"] = pkg_layout
            findings.append(f"package_layout={pkg_layout}")

        if usage_count > 0:
            patch["prefer_usage_stereotype"] = usage_count >= dep_count
            findings.append(f"prefer_usage_stereotype={patch['prefer_usage_stereotype']}")

        updated = self.update(patch, scope=scope)
        return updated, findings

    def to_compact_text(self) -> str:
        p = self.load()
        lines = [
            f"Style Profile: lang={p['language']}, db={p['db_dialect']}, "
            f"connectors={p['connector_style']}, layout={p['layout_mode']}, "
            f"packages={p['package_layout']}, usage_stereotype={p['prefer_usage_stereotype']}",
            f"Naming: tables={p['naming_conventions'].get('tables', 'auto')}, "
            f"classes={p['naming_conventions'].get('classes', 'PascalCase')}",
        ]
        if p.get("custom_rules"):
            lines.append("Rules: " + " | ".join(p["custom_rules"]))
        return "\n".join(lines)


# ---------------------------------------------------------
# 2. Project Architecture Knowledge Graph
# ---------------------------------------------------------

class ArchitectureKnowledgeGraph:
    """Persistent cross-diagram entity and relationship graph for a project."""

    def __init__(self, project_dir: Optional[str] = None) -> None:
        self.project_dir = Path(project_dir) if project_dir else Path.cwd()
        self.graph_path = self.project_dir / ".vp-mcp" / "architecture_graph.json"
        self.project_name: str = "ProjectModel"
        self.updated_at: str = ""
        self.nodes: dict[str, dict[str, Any]] = {}
        self.edges: list[dict[str, Any]] = []
        self.history: list[dict[str, Any]] = []
        self.load()

    def load(self) -> None:
        if not self.graph_path.exists():
            return
        try:
            raw = json.loads(self.graph_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self.project_name = str(raw.get("project_name", "ProjectModel"))
                self.updated_at = str(raw.get("updated_at", ""))
                self.nodes = raw.get("nodes", {}) if isinstance(raw.get("nodes"), dict) else {}
                self.edges = raw.get("edges", []) if isinstance(raw.get("edges"), list) else []
                self.history = raw.get("history", []) if isinstance(raw.get("history"), list) else []
        except (OSError, json.JSONDecodeError):
            pass

    def save(self) -> Path:
        self.graph_path.parent.mkdir(parents=True, exist_ok=True)
        self.updated_at = _utc_now()
        payload = {
            "project_name": self.project_name,
            "updated_at": self.updated_at,
            "nodes": self.nodes,
            "edges": self.edges,
            "history": self.history[-25:],
        }
        self.graph_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return self.graph_path

    def clear(self) -> None:
        self.nodes.clear()
        self.edges.clear()
        self.history.clear()
        self.save()

    def _upsert_node(
        self,
        kind: str,
        name: str,
        diagram: str,
        members: Optional[list[str]] = None,
        parent: str = "",
        tags: Optional[list[str]] = None,
    ) -> str:
        nk = f"{kind}:{_norm_key(name)}"
        existing = self.nodes.get(nk)
        if existing:
            if diagram and diagram not in existing["diagrams"]:
                existing["diagrams"].append(diagram)
            if members:
                existing["members"] = members
            if parent:
                existing["parent"] = parent
            if tags:
                for t in tags:
                    if t not in existing["tags"]:
                        existing["tags"].append(t)
            existing["updated_at"] = _utc_now()
        else:
            self.nodes[nk] = {
                "key": nk,
                "kind": kind,
                "name": name,
                "diagrams": [diagram] if diagram else [],
                "members": members or [],
                "parent": parent,
                "tags": tags or [],
                "updated_at": _utc_now(),
            }
        return nk

    def _upsert_edge(self, src_key: str, tgt_key: str, kind: str, label: str = "", diagram: str = "") -> None:
        if not src_key or not tgt_key or src_key == tgt_key:
            return
        for e in self.edges:
            if e["source"] == src_key and e["target"] == tgt_key and e["kind"] == kind and e.get("diagram", "") == diagram:
                if label:
                    e["label"] = label
                return
        self.edges.append({
            "source": src_key,
            "target": tgt_key,
            "kind": kind,
            "label": label,
            "diagram": diagram,
        })

    def sync_from_state(self, state: ProjectState, action_note: str = "") -> dict[str, int]:
        """Ingest all diagrams from ProjectState and infer cross-diagram semantic links."""
        if state.name and state.name != "ProjectModel":
            self.project_name = state.name

        id_to_key: dict[str, str] = {}

        # 1. Classes & Packages
        if state.classes or state.packages:
            dname = state.diagram_names.get("ClassDiagram", "Class Diagram")
            for pid, pkg in state.packages.items():
                parent_name = state.packages[pkg.parent_package_id].name if pkg.parent_package_id in state.packages else ""
                id_to_key[pid] = self._upsert_node("package", pkg.name, dname, parent=parent_name)
            for cid, cls in state.classes.items():
                parent_name = state.packages[cls.package_id].name if cls.package_id in state.packages else ""
                kind = "interface" if cls.element_type == "Interface" else "class"
                members = [f"{a.name}:{a.type}" for a in cls.attributes] + [f"{m.name}()" for m in cls.methods]
                tags = ["abstract"] if cls.is_abstract else []
                id_to_key[cid] = self._upsert_node(kind, cls.name, dname, members=members, parent=parent_name, tags=tags)
            for rel in state.class_relations:
                sk = id_to_key.get(rel.source_id, "")
                tk = id_to_key.get(rel.target_id, "")
                self._upsert_edge(sk, tk, rel.type, rel.name, dname)

        # 2. ER Diagram
        if state.entities:
            dname = state.diagram_names.get("ERDiagram", "ER Diagram")
            for eid, ent in state.entities.items():
                cols = [
                    f"{c.name}:{c.type}" + (" PK" if c.is_pk else "") + (" FK" if c.is_fk else "")
                    for c in ent.columns
                ]
                id_to_key[eid] = self._upsert_node("table", ent.name, dname, members=cols)
            for rel in state.er_relations:
                sk = id_to_key.get(rel.source_id, "")
                tk = id_to_key.get(rel.target_id, "")
                self._upsert_edge(sk, tk, f"FK:{rel.type}", "", dname)

        # 3. Use Case Diagram
        if state.actors or state.use_cases:
            dname = state.diagram_names.get("UseCaseDiagram", "Use Case Diagram")
            sb_name = state.system_boundary.name if state.system_boundary else ""
            for aid, act in state.actors.items():
                id_to_key[aid] = self._upsert_node("actor", act.name, dname)
            for uid, uc in state.use_cases.items():
                id_to_key[uid] = self._upsert_node("use_case", uc.name, dname, parent=sb_name)
            for rel in state.uc_relations:
                sk = id_to_key.get(rel.source_id, "")
                tk = id_to_key.get(rel.target_id, "")
                self._upsert_edge(sk, tk, rel.type, getattr(rel, "extension_point", "") or rel.name, dname)

        # 4. Components
        if state.components:
            dname = state.diagram_names.get("ComponentDiagram", "Component Diagram")
            for cid, comp in state.components.items():
                parent_name = state.components[comp.parent_component_id].name if comp.parent_component_id in state.components else ""
                kind = "package" if comp.component_type == "Package" else ("interface" if comp.component_type == "Interface" else "component")
                tags = [comp.stereotype] if comp.stereotype else []
                id_to_key[cid] = self._upsert_node(kind, comp.name, dname, parent=parent_name, tags=tags)
            for rel in state.component_relations:
                sk = id_to_key.get(rel.source_id, "")
                tk = id_to_key.get(rel.target_id, "")
                self._upsert_edge(sk, tk, rel.type, rel.name, dname)

        # 5. Deployment
        if state.deployment_nodes or state.deployment_artifacts:
            dname = state.diagram_names.get("DeploymentDiagram", "Deployment Diagram")
            for nid, dn in state.deployment_nodes.items():
                parent_name = state.deployment_nodes[dn.parent_node_id].name if dn.parent_node_id in state.deployment_nodes else ""
                id_to_key[nid] = self._upsert_node("deploy_node", dn.name, dname, parent=parent_name, tags=[dn.node_type])
            for aid, art in state.deployment_artifacts.items():
                host_name = state.deployment_nodes[art.deployed_on_node_id].name if art.deployed_on_node_id in state.deployment_nodes else ""
                id_to_key[aid] = self._upsert_node("artifact", art.name, dname, parent=host_name)
            for rel in state.deployment_relations:
                sk = id_to_key.get(rel.source_id, "")
                tk = id_to_key.get(rel.target_id, "")
                self._upsert_edge(sk, tk, rel.type, getattr(rel, "protocol", "") or rel.name, dname)

        # 6. States & Sequence lifelines
        if state.states:
            dname = state.diagram_names.get("StateDiagram", "State Diagram")
            for sid, st in state.states.items():
                if st.type == "State":
                    id_to_key[sid] = self._upsert_node("state", st.name, dname)
        if state.seq_lifelines:
            dname = state.diagram_names.get("SequenceDiagram", "Sequence Diagram")
            for lid, lf in state.seq_lifelines.items():
                kind = "actor" if lf.lifeline_type == "Actor" else "lifeline"
                id_to_key[lid] = self._upsert_node(kind, lf.name, dname)
            for msg in state.seq_messages:
                sk = id_to_key.get(msg.source_id, "")
                tk = id_to_key.get(msg.target_id, "")
                self._upsert_edge(sk, tk, f"Message:{msg.kind}", msg.name, dname)

        bridges = self._infer_cross_diagram_links()
        if action_note:
            self.history.append({"at": _utc_now(), "action": action_note, "nodes": len(self.nodes), "edges": len(self.edges)})
        self.save()
        return {"nodes": len(self.nodes), "edges": len(self.edges), "cross_links": bridges}

    def sync_from_vp_project(self, vp_data: dict[str, Any]) -> dict[str, int]:
        """Ingest live Visual Paradigm project inspection data into the graph."""
        if not isinstance(vp_data, dict):
            return {"nodes": len(self.nodes), "edges": len(self.edges), "cross_links": 0}
        pname = vp_data.get("project")
        if pname and pname != "untitled":
            self.project_name = str(pname)

        type_map = {
            "DBTable": "table",
            "Class": "class",
            "Package": "package",
            "Component": "component",
            "Actor": "actor",
            "UseCase": "use_case",
            "Node": "deploy_node",
            "Artifact": "artifact",
            "State": "state",
            "InteractionLifeLine": "lifeline",
            "InteractionActor": "actor",
        }
        for diag in vp_data.get("diagrams", []):
            dname = str(diag.get("name", "Diagram"))
            shape_keys: dict[str, str] = {}
            for s in diag.get("shapes", []):
                sname = str(s.get("name", "")).strip()
                stype = str(s.get("type", ""))
                if not sname:
                    continue
                kind = type_map.get(stype, stype.lower())
                members: list[str] = []
                for col in s.get("columns", []):
                    members.append(
                        f"{col.get('name', '')}:{col.get('type', '')}"
                        + (" PK" if col.get("is_pk") else "")
                        + (" FK" if col.get("is_fk") else "")
                    )
                for attr in s.get("attributes", []):
                    members.append(f"{attr.get('name', '')}:{attr.get('type', '')}")
                for op in s.get("methods", []):
                    members.append(f"{op.get('name', '')}()")
                nk = self._upsert_node(kind, sname, dname, members=members)
                shape_keys[sname] = nk
            for conn in diag.get("connectors", []):
                sk = shape_keys.get(str(conn.get("from", "")), "")
                tk = shape_keys.get(str(conn.get("to", "")), "")
                if sk and tk:
                    self._upsert_edge(sk, tk, str(conn.get("type", "Relation")), str(conn.get("name", "")), dname)

        bridges = self._infer_cross_diagram_links()
        self.save()
        return {"nodes": len(self.nodes), "edges": len(self.edges), "cross_links": bridges}

    def _infer_cross_diagram_links(self) -> int:
        """Automatically link semantically equivalent entities across different diagram types."""
        # Remove stale inferred edges before recomputing
        self.edges = [e for e in self.edges if e.get("diagram") != "_inferred_"]
        node_list = list(self.nodes.values())
        count = 0

        compatible_pairs = {
            frozenset({"table", "class"}),
            frozenset({"class", "component"}),
            frozenset({"class", "lifeline"}),
            frozenset({"component", "artifact"}),
            frozenset({"package", "component"}),
            frozenset({"actor", "lifeline"}),
        }
        token_cache = {n["key"]: _stem_tokens(n["name"]) for n in node_list}

        for i in range(len(node_list)):
            a = node_list[i]
            for j in range(i + 1, len(node_list)):
                b = node_list[j]
                if a["kind"] == b["kind"]:
                    continue
                if frozenset({a["kind"], b["kind"]}) not in compatible_pairs:
                    continue
                na, nb = _norm_key(a["name"]), _norm_key(b["name"])
                if not na or not nb:
                    continue
                matched = (na == nb) or (na.rstrip("s") == nb.rstrip("s"))
                if not matched:
                    ta, tb = token_cache[a["key"]], token_cache[b["key"]]
                    if ta and tb and (ta & tb) and (len(ta & tb) >= min(len(ta), len(tb))):
                        matched = True
                if matched:
                    self._upsert_edge(a["key"], b["key"], "maps_to", "cross-diagram", "_inferred_")
                    count += 1
        return count

    def impact_analysis(self, entity_name: str, max_depth: int = 2) -> dict[str, Any]:
        """Find all connected nodes and diagrams affected if `entity_name` changes."""
        needle = _norm_key(entity_name)
        seeds = [
            k for k, n in self.nodes.items()
            if needle in _norm_key(n["name"]) or _norm_key(n["name"]) == needle
        ]
        if not seeds:
            return {"matched": [], "impacted_nodes": [], "impacted_diagrams": []}

        visited: set[str] = set(seeds)
        frontier: list[tuple[str, int]] = [(s, 0) for s in seeds]
        impacted_edges: list[dict[str, Any]] = []

        while frontier:
            curr, depth = frontier.pop(0)
            if depth >= max_depth:
                continue
            for e in self.edges:
                nxt = None
                if e["source"] == curr:
                    nxt = e["target"]
                elif e["target"] == curr:
                    nxt = e["source"]
                if nxt and nxt not in visited:
                    visited.add(nxt)
                    frontier.append((nxt, depth + 1))
                    impacted_edges.append(e)

        diagrams: set[str] = set()
        impacted_nodes: list[str] = []
        for k in visited:
            node = self.nodes.get(k)
            if node:
                impacted_nodes.append(f"{node['kind']}:{node['name']}")
                for d in node.get("diagrams", []):
                    diagrams.add(d)

        return {
            "matched": [self.nodes[s]["name"] for s in seeds],
            "impacted_nodes": sorted(impacted_nodes),
            "impacted_diagrams": sorted(diagrams),
            "links": len(impacted_edges),
        }

    def query(self, keyword: str = "", kind: str = "") -> list[dict[str, Any]]:
        kw = (keyword or "").strip().lower()
        kf = (kind or "").strip().lower()
        results: list[dict[str, Any]] = []
        for n in self.nodes.values():
            if kf and n["kind"].lower() != kf:
                continue
            if kw and kw not in n["name"].lower() and not any(kw in m.lower() for m in n.get("members", [])):
                continue
            results.append(n)
        return results

    def to_compact_summary(self, max_per_kind: int = 18) -> str:
        if not self.nodes:
            return "Architecture Graph is empty (no diagrams synced yet)."
        by_kind: dict[str, list[str]] = {}
        for n in self.nodes.values():
            by_kind.setdefault(n["kind"], []).append(n["name"])
        lines = [
            f"Project Graph '{self.project_name}' | nodes={len(self.nodes)}, edges={len(self.edges)}"
        ]
        for kind in sorted(by_kind.keys()):
            names = sorted(by_kind[kind])
            preview = ", ".join(names[:max_per_kind])
            if len(names) > max_per_kind:
                preview += f" (+{len(names) - max_per_kind} more)"
            lines.append(f"  {kind} ({len(names)}): {preview}")

        cross = [e for e in self.edges if e.get("diagram") == "_inferred_"]
        if cross:
            pairs = [
                f"{self.nodes[e['source']]['name']}<->{self.nodes[e['target']]['name']}"
                for e in cross[:12]
                if e["source"] in self.nodes and e["target"] in self.nodes
            ]
            lines.append(f"  cross-diagram links ({len(cross)}): " + ", ".join(pairs))
        return "\n".join(lines)
