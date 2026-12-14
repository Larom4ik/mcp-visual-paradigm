from __future__ import annotations

import json
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from core.state import ProjectState

DEFAULT_STYLE: dict[str, Any] = {
    "language": "auto",
    "db_dialect": "postgresql",
    "connector_style": "rectilinear",
    "layout_mode": "auto",
    "package_layout": "vertical_compact",
    "detail_level": "detailed",
    "prefer_usage_stereotype": True,
    "naming_conventions": {
        "tables": "auto",
        "classes": "PascalCase",
    },
    "custom_rules": [],
    "updated_at": "",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _norm_key(name: str) -> str:
    return re.sub(r"[^a-z0-9а-яё]+", "_", (name or "").strip().lower()).strip("_")


def _has_cyrillic(text: str) -> bool:
    return bool(re.search(r"[а-яА-ЯёЁ]", text or ""))


def _tokenize(text: str) -> list[str]:
    spaced = re.sub(r"([a-zа-яё])([A-ZА-ЯЁ])", r"\1 \2", text or "")
    return [t for t in re.split(r"[^a-zA-Z0-9а-яА-ЯёЁ]+", spaced.lower()) if len(t) >= 2]


def _stem_tokens(name: str) -> set[str]:
    stop = {"dto", "model", "entity", "table", "service", "controller", "impl", "base", "id"}
    tokens: set[str] = set()
    for tok in _tokenize(name):
        if len(tok) < 3 or tok in stop:
            continue
        tokens.add(tok[: min(5, len(tok) - 1)] if len(tok) >= 5 else tok.rstrip("s"))
    return tokens


def _score_text(query_tokens: list[str], raw_query: str, text: str) -> float:
    low = (text or "").lower()
    if not low or not query_tokens:
        return 0.0
    score = 0.0
    if raw_query and raw_query in low:
        score += 4.0
    words = _tokenize(low)
    for qt in query_tokens:
        qstem = qt[: min(5, len(qt) - 1)] if len(qt) >= 5 else qt
        best = 0.0
        for w in words:
            if w == qt:
                best = max(best, 3.0)
            elif w.startswith(qt) or qt.startswith(w):
                best = max(best, 2.0)
            elif len(qstem) >= 4 and w.startswith(qstem):
                best = max(best, 1.2)
            elif qt in w:
                best = max(best, 0.8)
        score += best
    return score


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f"{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise


class StyleMemory:
    def __init__(self, project_dir: Optional[str] = None) -> None:
        self._lock = threading.RLock()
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
        payload = json.loads(json.dumps(DEFAULT_STYLE))
        payload.update(profile)
        payload["updated_at"] = _utc_now()
        _atomic_write_json(target, payload)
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
        diagrams = vp_data.get("diagrams", []) if isinstance(vp_data, dict) else []
        if not diagrams:
            return self.load(), ["No diagrams open in Visual Paradigm to learn from."]

        findings: list[str] = []
        all_names: list[str] = []
        table_names: list[str] = []
        class_names: list[str] = []
        col_types: list[str] = []
        member_counts: list[int] = []
        usage_count = 0
        dep_count = 0
        vertical_pkgs = 0
        wide_pkgs = 0

        for diag in diagrams:
            for s in diag.get("shapes", []):
                name = str(s.get("name", "")).strip()
                stype = str(s.get("type", ""))
                if name:
                    all_names.append(name)
                if "DBTable" in stype or "Table" in stype:
                    if name:
                        table_names.append(name)
                    cols = s.get("columns", [])
                    member_counts.append(len(cols))
                    for col in cols:
                        ct = str(col.get("type", "")).lower()
                        if ct:
                            col_types.append(ct)
                elif stype == "Class":
                    if name:
                        class_names.append(name)
                    member_counts.append(len(s.get("attributes", [])) + len(s.get("methods", [])))
                elif stype == "Package":
                    w = int(s.get("w") or 0)
                    h = int(s.get("h") or 0)
                    if w > 0 and h > 0:
                        if h >= w:
                            vertical_pkgs += 1
                        else:
                            wide_pkgs += 1
            for c in diag.get("connectors", []):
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
            findings.append(f"language={lang} ({int(cyr_ratio * 100)}% Cyrillic)")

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
            naming["classes"] = "snake_case" if any("_" in c for c in class_names) else "PascalCase"
        if naming:
            patch["naming_conventions"] = naming

        if vertical_pkgs + wide_pkgs > 0:
            pkg_layout = "vertical_compact" if vertical_pkgs >= wide_pkgs else "grid"
            patch["package_layout"] = pkg_layout
            findings.append(f"package_layout={pkg_layout}")

        if member_counts:
            avg_m = sum(member_counts) / len(member_counts)
            patch["detail_level"] = "compact" if avg_m < 2.5 else "detailed"
            findings.append(f"detail_level={patch['detail_level']}")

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
            f"packages={p['package_layout']}, detail={p.get('detail_level', 'detailed')}, "
            f"usage_stereotype={p['prefer_usage_stereotype']}",
            f"Naming: tables={p['naming_conventions'].get('tables', 'auto')}, "
            f"classes={p['naming_conventions'].get('classes', 'PascalCase')}",
        ]
        if p.get("custom_rules"):
            lines.append("Rules: " + " | ".join(p["custom_rules"]))
        return "\n".join(lines)


class ArchitectureKnowledgeGraph:
    def __init__(self, project_dir: Optional[str] = None) -> None:
        self._lock = threading.RLock()
        self.project_dir = Path(project_dir) if project_dir else Path.cwd()
        self.graph_path = self.project_dir / ".vp-mcp" / "architecture_graph.json"
        self.project_name = "ProjectModel"
        self.updated_at = ""
        self.nodes: dict[str, dict[str, Any]] = {}
        self.edges: list[dict[str, Any]] = []
        self.observations: list[dict[str, Any]] = []
        self.tasks: list[dict[str, Any]] = []
        self.episodes: list[dict[str, Any]] = []
        self.load()

    def load(self) -> None:
        if not self.graph_path.exists():
            return
        try:
            raw = json.loads(self.graph_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(raw, dict):
            return

        now = _utc_now()
        self.project_name = str(raw.get("project_name", "ProjectModel"))
        self.updated_at = str(raw.get("updated_at", ""))
        self.nodes = {}
        for nk, n in (raw.get("nodes") or {}).items():
            if isinstance(n, dict):
                self.nodes[nk] = {
                    "key": nk,
                    "kind": str(n.get("kind", "node")),
                    "name": str(n.get("name", nk)),
                    "diagrams": list(n.get("diagrams") or []),
                    "members": list(n.get("members") or []),
                    "parent": str(n.get("parent", "")),
                    "tags": list(n.get("tags") or []),
                    "created_at": str(n.get("created_at") or n.get("updated_at") or now),
                    "updated_at": str(n.get("updated_at") or now),
                    "deleted_at": n.get("deleted_at"),
                }

        self.edges = []
        for e in raw.get("edges") or []:
            if isinstance(e, dict) and e.get("source") and e.get("target"):
                self.edges.append({
                    "source": str(e["source"]),
                    "target": str(e["target"]),
                    "kind": str(e.get("kind", "Relation")),
                    "label": str(e.get("label", "")),
                    "diagram": str(e.get("diagram", "")),
                    "valid_from": str(e.get("valid_from") or now),
                    "valid_until": e.get("valid_until"),
                })

        self.observations = [o for o in (raw.get("observations") or []) if isinstance(o, dict)]
        self.tasks = [t for t in (raw.get("tasks") or []) if isinstance(t, dict)]

        if isinstance(raw.get("episodes"), list):
            self.episodes = [ep for ep in raw["episodes"] if isinstance(ep, dict)]
        elif isinstance(raw.get("history"), list):
            self.episodes = [
                {
                    "kind": "build",
                    "summary": str(h.get("action", "")),
                    "diagrams": [],
                    "created_at": str(h.get("at") or now),
                }
                for h in raw["history"]
                if isinstance(h, dict) and h.get("action")
            ]

    def save(self) -> Path:
        with self._lock:
            self.updated_at = _utc_now()
            payload = {
                "project_name": self.project_name,
                "updated_at": self.updated_at,
                "nodes": self.nodes,
                "edges": self.edges[-400:],
                "observations": self.observations[-100:],
                "tasks": self.tasks,
                "episodes": self.episodes[-100:],
            }
            _atomic_write_json(self.graph_path, payload)
            return self.graph_path

    def _retire_missing_nodes(self, diagram: str, active_keys: set[str]) -> int:
        now = _utc_now()
        retired = 0
        for nk, node in self.nodes.items():
            if node.get("deleted_at") or diagram not in node.get("diagrams", []):
                continue
            if nk not in active_keys:
                remaining = [d for d in node["diagrams"] if d != diagram]
                if remaining:
                    node["diagrams"] = remaining
                else:
                    node["deleted_at"] = now
                node["updated_at"] = now
                retired += 1
        return retired

    def clear(self) -> None:
        self.nodes.clear()
        self.edges.clear()
        self.observations.clear()
        self.tasks.clear()
        self.episodes.clear()
        self.save()

    def _active_nodes(self) -> dict[str, dict[str, Any]]:
        return {k: n for k, n in self.nodes.items() if not n.get("deleted_at")}

    def _active_edges(self) -> list[dict[str, Any]]:
        return [e for e in self.edges if not e.get("valid_until")]

    def _upsert_node(
        self,
        kind: str,
        name: str,
        diagram: str,
        members: Optional[list[str]] = None,
        parent: str = "",
        tags: Optional[list[str]] = None,
    ) -> tuple[str, str]:
        now = _utc_now()
        nk = f"{kind}:{_norm_key(name)}"
        existing = self.nodes.get(nk)
        if existing:
            was_deleted = bool(existing.get("deleted_at"))
            changed = was_deleted
            if diagram and diagram not in existing["diagrams"]:
                existing["diagrams"].append(diagram)
                changed = True
            if members is not None and members != existing["members"]:
                existing["members"] = members
                changed = True
            if parent and parent != existing["parent"]:
                existing["parent"] = parent
                changed = True
            for t in tags or []:
                if t and t not in existing["tags"]:
                    existing["tags"].append(t)
                    changed = True
            existing["name"] = name
            existing["deleted_at"] = None
            existing["updated_at"] = now
            return nk, ("restored" if was_deleted else ("updated" if changed else "unchanged"))

        self.nodes[nk] = {
            "key": nk,
            "kind": kind,
            "name": name,
            "diagrams": [diagram] if diagram else [],
            "members": members or [],
            "parent": parent,
            "tags": [t for t in (tags or []) if t],
            "created_at": now,
            "updated_at": now,
            "deleted_at": None,
        }
        return nk, "added"

    def _upsert_edge(
        self,
        src_key: str,
        tgt_key: str,
        kind: str,
        label: str = "",
        diagram: str = "",
    ) -> Optional[tuple[str, str, str, str]]:
        if not src_key or not tgt_key or src_key == tgt_key:
            return None
        for e in self.edges:
            if (
                not e.get("valid_until")
                and e["source"] == src_key
                and e["target"] == tgt_key
                and e["kind"] == kind
                and e.get("diagram", "") == diagram
            ):
                if label:
                    e["label"] = label
                return (src_key, tgt_key, kind, diagram)
        self.edges.append({
            "source": src_key,
            "target": tgt_key,
            "kind": kind,
            "label": label,
            "diagram": diagram,
            "valid_from": _utc_now(),
            "valid_until": None,
        })
        return (src_key, tgt_key, kind, diagram)

    def _close_missing_edges(self, diagram: str, active_sigs: set[tuple[str, str, str, str]]) -> int:
        now = _utc_now()
        closed = 0
        for e in self.edges:
            if e.get("diagram", "") == diagram and not e.get("valid_until"):
                sig = (e["source"], e["target"], e["kind"], e["diagram"])
                if sig not in active_sigs:
                    e["valid_until"] = now
                    closed += 1
        return closed

    def _infer_cross_diagram_links(self) -> int:
        node_list = list(self._active_nodes().values())
        compatible_pairs = {
            frozenset({"table", "class"}),
            frozenset({"class", "component"}),
            frozenset({"class", "lifeline"}),
            frozenset({"component", "artifact"}),
            frozenset({"package", "component"}),
            frozenset({"actor", "lifeline"}),
        }
        token_cache = {n["key"]: _stem_tokens(n["name"]) for n in node_list}
        active_sigs: set[tuple[str, str, str, str]] = set()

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
                    sig = self._upsert_edge(a["key"], b["key"], "maps_to", "cross-diagram", "_inferred_")
                    if sig:
                        active_sigs.add(sig)

        self._close_missing_edges("_inferred_", active_sigs)
        return len(active_sigs)

    def _log_episode(
        self,
        kind: str,
        summary: str,
        diagrams: Optional[list[str]] = None,
        details: Optional[dict[str, Any]] = None,
    ) -> None:
        self.episodes.append({
            "kind": kind,
            "summary": summary,
            "diagrams": diagrams or [],
            "details": details or {},
            "created_at": _utc_now(),
        })

    def _complete_matching_tasks(self, diagram_types: set[str]) -> int:
        if not diagram_types:
            return 0
        norm_types = {t.lower().replace("diagram", "").replace("_", "") for t in diagram_types}
        now = _utc_now()
        done = 0
        for t in self.tasks:
            if t.get("status") not in ("pending", "in_progress"):
                continue
            dt = str(t.get("diagram_type") or "").lower().replace("diagram", "").replace("_", "")
            if dt and dt in norm_types:
                t["status"] = "done"
                t["updated_at"] = now
                done += 1
        return done

    def sync_from_state(
        self,
        state: ProjectState,
        action_note: str = "",
        diagram_types: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        if state.name and state.name != "ProjectModel":
            self.project_name = state.name

        id_to_key: dict[str, str] = {}
        added = 0
        updated = 0
        closed_edges = 0
        touched_diagrams: list[str] = []
        touched_types: set[str] = set()

        def _track(res: tuple[str, str]) -> str:
            nonlocal added, updated
            k, st = res
            if st in ("added", "restored"):
                added += 1
            elif st == "updated":
                updated += 1
            return k

        if state.classes or state.packages:
            dname = state.diagram_names.get("ClassDiagram", "Class Diagram")
            touched_diagrams.append(dname)
            touched_types.add("class")
            sigs: set[tuple[str, str, str, str]] = set()
            seen_keys: set[str] = set()
            for pid, pkg in state.packages.items():
                parent_name = state.packages[pkg.parent_package_id].name if pkg.parent_package_id in state.packages else ""
                k = _track(self._upsert_node("package", pkg.name, dname, parent=parent_name))
                id_to_key[pid] = k
                seen_keys.add(k)
            for cid, cls in state.classes.items():
                parent_name = state.packages[cls.package_id].name if cls.package_id in state.packages else ""
                kind = "interface" if cls.element_type == "Interface" else "class"
                members = [f"{a.name}:{a.type}" for a in cls.attributes] + [f"{m.name}()" for m in cls.methods]
                tags = ["abstract"] if cls.is_abstract else []
                k = _track(self._upsert_node(kind, cls.name, dname, members=members, parent=parent_name, tags=tags))
                id_to_key[cid] = k
                seen_keys.add(k)
            for rel in state.class_relations:
                sig = self._upsert_edge(id_to_key.get(rel.source_id, ""), id_to_key.get(rel.target_id, ""), rel.type, rel.name, dname)
                if sig:
                    sigs.add(sig)
            closed_edges += self._close_missing_edges(dname, sigs)
            self._retire_missing_nodes(dname, seen_keys)

        if state.entities:
            dname = state.diagram_names.get("ERDiagram", "ER Diagram")
            touched_diagrams.append(dname)
            touched_types.add("erd")
            sigs = set()
            seen_keys = set()
            for eid, ent in state.entities.items():
                cols = [
                    f"{c.name}:{c.type}" + (" PK" if c.is_pk else "") + (" FK" if c.is_fk else "")
                    for c in ent.columns
                ]
                k = _track(self._upsert_node("table", ent.name, dname, members=cols))
                id_to_key[eid] = k
                seen_keys.add(k)
            for rel in state.er_relations:
                sig = self._upsert_edge(id_to_key.get(rel.source_id, ""), id_to_key.get(rel.target_id, ""), f"FK:{rel.type}", "", dname)
                if sig:
                    sigs.add(sig)
            closed_edges += self._close_missing_edges(dname, sigs)
            self._retire_missing_nodes(dname, seen_keys)

        if state.actors or state.use_cases:
            dname = state.diagram_names.get("UseCaseDiagram", "Use Case Diagram")
            touched_diagrams.append(dname)
            touched_types.add("use_case")
            sigs = set()
            seen_keys = set()
            sb_name = state.system_boundary.name if state.system_boundary else ""
            for aid, act in state.actors.items():
                k = _track(self._upsert_node("actor", act.name, dname))
                id_to_key[aid] = k
                seen_keys.add(k)
            for uid, uc in state.use_cases.items():
                k = _track(self._upsert_node("use_case", uc.name, dname, parent=sb_name))
                id_to_key[uid] = k
                seen_keys.add(k)
            for rel in state.uc_relations:
                sig = self._upsert_edge(
                    id_to_key.get(rel.source_id, ""),
                    id_to_key.get(rel.target_id, ""),
                    rel.type,
                    getattr(rel, "extension_point", "") or rel.name,
                    dname,
                )
                if sig:
                    sigs.add(sig)
            closed_edges += self._close_missing_edges(dname, sigs)
            self._retire_missing_nodes(dname, seen_keys)

        if state.components:
            dname = state.diagram_names.get("ComponentDiagram", "Component Diagram")
            touched_diagrams.append(dname)
            touched_types.add("component")
            sigs = set()
            seen_keys = set()
            for cid, comp in state.components.items():
                parent_name = state.components[comp.parent_component_id].name if comp.parent_component_id in state.components else ""
                kind = "package" if comp.component_type == "Package" else ("interface" if comp.component_type == "Interface" else "component")
                tags = [comp.stereotype] if comp.stereotype else []
                k = _track(self._upsert_node(kind, comp.name, dname, parent=parent_name, tags=tags))
                id_to_key[cid] = k
                seen_keys.add(k)
            for rel in state.component_relations:
                sig = self._upsert_edge(id_to_key.get(rel.source_id, ""), id_to_key.get(rel.target_id, ""), rel.type, rel.name, dname)
                if sig:
                    sigs.add(sig)
            closed_edges += self._close_missing_edges(dname, sigs)
            self._retire_missing_nodes(dname, seen_keys)

        if state.deployment_nodes or state.deployment_artifacts:
            dname = state.diagram_names.get("DeploymentDiagram", "Deployment Diagram")
            touched_diagrams.append(dname)
            touched_types.add("deployment")
            sigs = set()
            seen_keys = set()
            for nid, dn in state.deployment_nodes.items():
                parent_name = state.deployment_nodes[dn.parent_node_id].name if dn.parent_node_id in state.deployment_nodes else ""
                k = _track(self._upsert_node("deploy_node", dn.name, dname, parent=parent_name, tags=[dn.node_type]))
                id_to_key[nid] = k
                seen_keys.add(k)
            for aid, art in state.deployment_artifacts.items():
                host_name = state.deployment_nodes[art.deployed_on_node_id].name if art.deployed_on_node_id in state.deployment_nodes else ""
                k = _track(self._upsert_node("artifact", art.name, dname, parent=host_name))
                id_to_key[aid] = k
                seen_keys.add(k)
            for rel in state.deployment_relations:
                sig = self._upsert_edge(
                    id_to_key.get(rel.source_id, ""),
                    id_to_key.get(rel.target_id, ""),
                    rel.type,
                    getattr(rel, "protocol", "") or rel.name,
                    dname,
                )
                if sig:
                    sigs.add(sig)
            closed_edges += self._close_missing_edges(dname, sigs)
            self._retire_missing_nodes(dname, seen_keys)

        if state.states:
            dname = state.diagram_names.get("StateDiagram", "State Diagram")
            touched_diagrams.append(dname)
            touched_types.add("state")
            seen_keys = set()
            for sid, st in state.states.items():
                if st.type == "State":
                    k = _track(self._upsert_node("state", st.name, dname))
                    id_to_key[sid] = k
                    seen_keys.add(k)
            self._retire_missing_nodes(dname, seen_keys)

        if state.activity_nodes:
            dname = state.diagram_names.get("ActivityDiagram", "Activity Diagram")
            touched_diagrams.append(dname)
            touched_types.add("activity")
            seen_keys = set()
            for aid, act_n in state.activity_nodes.items():
                if act_n.type == "Action":
                    k = _track(self._upsert_node("action", act_n.name, dname))
                    id_to_key[aid] = k
                    seen_keys.add(k)
            self._retire_missing_nodes(dname, seen_keys)

        if state.seq_lifelines:
            dname = state.diagram_names.get("SequenceDiagram", "Sequence Diagram")
            touched_diagrams.append(dname)
            touched_types.add("sequence")
            sigs = set()
            seen_keys = set()
            for lid, lf in state.seq_lifelines.items():
                kind = "actor" if lf.lifeline_type == "Actor" else "lifeline"
                k = _track(self._upsert_node(kind, lf.name, dname))
                id_to_key[lid] = k
                seen_keys.add(k)
            for msg in state.seq_messages:
                sig = self._upsert_edge(id_to_key.get(msg.source_id, ""), id_to_key.get(msg.target_id, ""), f"Message:{msg.kind}", msg.name, dname)
                if sig:
                    sigs.add(sig)
            closed_edges += self._close_missing_edges(dname, sigs)
            self._retire_missing_nodes(dname, seen_keys)

        bridges = self._infer_cross_diagram_links()
        if diagram_types:
            touched_types.update(diagram_types)
        tasks_done = self._complete_matching_tasks(touched_types)

        if action_note:
            self._log_episode(
                kind="build" if action_note.startswith("build") else "patch",
                summary=action_note,
                diagrams=touched_diagrams,
                details={"added": added, "updated": updated, "closed_edges": closed_edges, "tasks_done": tasks_done},
            )
        self.save()
        return {
            "nodes": len(self._active_nodes()),
            "edges": len(self._active_edges()),
            "cross_links": bridges,
            "added": added,
            "updated": updated,
            "closed_edges": closed_edges,
            "tasks_done": tasks_done,
        }

    def sync_from_vp_project(self, vp_data: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(vp_data, dict):
            return {"nodes": len(self._active_nodes()), "edges": len(self._active_edges()), "cross_links": 0, "drift": []}

        pname = vp_data.get("project")
        if pname and pname != "untitled":
            self.project_name = str(pname)

        type_map = {
            "DBTable": "table",
            "Class": "class",
            "Package": "package",
            "Component": "component",
            "ComponentInterface": "interface",
            "Actor": "actor",
            "UseCase": "use_case",
            "Node": "deploy_node",
            "Artifact": "artifact",
            "State": "state",
            "Action": "action",
            "InteractionLifeLine": "lifeline",
            "InteractionActor": "actor",
        }

        now = _utc_now()
        drift: list[str] = []
        synced_diagrams: list[str] = []

        for diag in vp_data.get("diagrams", []):
            dname = str(diag.get("name", "Diagram"))
            synced_diagrams.append(dname)

            prev_in_diag = {
                k: {"name": n["name"], "members": list(n["members"]), "diagrams": list(n["diagrams"])}
                for k, n in self._active_nodes().items()
                if dname in n["diagrams"]
            }

            seen_keys: set[str] = set()
            shape_keys: dict[str, str] = {}
            active_sigs: set[tuple[str, str, str, str]] = set()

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

                nk, _ = self._upsert_node(kind, sname, dname, members=members, parent=str(s.get("parent", "") or ""))
                seen_keys.add(nk)
                shape_keys[sname] = nk

                if prev_in_diag:
                    if nk not in prev_in_diag:
                        drift.append(f"[{dname}] +added {kind}:{sname}")
                    elif members and members != prev_in_diag[nk]["members"]:
                        added_m = [m for m in members if m not in prev_in_diag[nk]["members"]]
                        removed_m = [m for m in prev_in_diag[nk]["members"] if m not in members]
                        if added_m or removed_m:
                            parts = []
                            if added_m:
                                parts.append("+" + ",".join(added_m[:4]))
                            if removed_m:
                                parts.append("-" + ",".join(removed_m[:4]))
                            drift.append(f"[{dname}] ~edited {sname} ({' '.join(parts)})")

            for old_k, old_info in prev_in_diag.items():
                if old_k not in seen_keys:
                    node = self.nodes[old_k]
                    remaining = [d for d in node["diagrams"] if d != dname]
                    if remaining:
                        node["diagrams"] = remaining
                    else:
                        node["deleted_at"] = now
                    node["updated_at"] = now
                    drift.append(f"[{dname}] -removed {old_info['name']}")

            for conn in diag.get("connectors", []):
                sk = shape_keys.get(str(conn.get("from", "")), "")
                tk = shape_keys.get(str(conn.get("to", "")), "")
                if sk and tk:
                    sig = self._upsert_edge(sk, tk, str(conn.get("type", "Relation")), str(conn.get("name", "")), dname)
                    if sig:
                        active_sigs.add(sig)
            self._close_missing_edges(dname, active_sigs)

        bridges = self._infer_cross_diagram_links()
        if drift:
            summary = f"VP live edits detected ({len(drift)}): " + "; ".join(drift[:6])
            next_obs_id = max((int(o.get("id", 0)) for o in self.observations), default=0) + 1
            self.observations.append({
                "id": next_obs_id,
                "entity_key": "",
                "category": "drift",
                "content": summary,
                "source": "vp_live",
                "status": "active",
                "created_at": now,
                "superseded_at": None,
            })

        self._log_episode(
            kind="sync_vp",
            summary=f"Synced {len(synced_diagrams)} diagram(s) from VP" + (f" ({len(drift)} manual edits)" if drift else ""),
            diagrams=synced_diagrams,
            details={"drift": drift[:15]},
        )
        self.save()
        return {
            "nodes": len(self._active_nodes()),
            "edges": len(self._active_edges()),
            "cross_links": bridges,
            "drift": drift,
        }

    def add_observation(
        self,
        content: str,
        category: str = "fact",
        entity: str = "",
        source: str = "agent",
        supersede_previous: bool = False,
    ) -> dict[str, Any]:
        text = (content or "").strip()
        if not text:
            raise ValueError("Observation content cannot be empty.")
        cat = (category or "fact").strip().lower()
        if cat not in ("fact", "decision", "correction", "drift", "style"):
            cat = "fact"

        entity_key = ""
        if entity:
            ek = _norm_key(entity)
            for k, n in self._active_nodes().items():
                if k == entity or n["name"].lower() == entity.lower() or k.endswith(f":{ek}"):
                    entity_key = k
                    break
            if not entity_key:
                entity_key = entity.strip()

        now = _utc_now()
        superseded = 0
        if supersede_previous:
            for o in self.observations:
                if o.get("status") == "active" and o.get("category") == cat and o.get("entity_key", "") == entity_key:
                    o["status"] = "superseded"
                    o["superseded_at"] = now
                    superseded += 1

        for o in self.observations:
            if (
                o.get("status") == "active"
                and o.get("category") == cat
                and o.get("entity_key", "") == entity_key
                and str(o.get("content", "")).lower() == text.lower()
            ):
                if superseded:
                    self.save()
                return {"id": o.get("id", 0), "category": cat, "entity": entity_key, "duplicate": True, "superseded": superseded}

        obs_id = max((int(o.get("id", 0)) for o in self.observations), default=0) + 1
        self.observations.append({
            "id": obs_id,
            "entity_key": entity_key,
            "category": cat,
            "content": text,
            "source": source,
            "status": "active",
            "created_at": now,
            "superseded_at": None,
        })
        self._log_episode(kind=cat, summary=text[:140], details={"entity": entity_key, "obs_id": obs_id})
        self.save()
        return {"id": obs_id, "category": cat, "entity": entity_key, "duplicate": False, "superseded": superseded}

    def upsert_task(
        self,
        title: str,
        status: str = "pending",
        diagram_type: str = "",
        notes: str = "",
    ) -> dict[str, Any]:
        clean = (title or "").strip()
        if not clean:
            raise ValueError("Task title cannot be empty.")
        st = (status or "pending").strip().lower()
        if st not in ("pending", "in_progress", "done", "skipped"):
            st = "pending"
        now = _utc_now()

        for t in self.tasks:
            if str(t.get("title", "")).lower() == clean.lower():
                t["status"] = st
                if diagram_type.strip():
                    t["diagram_type"] = diagram_type.strip()
                if notes.strip():
                    t["notes"] = notes.strip()
                t["updated_at"] = now
                self.save()
                return t

        tid = max((int(t.get("id", 0)) for t in self.tasks), default=0) + 1
        item = {
            "id": tid,
            "title": clean,
            "status": st,
            "diagram_type": diagram_type.strip(),
            "notes": notes.strip(),
            "created_at": now,
            "updated_at": now,
        }
        self.tasks.append(item)
        self.save()
        return item

    def list_tasks(self, status: str = "") -> list[dict[str, Any]]:
        if not status:
            return list(self.tasks)
        st = status.strip().lower()
        return [t for t in self.tasks if t.get("status") == st]

    def search(self, query: str, limit: int = 12) -> dict[str, Any]:
        raw = (query or "").strip().lower()
        qtokens = _tokenize(raw)
        if not raw:
            return {"nodes": [], "observations": [], "episodes": [], "tasks": [], "neighbors": []}

        active_nodes = self._active_nodes()
        scored_nodes: list[tuple[float, dict[str, Any]]] = []
        for n in active_nodes.values():
            blob = " ".join([n["kind"], n["name"], n.get("parent", "")] + n["members"] + n["tags"] + n["diagrams"])
            sc = _score_text(qtokens, raw, blob)
            if raw in n["name"].lower():
                sc += 3.0
            if sc > 0:
                scored_nodes.append((sc, n))
        scored_nodes.sort(key=lambda x: x[0], reverse=True)
        node_hits = [n for _, n in scored_nodes[:limit]]

        scored_obs: list[tuple[float, dict[str, Any]]] = []
        for o in self.observations:
            if o.get("status") != "active":
                continue
            sc = _score_text(qtokens, raw, f"{o.get('category', '')} {o.get('entity_key', '')} {o.get('content', '')}")
            if sc > 0:
                scored_obs.append((sc, o))
        scored_obs.sort(key=lambda x: x[0], reverse=True)
        obs_hits = [o for _, o in scored_obs[:limit]]

        scored_tasks: list[tuple[float, dict[str, Any]]] = []
        for t in self.tasks:
            sc = _score_text(qtokens, raw, f"{t.get('title', '')} {t.get('diagram_type', '')} {t.get('notes', '')}")
            if sc > 0:
                scored_tasks.append((sc, t))
        scored_tasks.sort(key=lambda x: x[0], reverse=True)
        task_hits = [t for _, t in scored_tasks[:limit]]

        scored_eps: list[tuple[float, dict[str, Any]]] = []
        for ep in reversed(self.episodes):
            sc = _score_text(qtokens, raw, f"{ep.get('kind', '')} {ep.get('summary', '')} {' '.join(ep.get('diagrams', []))}")
            if sc > 0:
                scored_eps.append((sc, ep))
        scored_eps.sort(key=lambda x: x[0], reverse=True)
        ep_hits = [ep for _, ep in scored_eps[:limit]]

        neighbors: list[str] = []
        if node_hits:
            seed_keys = {n["key"] for n in node_hits[:5]}
            for e in self._active_edges():
                if e["source"] in seed_keys or e["target"] in seed_keys:
                    sn = self.nodes.get(e["source"], {}).get("name", e["source"])
                    tn = self.nodes.get(e["target"], {}).get("name", e["target"])
                    lbl = f" ({e['label']})" if e.get("label") else ""
                    neighbors.append(f"{sn} -[{e['kind']}]{lbl}-> {tn}")
                    if len(neighbors) >= 16:
                        break

        return {
            "nodes": node_hits,
            "observations": obs_hits,
            "episodes": ep_hits,
            "tasks": task_hits,
            "neighbors": neighbors,
        }

    def query(self, keyword: str = "", kind: str = "") -> list[dict[str, Any]]:
        kw = (keyword or "").strip().lower()
        kf = (kind or "").strip().lower()
        results: list[dict[str, Any]] = []
        for n in self._active_nodes().values():
            if kf and n["kind"].lower() != kf:
                continue
            if kw and kw not in n["name"].lower() and not any(kw in m.lower() for m in n.get("members", [])):
                continue
            results.append(n)
        return results

    def impact_analysis(self, entity_name: str, max_depth: int = 2) -> dict[str, Any]:
        needle = _norm_key(entity_name)
        active_nodes = self._active_nodes()
        seeds = [
            k for k, n in active_nodes.items()
            if needle and (needle in _norm_key(n["name"]) or _norm_key(n["name"]) == needle)
        ]
        if not seeds:
            return {"matched": [], "impacted_nodes": [], "impacted_diagrams": [], "links": 0}

        active_edges = self._active_edges()
        visited: set[str] = set(seeds)
        frontier: list[tuple[str, int]] = [(s, 0) for s in seeds]
        links = 0

        while frontier:
            curr, depth = frontier.pop(0)
            if depth >= max_depth:
                continue
            for e in active_edges:
                nxt = e["target"] if e["source"] == curr else (e["source"] if e["target"] == curr else None)
                if nxt and nxt not in visited:
                    visited.add(nxt)
                    frontier.append((nxt, depth + 1))
                    links += 1

        diagrams: set[str] = set()
        impacted_nodes: list[str] = []
        for k in visited:
            node = active_nodes.get(k)
            if node:
                impacted_nodes.append(f"{node['kind']}:{node['name']}")
                diagrams.update(node["diagrams"])

        return {
            "matched": [active_nodes[s]["name"] for s in seeds],
            "impacted_nodes": sorted(impacted_nodes),
            "impacted_diagrams": sorted(diagrams),
            "links": links,
        }

    def timeline(self, entity_name: str = "", limit: int = 20) -> list[str]:
        lines: list[str] = []
        if entity_name.strip():
            needle = _norm_key(entity_name)
            matched = [
                n for n in self.nodes.values()
                if needle in _norm_key(n["name"]) or n["key"] == entity_name
            ]
            if not matched:
                return [f"No timeline records for '{entity_name}'."]
            keys = {n["key"] for n in matched}
            for n in matched:
                st = f"deleted {n['deleted_at']}" if n.get("deleted_at") else f"active (updated {n['updated_at']})"
                lines.append(f"[{n['created_at']}] NODE {n['kind']}:{n['name']} — {st}")
            for e in reversed(self.edges):
                if e["source"] in keys or e["target"] in keys:
                    sn = self.nodes.get(e["source"], {}).get("name", e["source"])
                    tn = self.nodes.get(e["target"], {}).get("name", e["target"])
                    st = f"closed {e['valid_until']}" if e.get("valid_until") else "active"
                    lines.append(f"[{e['valid_from']}] EDGE {sn} -[{e['kind']}]-> {tn} ({e['diagram']}, {st})")
            for o in reversed(self.observations):
                if o.get("entity_key") in keys:
                    lines.append(f"[{o['created_at']}] {o['category'].upper()} ({o['status']}): {o['content']}")
            return lines[:limit]

        for ep in reversed(self.episodes[-limit:]):
            diags = ep.get("diagrams") or []
            d_str = f" [{', '.join(diags)}]" if diags else ""
            lines.append(f"[{ep['created_at']}] {ep['kind'].upper()}{d_str}: {ep['summary']}")
        return lines or ["Timeline is empty."]

    def to_compact_summary(self, max_per_kind: int = 16) -> str:
        active_nodes = self._active_nodes()
        active_edges = self._active_edges()
        closed_edges = len(self.edges) - len(active_edges)
        lines: list[str] = []

        if not active_nodes:
            lines.append("Architecture Graph is empty (no diagrams synced yet).")
        else:
            by_kind: dict[str, list[str]] = {}
            for n in active_nodes.values():
                by_kind.setdefault(n["kind"], []).append(n["name"])
            hist_tag = f", history_edges={closed_edges}" if closed_edges else ""
            lines.append(f"Project Graph '{self.project_name}' | nodes={len(active_nodes)}, edges={len(active_edges)}{hist_tag}")
            for kind in sorted(by_kind.keys()):
                names = sorted(by_kind[kind])
                preview = ", ".join(names[:max_per_kind])
                if len(names) > max_per_kind:
                    preview += f" (+{len(names) - max_per_kind} more)"
                lines.append(f"  {kind} ({len(names)}): {preview}")

            cross = [e for e in active_edges if e.get("diagram") == "_inferred_"]
            if cross:
                pairs = [
                    f"{active_nodes[e['source']]['name']}<->{active_nodes[e['target']]['name']}"
                    for e in cross[:10]
                    if e["source"] in active_nodes and e["target"] in active_nodes
                ]
                if pairs:
                    lines.append(f"  cross-diagram links ({len(cross)}): " + ", ".join(pairs))

        if self.tasks:
            done = [t["title"] for t in self.tasks if t.get("status") == "done"]
            pending = [t["title"] for t in self.tasks if t.get("status") in ("pending", "in_progress")]
            if done:
                lines.append("Done: " + ", ".join(done[:10]))
            if pending:
                lines.append("Pending: " + ", ".join(pending[:10]))

        active_obs = [o for o in self.observations if o.get("status") == "active"][-6:]
        if active_obs:
            lines.append("Active Notes/Decisions:")
            for o in reversed(active_obs):
                ek = f" [{o['entity_key']}]" if o.get("entity_key") else ""
                lines.append(f"  - ({o['category']}){ek} {o['content']}")

        if self.episodes:
            lines.append("Recent Work:")
            for ep in reversed(self.episodes[-4:]):
                lines.append(f"  - [{ep['created_at']}] {ep['kind']}: {ep['summary']}")

        return "\n".join(lines)

    def to_work_log(self, limit: int = 12) -> str:
        lines: list[str] = []
        if self.tasks:
            lines.append("Tasks:")
            for t in self.tasks:
                dt = f" ({t['diagram_type']})" if t.get("diagram_type") else ""
                lines.append(f"  [{t['status']}] {t['title']}{dt}")
        tl = self.timeline(limit=limit)
        if tl:
            lines.append("Recent Timeline:")
            lines.extend(f"  {item}" for item in tl)
        return "\n".join(lines) if lines else "No work logged yet."
