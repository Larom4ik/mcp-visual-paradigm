"""Smart Layout Engine for UML and ERD diagrams in Visual Paradigm.

Features:
1. Dynamic Bounding Box calculation for nested packages (Package in Package -> Class).
2. Hierarchical DAG Layout for Class Diagrams (Sugiyama-style layer assignment).
3. 3-Tier Columnar Layout for Use Case Diagrams (Actors -> Core Cases -> Sub-cases/Secondary Actors).
4. Foreign-Key Dependency Layout for ER Diagrams.
5. Linear Pipeline Flow Layout for State Machine Diagrams with looped back-transitions.
"""

import math
from typing import Optional
try:
    from core.models import (
        ActivityNode,
        ActivityPartitionNode,
        ActorNode,
        ArtifactNode,
        BaseNode,
        ClassNode,
        ComponentNode,
        DeployNode,
        EntityNode,
        PackageNode,
        RelationModel,
        StateNode,
        UseCaseNode,
    )
    from core.state import ProjectState
except ImportError:
    from ..core.models import (
        ActivityNode,
        ActivityPartitionNode,
        ActorNode,
        ArtifactNode,
        BaseNode,
        ClassNode,
        ComponentNode,
        DeployNode,
        EntityNode,
        PackageNode,
        RelationModel,
        StateNode,
        UseCaseNode,
    )
    from ..core.state import ProjectState


class NodePlacement:
    """Calculated layout coordinates and dimensions for a diagram shape."""

    def __init__(
        self,
        node_id: str,
        shape_id: str,
        x: int,
        y: int,
        width: int = 160,
        height: int = 90,
        parent_shape_id: Optional[str] = None,
    ):
        self.node_id = node_id
        self.shape_id = shape_id
        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.parent_shape_id = parent_shape_id

    @property
    def center_x(self) -> int:
        return self.x + self.width // 2

    @property
    def center_y(self) -> int:
        return self.y + self.height // 2

    @property
    def geometry_str(self) -> str:
        return f"{self.x},{self.y},{self.width},{self.height}"


class BoundingBoxCalculator:
    """Calculates dynamic dimensions for classes, entities, and nested packages bottom-up."""

    HEADER_OFFSET = 32  # Visual Paradigm package tab/header height
    PADDING_X = 20      # Inner horizontal padding
    PADDING_Y = 18      # Inner vertical padding

    @staticmethod
    def calculate_class_dimension(node: ClassNode) -> tuple[int, int]:
        """Compute shape dimensions based on class name, attributes, and full method signatures."""
        attr_count = len(getattr(node, "attributes", []))
        method_count = len(getattr(node, "methods", []))

        lines: list[str] = [getattr(node, "name", "")]
        if getattr(node, "element_type", "") == "Interface":
            lines.append("«Interface»")
        for attr in getattr(node, "attributes", []):
            lines.append(f"+ {attr.name}: {attr.type}")
        for m in getattr(node, "methods", []):
            param_str = ", ".join(f"{p.name}: {p.type}" for p in getattr(m, "params", []))
            lines.append(f"+ {m.name}({param_str}): {getattr(m, 'return_type', 'void')}")

        max_len = max(len(line) for line in lines) if lines else 10
        calc_width = max(170, int(max_len * 6.4) + 26)
        calc_height = max(72, 38 + 18 * attr_count + 18 * method_count)
        return calc_width, calc_height

    @staticmethod
    def calculate_entity_dimension(node: EntityNode) -> tuple[int, int]:
        """Compute shape dimensions for ERD entities based on column names, data types, lengths, and constraints."""
        col_count = len(getattr(node, "columns", []))
        lines: list[str] = [getattr(node, "name", "")]
        for col in getattr(node, "columns", []):
            type_str = col.type
            if getattr(col, "length", None):
                type_str += f"({col.length})"
            pk_suffix = " [PK]" if getattr(col, "is_pk", False) else ""
            fk_suffix = " [FK]" if getattr(col, "is_fk", False) else ""
            lines.append(f"+ {col.name}: {type_str}{pk_suffix}{fk_suffix}")

        max_len = max(len(line) for line in lines) if lines else 10
        calc_width = max(195, int(max_len * 6.8) + 34)
        calc_height = max(80, 42 + 18 * col_count)
        return calc_width, calc_height

    @classmethod
    def calculate_package_bounding_box(
        cls,
        pkg: PackageNode,
        state: ProjectState,
        child_placements: dict[str, NodePlacement],
    ) -> tuple[int, int, int, int]:
        """Calculate (x, y, w, h) enclosing all child classes and nested packages with padding."""
        direct_children: list[NodePlacement] = []

        # 1. Collect direct class placements
        for cid in pkg.class_ids:
            if cid in child_placements:
                direct_children.append(child_placements[cid])

        # 2. Collect nested package placements (already calculated recursively)
        for sub_id in pkg.child_package_ids:
            if sub_id in child_placements:
                direct_children.append(child_placements[sub_id])

        if not direct_children:
            # Empty package default size
            return 50, 50, 220, 140

        min_x = min(p.x for p in direct_children)
        min_y = min(p.y for p in direct_children)
        max_x = max(p.x + p.width for p in direct_children)
        max_y = max(p.y + p.height for p in direct_children)

        x = max(20, min_x - cls.PADDING_X)
        y = max(20, min_y - cls.HEADER_OFFSET - cls.PADDING_Y)
        w = (max_x - min_x) + 2 * cls.PADDING_X
        h = (max_y - min_y) + cls.HEADER_OFFSET + 2 * cls.PADDING_Y
        return x, y, w, h


# ---------------------------------------------------------
# 1. Hierarchical Class Diagram Layout (Sugiyama / Layered DAG)
# ---------------------------------------------------------

class HierarchicalClassLayout:
    """Places classes in distinct vertical layers based on inheritance and containment hierarchy,
    with 2D multi-row grid wrapping for packages."""

    def __init__(
        self,
        start_x: int = 60,
        start_y: int = 60,
        gap_x: int = 60,
        gap_y: int = 100,
        max_packages_per_row: int = 2,
        max_row_width: int = 2400,
    ):
        self.start_x = start_x
        self.start_y = start_y
        self.gap_x = gap_x
        self.gap_y = gap_y
        self.max_packages_per_row = max_packages_per_row
        self.max_row_width = max_row_width

    def _layout_package_subtree(
        self, pkg_id: str, state: ProjectState, visited: Optional[set[str]] = None
    ) -> tuple[dict[str, NodePlacement], int, int]:
        """Recursively computes local placements (relative to 0,0) and bounding dimensions (w, h) for a package."""
        if visited is None:
            visited = set()
        if pkg_id in visited:
            return {}, 190, 110
        visited = visited | {pkg_id}
        pkg = state.packages[pkg_id]
        local_placements: dict[str, NodePlacement] = {}

        # 1. Layout direct classes inside this package
        pkg_classes = [state.classes[cid] for cid in pkg.class_ids if cid in state.classes]
        classes_max_x = 0
        classes_max_y = 0

        if pkg_classes:
            # Prefer clean single vertical column for <=5 classes (no wide half-empty boxes)
            if len(pkg_classes) <= 5:
                cols = 1
            elif len(pkg_classes) <= 10:
                cols = 2
            else:
                cols = 3
            num_rows = int(math.ceil(len(pkg_classes) / cols))
            dims = [BoundingBoxCalculator.calculate_class_dimension(c) for c in pkg_classes]

            col_widths = [0] * cols
            row_heights = [0] * num_rows
            for i, (w, h) in enumerate(dims):
                c = i % cols
                r = i // cols
                col_widths[c] = max(col_widths[c], w)
                row_heights[r] = max(row_heights[r], h)

            start_cls_x = BoundingBoxCalculator.PADDING_X
            start_cls_y = BoundingBoxCalculator.HEADER_OFFSET + BoundingBoxCalculator.PADDING_Y

            col_offsets = [0] * cols
            acc_x = start_cls_x
            for c in range(cols):
                col_offsets[c] = acc_x
                acc_x += col_widths[c] + 28

            row_offsets = [0] * num_rows
            acc_y = start_cls_y
            for r in range(num_rows):
                row_offsets[r] = acc_y
                acc_y += row_heights[r] + 24

            for i, cls_node in enumerate(pkg_classes):
                col = i % cols
                row = i // cols
                w, h = dims[i]
                pos_x = col_offsets[col] + (col_widths[col] - w) // 2
                pos_y = row_offsets[row]

                local_placements[cls_node.id] = NodePlacement(
                    node_id=cls_node.id,
                    shape_id=f"shape_{cls_node.id}",
                    x=pos_x,
                    y=pos_y,
                    width=w,
                    height=h,
                    parent_shape_id=f"shape_{pkg.id}",
                )
                classes_max_x = max(classes_max_x, pos_x + w)
                classes_max_y = max(classes_max_y, pos_y + h)
        else:
            classes_max_y = BoundingBoxCalculator.HEADER_OFFSET

        # 2. Layout nested child packages recursively
        child_pkgs = [state.packages[pid] for pid in pkg.child_package_ids if pid in state.packages]
        if child_pkgs:
            sub_start_y = (classes_max_y + 28) if pkg_classes else (BoundingBoxCalculator.HEADER_OFFSET + BoundingBoxCalculator.PADDING_Y)
            sub_col_x = BoundingBoxCalculator.PADDING_X
            sub_row_y = sub_start_y
            sub_row_max_h = 0
            # Stack <=2 sub-packages vertically (e.g. pages + components inside Client);
            # place 3+ sub-packages side-by-side (up to 3 columns)
            sub_cols = 1 if len(child_pkgs) <= 2 else min(3, len(child_pkgs))
            sub_col_idx = 0

            for cpkg in child_pkgs:
                if cpkg.id in visited:
                    continue
                c_placements, cw, ch = self._layout_package_subtree(cpkg.id, state, visited)
                if sub_col_idx >= sub_cols and sub_col_idx > 0:
                    sub_col_x = BoundingBoxCalculator.PADDING_X
                    sub_row_y += sub_row_max_h + 26
                    sub_row_max_h = 0
                    sub_col_idx = 0

                # Shift child package placements by (sub_col_x, sub_row_y)
                for nid, p in c_placements.items():
                    p.x += sub_col_x
                    p.y += sub_row_y
                    local_placements[nid] = p

                sub_row_max_h = max(sub_row_max_h, ch)
                sub_col_x += cw + 28
                sub_col_idx += 1

        # 3. Calculate tight bounding box of this package
        if local_placements:
            min_x = min(p.x for p in local_placements.values())
            min_y = min(p.y for p in local_placements.values())
            max_x = max(p.x + p.width for p in local_placements.values())
            max_y = max(p.y + p.height for p in local_placements.values())
            pw = max(190, (max_x - min_x) + 2 * BoundingBoxCalculator.PADDING_X)
            ph = max(110, (max_y - min_y) + BoundingBoxCalculator.HEADER_OFFSET + 2 * BoundingBoxCalculator.PADDING_Y)
        else:
            pw, ph = 190, 110

        parent_sid = f"shape_{pkg.parent_package_id}" if pkg.parent_package_id else None
        local_placements[pkg.id] = NodePlacement(
            node_id=pkg.id,
            shape_id=f"shape_{pkg.id}",
            x=0,
            y=0,
            width=pw,
            height=ph,
            parent_shape_id=parent_sid,
        )
        return local_placements, pw, ph

    def layout(self, state: ProjectState) -> dict[str, NodePlacement]:
        placements: dict[str, NodePlacement] = {}
        if not state.classes and not state.packages:
            return placements

        # A. Layout packages in 2D multi-row grid
        root_packages = [
            p for p in state.packages.values()
            if not p.parent_package_id or p.parent_package_id not in state.packages
        ]

        canvas_x = self.start_x
        canvas_y = self.start_y
        row_max_h = 0
        items_in_row = 0

        for rpkg in root_packages:
            r_placements, rw, rh = self._layout_package_subtree(rpkg.id, state)

            # Check if we should wrap to the next row
            if items_in_row > 0 and (items_in_row >= self.max_packages_per_row or (canvas_x + rw > self.max_row_width)):
                canvas_x = self.start_x
                canvas_y += row_max_h + self.gap_y
                row_max_h = 0
                items_in_row = 0

            # Translate all subtree nodes from local (0, 0) to (canvas_x, canvas_y)
            for nid, placement in r_placements.items():
                placement.x += canvas_x
                placement.y += canvas_y
                placements[nid] = placement

            row_max_h = max(row_max_h, rh)
            canvas_x += rw + self.gap_x
            items_in_row += 1

        # B. Layout top-level classes (not in any package) using Hierarchical DAG (Layered)
        top_classes = [
            c for c in state.classes.values()
            if not c.package_id or c.package_id not in state.packages
        ]
        if top_classes:
            base_y = (canvas_y + row_max_h + self.gap_y) if root_packages else self.start_y
            top_placements = self._layout_dag_classes(top_classes, state, base_y=base_y)
            placements.update(top_placements)

        return placements

    def _layout_dag_classes(
        self,
        classes: list[ClassNode],
        state: ProjectState,
        base_y: int,
    ) -> dict[str, NodePlacement]:
        """Compute DAG hierarchical layers: root interfaces/base classes on top, subclasses below."""
        class_ids = {c.id for c in classes}
        in_degree: dict[str, int] = {c.id: 0 for c in classes}
        children_map: dict[str, list[str]] = {c.id: [] for c in classes}

        for rel in state.class_relations:
            if rel.type in ("Generalization", "Realization"):
                # source inherits from target, so target is parent (higher level)
                if rel.source_id in class_ids and rel.target_id in class_ids:
                    in_degree[rel.source_id] += 1
                    children_map[rel.target_id].append(rel.source_id)

        # Level assignment (cycle-safe longest path from roots)
        levels: dict[str, int] = {}
        roots = [cid for cid, deg in in_degree.items() if deg == 0]
        if not roots:
            roots = list(class_ids)

        queue = [(cid, 0) for cid in roots]
        max_steps = max(len(class_ids) * len(class_ids) + 10, 64)
        steps = 0
        while queue and steps < max_steps:
            cid, lvl = queue.pop(0)
            steps += 1
            if lvl > len(class_ids):
                continue
            if cid not in levels or lvl > levels[cid]:
                levels[cid] = lvl
                for child_id in children_map.get(cid, []):
                    queue.append((child_id, lvl + 1))

        # Group by level
        level_groups: dict[int, list[str]] = {}
        for cid in class_ids:
            lvl = levels.get(cid, 0)
            level_groups.setdefault(lvl, []).append(cid)

        # Build undirected neighbor map for barycenter crossing reduction
        neighbors: dict[str, list[str]] = {cid: [] for cid in class_ids}
        for rel in state.class_relations:
            if rel.source_id in class_ids and rel.target_id in class_ids:
                neighbors[rel.source_id].append(rel.target_id)
                neighbors[rel.target_id].append(rel.source_id)

        placements: dict[str, NodePlacement] = {}
        curr_y = base_y
        prev_centers: dict[str, float] = {}

        for lvl in sorted(level_groups.keys()):
            cids_in_level = level_groups[lvl]
            if prev_centers:
                def _barycenter(cid: str) -> float:
                    xs = [prev_centers[n] for n in neighbors.get(cid, []) if n in prev_centers]
                    return (sum(xs) / len(xs)) if xs else 9999.0
                cids_in_level = sorted(cids_in_level, key=_barycenter)

            curr_x = self.start_x
            max_level_h = 80

            for cid in cids_in_level:
                cls_node = state.classes[cid]
                w, h = BoundingBoxCalculator.calculate_class_dimension(cls_node)
                max_level_h = max(max_level_h, h)

                placements[cid] = NodePlacement(
                    node_id=cid,
                    shape_id=f"shape_{cid}",
                    x=curr_x,
                    y=curr_y,
                    width=w,
                    height=h,
                )
                prev_centers[cid] = curr_x + w / 2.0
                curr_x += w + self.gap_x

            curr_y += max_level_h + self.gap_y

        return placements


# ---------------------------------------------------------
# 2. Use Case Diagram Layout (3-Tier Columnar Architecture)
# ---------------------------------------------------------

class UseCaseTierLayout:
    """Arranges Use Case diagrams in 3 clear functional columns from left to right with dynamic spacing."""

    def __init__(self, col1_x: int = 80, col2_x: int = 340, col3_x: int = 760, start_y: int = 60, gap_y: int = 50):
        self.col1_x = col1_x
        self.col2_x = col2_x
        self.col3_x = col3_x
        self.start_y = start_y
        self.gap_y = gap_y

    @staticmethod
    def calculate_uc_dimension(name: str) -> tuple[int, int]:
        """Calculate optimal width and height for a Use Case oval so multi-line text fits neatly."""
        clean_len = len(name)
        # Cap width between 230 and 290 px so ovals don't become massive flattened bars
        w = max(230, min(290, 8 * clean_len + 30))
        # Visual Paradigm wraps text: multi-line needs proportional height
        if clean_len > 55:
            h = 90
        elif clean_len > 32:
            h = 80
        else:
            h = 65
        return w, h

    def layout(self, state: ProjectState) -> dict[str, NodePlacement]:
        placements: dict[str, NodePlacement] = {}

        # 1. Actors: Distinguish secondary/external actors from primary business actors
        primary_actors: list[ActorNode] = []
        secondary_actors: list[ActorNode] = []

        for act in state.actors.values():
            n = act.name.lower()
            if any(k in n for k in ("service", "сервис", "external", "внешн")):
                secondary_actors.append(act)
            else:
                primary_actors.append(act)

        # 2. Distinguish Core Use Cases from Sub-UseCases
        #    Include: Base (source) ..> Included (target)  => target is sub-case
        #    Extend:  Extension (source) ..> Base (target) => source is sub-case
        sub_uc_ids: set[str] = set()
        sub_to_core_map: dict[str, list[str]] = {}
        for rel in state.uc_relations:
            if rel.type == "Include":
                sub_uc_ids.add(rel.target_id)
                sub_to_core_map.setdefault(rel.target_id, []).append(rel.source_id)
            elif rel.type in ("Extend", "Generalization"):
                sub_uc_ids.add(rel.source_id)
                sub_to_core_map.setdefault(rel.source_id, []).append(rel.target_id)

        # Map each core use case to the primary actors that connect to it
        uc_to_actor_ranks: dict[str, list[int]] = {}
        primary_actor_ids = {act.id: idx for idx, act in enumerate(primary_actors)}
        for rel in state.uc_relations:
            if rel.source_id in primary_actor_ids and rel.target_id in state.use_cases:
                uc_to_actor_ranks.setdefault(rel.target_id, []).append(primary_actor_ids[rel.source_id])
            elif rel.target_id in primary_actor_ids and rel.source_id in state.use_cases:
                uc_to_actor_ranks.setdefault(rel.source_id, []).append(primary_actor_ids[rel.target_id])

        # Core cases: sort primarily by connected actor vertical rank to ensure parallel horizontal connections
        uc_keys_list = list(state.use_cases.keys())

        def _core_sort_key(uc: UseCaseNode) -> tuple[float, int]:
            ranks = uc_to_actor_ranks.get(uc.id, [])
            avg_rank = (sum(ranks) / len(ranks)) if ranks else 999.0
            return (avg_rank, uc_keys_list.index(uc.id) if uc.id in uc_keys_list else 0)

        raw_core_cases = [uc for uc in state.use_cases.values() if uc.id not in sub_uc_ids]
        core_cases = sorted(raw_core_cases, key=_core_sort_key)
        core_id_to_order = {uc.id: idx for idx, uc in enumerate(core_cases)}

        # Sub cases: sort by parent core case vertical order so include/extend arrows flow horizontally
        def _sub_sort_key(uc: UseCaseNode) -> tuple[float, int]:
            parents = sub_to_core_map.get(uc.id, [])
            parent_ranks = [core_id_to_order[p] for p in parents if p in core_id_to_order]
            avg_parent_rank = (sum(parent_ranks) / len(parent_ranks)) if parent_ranks else 999.0
            return (avg_parent_rank, uc_keys_list.index(uc.id) if uc.id in uc_keys_list else 0)

        raw_sub_cases = [uc for uc in state.use_cases.values() if uc.id in sub_uc_ids]
        sub_cases = sorted(raw_sub_cases, key=_sub_sort_key)

        # Place Column 2: Core Business Use Cases
        y_col2 = self.start_y
        max_col2_w = 0
        for uc in core_cases:
            w, h = self.calculate_uc_dimension(uc.name)
            max_col2_w = max(max_col2_w, w)
            placements[uc.id] = NodePlacement(
                node_id=uc.id,
                shape_id=f"shape_{uc.id}",
                x=self.col2_x,
                y=y_col2,
                width=w,
                height=h,
            )
            y_col2 += h + self.gap_y

        total_col2_h = max(200, y_col2 - self.start_y)

        # Place Column 3: Included/Extended Sub-UseCases (placed with dynamic gap after Col 2)
        effective_col3_x = max(self.col3_x, self.col2_x + max_col2_w + 140)
        y_col3 = self.start_y
        for uc in sub_cases:
            w, h = self.calculate_uc_dimension(uc.name)
            placements[uc.id] = NodePlacement(
                node_id=uc.id,
                shape_id=f"shape_{uc.id}",
                x=effective_col3_x,
                y=y_col3,
                width=w,
                height=h,
            )
            y_col3 += h + self.gap_y

        for act in secondary_actors:
            placements[act.id] = NodePlacement(
                node_id=act.id,
                shape_id=f"shape_{act.id}",
                x=effective_col3_x + 50,
                y=y_col3,
                width=80,
                height=80,
            )
            y_col3 += 80 + self.gap_y

        # Place Column 1: Primary Actors
        # Distribute primary actors vertically to balance across the height of Core Use Cases
        num_actors = len(primary_actors)
        if num_actors == 1:
            actor_y_positions = [self.start_y + max(0, (total_col2_h - 80) // 2)]
        elif num_actors > 1:
            step = max(110, (total_col2_h - 80) // (num_actors - 1))
            actor_y_positions = [self.start_y + i * step for i in range(num_actors)]
        else:
            actor_y_positions = []

        for i, act in enumerate(primary_actors):
            placements[act.id] = NodePlacement(
                node_id=act.id,
                shape_id=f"shape_{act.id}",
                x=self.col1_x,
                y=actor_y_positions[i],
                width=80,
                height=80,
            )

        return placements


# ---------------------------------------------------------
# 3. ER Diagram Layout (FK Dependency Directed Flow)
# ---------------------------------------------------------

class ERDClusterLayout:
    """Arranges Database Entities by dependency order into a globally balanced 2D grid: root tables on top, child tables below."""

    def __init__(
        self,
        start_x: int = 60,
        start_y: int = 60,
        gap_x: int = 90,
        gap_y: int = 110,
        max_cols: Optional[int] = None,
    ):
        self.start_x = start_x
        self.start_y = start_y
        self.gap_x = gap_x
        self.gap_y = gap_y
        self.max_cols = max_cols

    def layout(self, state: ProjectState) -> dict[str, NodePlacement]:
        placements: dict[str, NodePlacement] = {}
        if not state.entities and not state.db_views and not state.db_procedures and not state.db_sequences:
            return placements

        # 1. Topological partitioning by dependency depth
        layer0: list[EntityNode] = []
        layer1: list[EntityNode] = []
        layer_junction: list[EntityNode] = []

        for ent in state.entities.values():
            fk_count = sum(1 for c in ent.columns if c.is_fk)
            if fk_count >= 2:
                layer_junction.append(ent)  # Many-to-Many junction table
            elif fk_count == 1:
                layer1.append(ent)          # Dependent child table
            else:
                layer0.append(ent)          # Independent parent table

        ordered_entities = layer0 + layer1 + layer_junction
        total_n = len(ordered_entities)

        # 2. Determine optimal column count based on total entity count
        if total_n <= 3:
            cols = total_n
        elif total_n == 4:
            cols = 2
        elif total_n in (5, 6):
            cols = 3
        elif total_n in (7, 8):
            cols = 4
        elif total_n == 9:
            cols = 3
        elif total_n in (10, 11, 12):
            cols = 4
        elif total_n in (13, 14, 15):
            cols = 5 if total_n == 15 else 4
        elif total_n == 16:
            cols = 4
        else:
            cols = max(3, min(6, int(math.ceil(math.sqrt(total_n * 1.25)))))

        if self.max_cols and cols > self.max_cols:
            cols = self.max_cols

        # 3. Calculate balanced row capacities so rows differ by at most 1 item
        num_rows = max(1, int(math.ceil(total_n / cols)))
        base_per_row = total_n // num_rows
        remainder = total_n % num_rows
        row_sizes = [base_per_row + (1 if r < remainder else 0) for r in range(num_rows)]

        row_entities: list[list[EntityNode]] = []
        idx = 0
        for sz in row_sizes:
            row_entities.append(ordered_entities[idx : idx + sz])
            idx += sz

        # 4. Place each row on the canvas, aligning dependent tables under parents
        curr_y = self.start_y
        entity_centers: dict[str, float] = {}

        for r_idx, row in enumerate(row_entities):
            if not row:
                continue

            # In rows 1+, sort entities so they sit close to their referenced parent tables
            if r_idx > 0 and entity_centers:
                def _affinity_key(ent: EntityNode) -> float:
                    parent_xs: list[float] = []
                    for rel in state.er_relations:
                        if rel.source_id == ent.id and rel.target_id in entity_centers:
                            parent_xs.append(entity_centers[rel.target_id])
                        elif rel.target_id == ent.id and rel.source_id in entity_centers:
                            parent_xs.append(entity_centers[rel.source_id])
                    if not parent_xs:
                        for c in ent.columns:
                            if c.is_fk and c.name.lower().endswith(("_id", "id")):
                                base_name = c.name.lower()[:-3] if c.name.lower().endswith("_id") else c.name.lower()[:-2]
                                for p_id, p_x in entity_centers.items():
                                    p_ent = state.entities.get(p_id)
                                    if p_ent and base_name in p_ent.name.lower():
                                        parent_xs.append(p_x)
                    return (sum(parent_xs) / len(parent_xs)) if parent_xs else 9999.0

                row = sorted(row, key=_affinity_key)

            curr_x = self.start_x
            row_max_h = 80
            for ent in row:
                w, h = BoundingBoxCalculator.calculate_entity_dimension(ent)
                row_max_h = max(row_max_h, h)
                placement = NodePlacement(
                    node_id=ent.id,
                    shape_id=f"shape_{ent.id}",
                    x=curr_x,
                    y=curr_y,
                    width=w,
                    height=h,
                )
                placements[ent.id] = placement
                entity_centers[ent.id] = curr_x + w / 2.0
                curr_x += w + self.gap_x

            curr_y += row_max_h + self.gap_y

        # 5. Place supplementary ERD objects (Views, Procedures/Functions, Sequences) in clean rows below
        extras: list[tuple[str, int, int]] = []
        for vid, v in state.db_views.items():
            vw = max(210, len(v.name) * 9 + 60)
            vh = max(85, 42 + len(v.columns) * 20)
            extras.append((vid, vw, vh))
        for pid, p in state.db_procedures.items():
            pw = max(210, len(p.name) * 9 + 60)
            ph = max(75, 42 + len(p.params) * 18)
            extras.append((pid, pw, ph))
        for sid, s in state.db_sequences.items():
            sw = max(180, len(s.name) * 9 + 50)
            extras.append((sid, sw, 68))

        if extras:
            curr_x = self.start_x
            row_h = 0
            for idx_e, (eid, ew, eh) in enumerate(extras):
                if idx_e > 0 and idx_e % 4 == 0:
                    curr_x = self.start_x
                    curr_y += row_h + self.gap_y
                    row_h = 0
                placements[eid] = NodePlacement(node_id=eid, shape_id=f"shape_{eid}", x=curr_x, y=curr_y, width=ew, height=eh)
                curr_x += ew + self.gap_x
                row_h = max(row_h, eh)

        return placements


# ---------------------------------------------------------
# 4. State Machine Diagram Layout (Layered Branch-Aware Pipeline)
# ---------------------------------------------------------

class StateMachineFlowLayout:
    """Arranges states left-to-right by BFS distance from Initial, stacking parallel branches vertically."""

    def __init__(self, start_x: int = 60, start_y: int = 120, gap_x: int = 150, gap_y: int = 90):
        self.start_x = start_x
        self.start_y = start_y
        self.gap_x = gap_x
        self.gap_y = gap_y

    @staticmethod
    def _state_dim(st: StateNode) -> tuple[int, int]:
        if st.type in ("Initial", "Final", "ShallowHistory", "DeepHistory", "Terminate"):
            return 28, 28
        if st.type in ("Junction", "EntryPoint", "ExitPoint"):
            return 20, 20
        if st.type == "Choice":
            return 40, 40
        if st.type in ("Fork", "Join"):
            return 10, 120
        lines = [st.name]
        if getattr(st, "entry_action", ""):
            lines.append(f"entry / {st.entry_action}")
        if getattr(st, "do_activity", ""):
            lines.append(f"do / {st.do_activity}")
        if getattr(st, "exit_action", ""):
            lines.append(f"exit / {st.exit_action}")
        max_len = max(len(line) for line in lines)
        w = max(150, int(max_len * 8.5) + 36)
        h = max(60, 42 + 20 * (len(lines) - 1))
        return w, h

    def layout(self, state: ProjectState) -> dict[str, NodePlacement]:
        placements: dict[str, NodePlacement] = {}
        if not state.states:
            return placements

        initial_states = [s for s in state.states.values() if s.type == "Initial"]
        final_states = [s for s in state.states.values() if s.type == "Final"]

        # Assign BFS column depth from Initial states
        depth_map: dict[str, int] = {}
        queue: list[tuple[str, int]] = [(s.id, 0) for s in initial_states]
        for s in initial_states:
            depth_map[s.id] = 0

        while queue:
            sid, d = queue.pop(0)
            for tr in state.transitions:
                if tr.source_id == sid and tr.target_id in state.states and tr.target_id not in depth_map:
                    depth_map[tr.target_id] = d + 1
                    queue.append((tr.target_id, d + 1))

        # Place unreached non-final states after reachable ones
        max_non_final_d = max(
            (d for sid, d in depth_map.items() if state.states[sid].type != "Final"),
            default=0,
        )
        for s in state.states.values():
            if s.id not in depth_map:
                if s.type == "Final":
                    depth_map[s.id] = max_non_final_d + 1
                else:
                    max_non_final_d += 1
                    depth_map[s.id] = max_non_final_d

        # Group by column depth
        cols: dict[int, list[StateNode]] = {}
        for sid, d in depth_map.items():
            cols.setdefault(d, []).append(state.states[sid])

        # Compute max column height to vertically center single-node columns
        col_heights: dict[int, int] = {}
        for d, nodes in cols.items():
            dims = [self._state_dim(n) for n in nodes]
            col_heights[d] = sum(h for _, h in dims) + max(0, len(nodes) - 1) * self.gap_y
        max_total_h = max(col_heights.values(), default=80)

        curr_x = self.start_x
        for d in sorted(cols.keys()):
            nodes = cols[d]
            col_w = 0
            start_col_y = self.start_y + max(0, (max_total_h - col_heights[d]) // 2)
            curr_y = start_col_y

            for st in nodes:
                w, h = self._state_dim(st)
                col_w = max(col_w, w)
                placements[st.id] = NodePlacement(
                    node_id=st.id,
                    shape_id=f"shape_{st.id}",
                    x=curr_x,
                    y=curr_y,
                    width=w,
                    height=h,
                )
                curr_y += h + self.gap_y

            curr_x += col_w + self.gap_x

        return placements


# ---------------------------------------------------------
# 5. Activity Diagram Flow & Swimlane Layout Engine
# ---------------------------------------------------------

class ActivityFlowLayout:
    """Calculates top-to-bottom DAG execution flow with Decision/Fork branching and Flow-Aligned Swimlanes."""

    def __init__(self, start_x: int = 350, start_y: int = 60, gap_y: int = 65, col_gap_x: int = 80) -> None:
        self.start_x = start_x
        self.start_y = start_y
        self.gap_y = gap_y
        self.col_gap_x = col_gap_x

    def _compute_depths(self, state: "ProjectState") -> dict[str, int]:
        initial_nodes = [n for n in state.activity_nodes.values() if n.type == "Initial"]
        final_nodes = [n for n in state.activity_nodes.values() if n.type in ("Final", "FlowFinal")]
        intermediate_nodes = [n for n in state.activity_nodes.values() if n.type not in ("Initial", "Final", "FlowFinal")]

        depth_map: dict[str, int] = {init.id: 0 for init in initial_nodes}
        # Cycle-safe longest-path relaxation (capped at len(nodes))
        max_depth_cap = max(len(state.activity_nodes), 1)
        changed = True
        iterations = 0
        while changed and iterations < max_depth_cap:
            changed = False
            iterations += 1
            for flow in state.activity_flows:
                if flow.source_id in depth_map and flow.target_id in state.activity_nodes:
                    new_depth = min(depth_map[flow.source_id] + 1, max_depth_cap)
                    if flow.target_id not in depth_map or depth_map[flow.target_id] < new_depth:
                        depth_map[flow.target_id] = new_depth
                        changed = True

        for node in intermediate_nodes:
            if node.id not in depth_map:
                depth_map[node.id] = 1

        max_depth = max((d for nid, d in depth_map.items() if state.activity_nodes[nid].type not in ("Final", "FlowFinal")), default=0)
        for f in final_nodes:
            if f.id not in depth_map:
                depth_map[f.id] = max_depth + 1
        return depth_map

    def layout(self, state: "ProjectState") -> dict[str, NodePlacement]:
        placements: dict[str, NodePlacement] = {}
        if not state.activity_nodes:
            return placements

        depth_map = self._compute_depths(state)

        # Check if partitions (swimlanes) are defined
        if state.activity_partitions:
            lane_order = list(state.activity_partitions.keys())
            first_part_id = lane_order[0]
            header_h = 40

            # Map every node to a lane (unassigned nodes fall back to first lane so none are lost)
            node_to_lane: dict[str, str] = {}
            for pid, part in state.activity_partitions.items():
                for nid in part.activity_node_ids:
                    if nid in state.activity_nodes:
                        node_to_lane[nid] = pid
            for nid, node in state.activity_nodes.items():
                if nid not in node_to_lane:
                    if node.partition_id and node.partition_id in state.activity_partitions:
                        node_to_lane[nid] = node.partition_id
                    else:
                        node_to_lane[nid] = first_part_id

            # Group nodes by (depth, lane) to handle parallel nodes in the same lane/depth
            cells: dict[tuple[int, str], list[ActivityNode]] = {}
            for nid, node in state.activity_nodes.items():
                d = depth_map.get(nid, 0)
                lid = node_to_lane[nid]
                cells.setdefault((d, lid), []).append(node)

            # Calculate dynamic width for each lane based on widest row inside that lane
            lane_widths: dict[str, int] = {}
            for lid in lane_order:
                max_row_w = 260
                for (d, c_lid), c_nodes in cells.items():
                    if c_lid != lid:
                        continue
                    row_w = sum(self._calculate_node_dimension(n)[0] for n in c_nodes) + max(0, len(c_nodes) - 1) * 30 + 60
                    max_row_w = max(max_row_w, row_w)
                lane_widths[lid] = max_row_w

            # Compute X origin of each lane
            lane_x_map: dict[str, int] = {}
            curr_lane_x = 60
            for lid in lane_order:
                lane_x_map[lid] = curr_lane_x
                curr_lane_x += lane_widths[lid]

            # Compute Y position of each topological depth row across ALL lanes
            all_depths = sorted({depth_map.get(nid, 0) for nid in state.activity_nodes})
            curr_y = self.start_y + header_h + 30
            for d in all_depths:
                row_max_h = 30
                for lid in lane_order:
                    c_nodes = cells.get((d, lid), [])
                    if not c_nodes:
                        continue
                    total_w = sum(self._calculate_node_dimension(n)[0] for n in c_nodes) + max(0, len(c_nodes) - 1) * 30
                    nx = lane_x_map[lid] + (lane_widths[lid] - total_w) // 2
                    for node in c_nodes:
                        w, h = self._calculate_node_dimension(node)
                        row_max_h = max(row_max_h, h)
                        placements[node.id] = NodePlacement(
                            node_id=node.id,
                            shape_id=f"shape_{node.id}",
                            x=nx,
                            y=curr_y,
                            width=w,
                            height=h,
                            parent_shape_id=f"shape_{lid}",
                        )
                        nx += w + 30
                curr_y += row_max_h + self.gap_y

            total_lane_h = max(420, curr_y - self.start_y + 30)
            for lid in lane_order:
                placements[lid] = NodePlacement(
                    node_id=lid,
                    shape_id=f"shape_{lid}",
                    x=lane_x_map[lid],
                    y=self.start_y,
                    width=lane_widths[lid],
                    height=total_lane_h,
                )
            return placements

        # Single pipeline / directed graph flow (no swimlanes)
        layers: dict[int, list[ActivityNode]] = {}
        for nid, depth in depth_map.items():
            node = state.activity_nodes.get(nid)
            if node:
                layers.setdefault(depth, []).append(node)

        curr_y = self.start_y
        for depth in sorted(layers.keys()):
            layer_nodes = layers[depth]
            total_layer_w = sum(self._calculate_node_dimension(n)[0] for n in layer_nodes) + (len(layer_nodes) - 1) * self.col_gap_x
            start_x = max(60, self.start_x - total_layer_w // 2)

            node_x = start_x
            max_h = 0
            for node in layer_nodes:
                w, h = self._calculate_node_dimension(node)
                placements[node.id] = NodePlacement(
                    node_id=node.id,
                    shape_id=f"shape_{node.id}",
                    x=node_x,
                    y=curr_y,
                    width=w,
                    height=h,
                )
                node_x += w + self.col_gap_x
                if h > max_h:
                    max_h = h

            curr_y += max_h + self.gap_y

        return placements

    def _calculate_node_dimension(self, node: ActivityNode) -> tuple[int, int]:
        if node.type in ("Initial", "Final", "FlowFinal"):
            return 24, 24
        elif node.type in ("Decision", "Merge"):
            return 40, 40
        elif node.type in ("Fork", "Join"):
            return 90, 8
        else:
            w = max(160, int(len(node.name) * 8.5) + 36)
            return w, 50


# ---------------------------------------------------------
# 6. Deployment Diagram Topology Layout Engine
# ---------------------------------------------------------

class DeploymentTopologyLayout:
    """Calculates tiered layout for nodes, nested execution environments, and deployed artifacts."""

    def __init__(self, start_x: int = 60, start_y: int = 80, tier_gap_x: int = 140, node_gap_y: int = 70) -> None:
        self.start_x = start_x
        self.start_y = start_y
        self.tier_gap_x = tier_gap_x
        self.node_gap_y = node_gap_y

    def _layout_node_subtree(
        self,
        node: DeployNode,
        state: "ProjectState",
        child_nodes_map: dict[str, list[DeployNode]],
        visited: Optional[set[str]] = None,
    ) -> tuple[dict[str, NodePlacement], int, int]:
        """Recursively lay out a deployment node with its nested child nodes and artifacts (relative to 0,0)."""
        if visited is None:
            visited = set()
        if node.id in visited:
            return {}, 240, 120
        visited = visited | {node.id}
        local: dict[str, NodePlacement] = {}
        pad_x = 24
        header_h = 52
        gap_y = 14

        node_artifacts = [
            art for art in state.deployment_artifacts.values()
            if art.deployed_on_node_id == node.id or art.id in node.deployed_artifact_ids
        ]
        child_nodes = child_nodes_map.get(node.id, [])

        inner_w = max(240, int(len(node.name) * 9) + 48)
        curr_y = header_h

        # 1. Direct artifacts on this node
        for art in node_artifacts:
            aw = max(180, int(len(art.name) * 8.5) + 32)
            ah = 42
            inner_w = max(inner_w, aw + 2 * pad_x)
            local[art.id] = NodePlacement(
                node_id=art.id,
                shape_id=f"shape_{art.id}",
                x=pad_x,
                y=curr_y,
                width=aw,
                height=ah,
                parent_shape_id=f"shape_{node.id}",
            )
            curr_y += ah + gap_y

        # 2. Nested child nodes (e.g. ExecutionEnvironment inside physical Node)
        for child in child_nodes:
            if child.id in visited:
                continue
            c_local, cw, ch = self._layout_node_subtree(child, state, child_nodes_map, visited)
            inner_w = max(inner_w, cw + 2 * pad_x)
            for cid, cp in c_local.items():
                cp.x += pad_x
                cp.y += curr_y
                if cid == child.id:
                    cp.parent_shape_id = f"shape_{node.id}"
                local[cid] = cp
            curr_y += ch + gap_y

        # Center direct artifacts horizontally inside final node width
        for art in node_artifacts:
            if art.id in local:
                local[art.id].x = (inner_w - local[art.id].width) // 2

        total_h = max(120, curr_y + 18)
        local[node.id] = NodePlacement(
            node_id=node.id,
            shape_id=f"shape_{node.id}",
            x=0,
            y=0,
            width=inner_w,
            height=total_h,
            parent_shape_id=f"shape_{node.parent_node_id}" if node.parent_node_id else None,
        )
        return local, inner_w, total_h

    def layout(self, state: "ProjectState") -> dict[str, NodePlacement]:
        placements: dict[str, NodePlacement] = {}
        if not state.deployment_nodes:
            return placements

        child_nodes_map: dict[str, list[DeployNode]] = {}
        root_nodes: list[DeployNode] = []
        for node in state.deployment_nodes.values():
            if node.parent_node_id and node.parent_node_id in state.deployment_nodes and node.parent_node_id != node.id:
                child_nodes_map.setdefault(node.parent_node_id, []).append(node)
            else:
                root_nodes.append(node)

        # Categorize root nodes into 4 architectural tiers (name semantics first, Device fallback last)
        tiers: dict[int, list[DeployNode]] = {0: [], 1: [], 2: [], 3: []}
        for node in root_nodes:
            name_lower = node.name.lower()
            if any(k in name_lower for k in ("db", "database", "postgres", "sql", "mysql", "redis", "mongo", "storage", "s3", "kafka", "rabbit", "cache")):
                tiers[3].append(node)
            elif any(k in name_lower for k in ("gateway", "proxy", "nginx", "balancer", "ingress", "edge", "router", "cdn")):
                tiers[1].append(node)
            elif any(k in name_lower for k in ("client", "browser", "mobile", "frontend", "desktop", "user pc", "workstation")):
                tiers[0].append(node)
            elif any(k in name_lower for k in ("server", "app", "api", "backend", "service", "worker", "cluster")):
                tiers[2].append(node)
            elif node.node_type == "Device":
                tiers[0].append(node)
            else:
                tiers[2].append(node)

        curr_x = self.start_x
        active_tiers = [t for t in sorted(tiers.keys()) if tiers[t]]

        for tier_idx in active_tiers:
            nodes_in_tier = tiers[tier_idx]
            curr_y = self.start_y
            max_tier_w = 280

            for node in nodes_in_tier:
                sub_placements, nw, nh = self._layout_node_subtree(node, state, child_nodes_map)
                for nid, p in sub_placements.items():
                    p.x += curr_x
                    p.y += curr_y
                    placements[nid] = p
                curr_y += nh + self.node_gap_y
                max_tier_w = max(max_tier_w, nw)

            curr_x += max_tier_w + self.tier_gap_x

        # Equalize height of top-level tier nodes across horizontal deployment tiers
        if len(active_tiers) >= 2:
            root_ids_in_tiers = [n.id for t in active_tiers for n in tiers[t] if len(tiers[t]) == 1]
            if len(root_ids_in_tiers) == len(active_tiers):
                max_h = max(placements[nid].height for nid in root_ids_in_tiers if nid in placements)
                for nid in root_ids_in_tiers:
                    if nid in placements:
                        placements[nid].height = max_h

        return placements


# ---------------------------------------------------------
# 7. Component Diagram Architecture Layout Engine
# ---------------------------------------------------------

class ComponentArchitectureLayout:
    """Calculates clean left-to-right layered layout for UML Components, nested sub-components, and Interfaces."""

    def __init__(self, start_x: int = 60, start_y: int = 80, col_gap_x: int = 120, row_gap_y: int = 65) -> None:
        self.start_x = start_x
        self.start_y = start_y
        self.col_gap_x = col_gap_x
        self.row_gap_y = row_gap_y

    def _layout_subtree(
        self,
        comp: ComponentNode,
        children_map: dict[str, list[ComponentNode]],
        visited: Optional[set[str]] = None,
    ) -> tuple[dict[str, NodePlacement], int, int]:
        if visited is None:
            visited = set()
        if comp.id in visited:
            return {}, 140, 54
        visited = visited | {comp.id}
        local: dict[str, NodePlacement] = {}
        kids = [k for k in children_map.get(comp.id, []) if k.id not in visited]
        if not kids:
            if comp.component_type == "Interface":
                # Native UML Ball / Socket lollipop interface (24x24 circle/semicircle)
                w = 24
                h = 24
            else:
                w = max(140, int(len(comp.name) * 6.8) + 40)
                h = 54
            local[comp.id] = NodePlacement(
                node_id=comp.id,
                shape_id=f"shape_{comp.id}",
                x=0,
                y=0,
                width=w,
                height=h,
                parent_shape_id=f"shape_{comp.parent_component_id}" if comp.parent_component_id else None,
            )
            return local, w, h

        pad_x = 22
        header_h = 58 if comp.component_type != "Package" else 46
        gap_x = 28
        gap_y = 20

        # Split direct leaf children vs nested sub-containers so a package with both
        # places direct components in a left column and nested sub-packages in a right column.
        leaf_kids = [k for k in kids if k.id not in children_map and k.component_type != "Package"]
        container_kids = [k for k in kids if k.id in children_map or k.component_type == "Package"]

        if leaf_kids and container_kids:
            left_y = header_h
            left_w = 0
            left_entries: list[tuple[ComponentNode, dict[str, NodePlacement], int, int]] = []
            for kid in leaf_kids:
                k_local, kw, kh = self._layout_subtree(kid, children_map, visited)
                left_entries.append((kid, k_local, kw, kh))
                left_w = max(left_w, kw)

            for kid, k_local, kw, kh in left_entries:
                x_off = pad_x + (left_w - kw) // 2
                for nid, kp in k_local.items():
                    kp.x += x_off
                    kp.y += left_y
                    if nid == kid.id:
                        kp.parent_shape_id = f"shape_{comp.id}"
                    local[nid] = kp
                left_y += kh + gap_y

            right_x = pad_x + left_w + gap_x
            right_y = header_h
            right_w = 0
            for kid in container_kids:
                k_local, kw, kh = self._layout_subtree(kid, children_map, visited)
                right_w = max(right_w, kw)
                for nid, kp in k_local.items():
                    kp.x += right_x
                    kp.y += right_y
                    if nid == kid.id:
                        kp.parent_shape_id = f"shape_{comp.id}"
                    local[nid] = kp
                right_y += kh + gap_y

            inner_w = max(int(len(comp.name) * 7.2) + 50, pad_x + left_w + gap_x + right_w + pad_x)
            total_h = max(120, max(left_y, right_y) + 6)
        else:
            entries: list[tuple[ComponentNode, dict[str, NodePlacement], int, int]] = []
            max_kid_w = 0
            for kid in kids:
                k_local, kw, kh = self._layout_subtree(kid, children_map, visited)
                entries.append((kid, k_local, kw, kh))
                max_kid_w = max(max_kid_w, kw)

            inner_w = max(190, int(len(comp.name) * 7.2) + 50, max_kid_w + 2 * pad_x)
            curr_y = header_h
            for kid, k_local, kw, kh in entries:
                x_off = (inner_w - kw) // 2
                for nid, kp in k_local.items():
                    kp.x += x_off
                    kp.y += curr_y
                    if nid == kid.id:
                        kp.parent_shape_id = f"shape_{comp.id}"
                    local[nid] = kp
                curr_y += kh + gap_y
            total_h = max(120, curr_y + 6)

        local[comp.id] = NodePlacement(
            node_id=comp.id,
            shape_id=f"shape_{comp.id}",
            x=0,
            y=0,
            width=inner_w,
            height=total_h,
            parent_shape_id=f"shape_{comp.parent_component_id}" if comp.parent_component_id else None,
        )
        return local, inner_w, total_h

    def layout(self, state: "ProjectState") -> dict[str, NodePlacement]:
        placements: dict[str, NodePlacement] = {}
        if not state.components:
            return placements

        children_map: dict[str, list[ComponentNode]] = {}
        roots: list[ComponentNode] = []
        for comp in state.components.values():
            if comp.parent_component_id and comp.parent_component_id in state.components and comp.parent_component_id != comp.id:
                children_map.setdefault(comp.parent_component_id, []).append(comp)
            else:
                roots.append(comp)

        root_ids = {c.id for c in roots}
        # Map any nested node up to its root for column depth assignment
        def _root_of(cid: str) -> str:
            seen = set()
            curr = cid
            while curr in state.components and state.components[curr].parent_component_id in state.components and curr not in seen:
                seen.add(curr)
                curr = state.components[curr].parent_component_id  # type: ignore
            return curr

        depth: dict[str, int] = {r.id: 0 for r in roots}
        for _ in range(len(roots) + 1):
            changed = False
            for rel in state.component_relations:
                rs = _root_of(rel.source_id)
                rt = _root_of(rel.target_id)
                if rs in root_ids and rt in root_ids and rs != rt:
                    # Place Interface between Consumer (Usage) and Provider (Realization/Dependency)
                    # so flow reads left-to-right: Consumer -> Interface -> Provider -> Database
                    tgt_is_iface = state.components[rt].component_type == "Interface"
                    if rel.type == "Realization" or (rel.type == "Dependency" and tgt_is_iface):
                        upstream, downstream = rt, rs
                    else:
                        upstream, downstream = rs, rt
                    if depth[downstream] < depth[upstream] + 1 and depth[upstream] + 1 <= len(roots):
                        depth[downstream] = depth[upstream] + 1
                        changed = True
            if not changed:
                break

        cols: dict[int, list[ComponentNode]] = {}
        for r in roots:
            cols.setdefault(depth.get(r.id, 0), []).append(r)

        col_subtrees: dict[int, list[tuple[dict[str, NodePlacement], int, int]]] = {}
        col_heights: dict[int, int] = {}
        col_widths: dict[int, int] = {}
        for col_idx in sorted(cols.keys()):
            entries = [self._layout_subtree(comp, children_map) for comp in cols[col_idx]]
            col_subtrees[col_idx] = entries
            col_heights[col_idx] = sum(ch for _, _, ch in entries) + max(0, len(entries) - 1) * self.row_gap_y
            is_iface_only = all(c.component_type == "Interface" for c in cols[col_idx])
            col_widths[col_idx] = max([cw for _, cw, _ in entries] + [40 if is_iface_only else 180])

        max_total_h = max(col_heights.values(), default=200)
        curr_x = self.start_x
        for col_idx in sorted(cols.keys()):
            curr_y = self.start_y + max(0, (max_total_h - col_heights[col_idx]) // 2)
            for sub_p, cw, ch in col_subtrees[col_idx]:
                x_off = curr_x + (col_widths[col_idx] - cw) // 2
                for nid, p in sub_p.items():
                    p.x += x_off
                    p.y += curr_y
                    placements[nid] = p
                curr_y += ch + self.row_gap_y
            curr_x += col_widths[col_idx] + self.col_gap_x

        # Align standalone interfaces vertically with their Usage consumer so the socket "(" faces cleanly right
        for comp in roots:
            if comp.component_type != "Interface" or comp.id not in placements:
                continue
            usage_ys = [
                placements[rel.source_id].y + placements[rel.source_id].height // 2
                for rel in state.component_relations
                if rel.target_id == comp.id and rel.type == "Usage" and rel.source_id in placements
            ]
            if usage_ys:
                avg_y = sum(usage_ys) // len(usage_ys)
                placements[comp.id].y = max(self.start_y, avg_y - placements[comp.id].height // 2)

        return placements


# ---------------------------------------------------------
# Waypoint & Orthogonal Edge Routing Engine
# ---------------------------------------------------------

class WaypointRoutingEngine:
    """Calculates clean orthogonal (rectilinear) multi-point routes with port distribution."""

    @staticmethod
    def _port_offset(length: int, port_index: int, port_count: int) -> int:
        if port_count <= 1:
            return length // 2
        # Spread ports cleanly between 20% and 80% of the side length
        margin = max(14, int(length * 0.2))
        usable = max(1, length - 2 * margin)
        return margin + int(round(usable * port_index / float(port_count - 1)))

    @staticmethod
    def calculate_orthogonal_route(
        src: NodePlacement,
        tgt: NodePlacement,
        is_loopback: bool = False,
        src_port: tuple[int, int] = (0, 1),
        tgt_port: tuple[int, int] = (0, 1),
        channel_offset: int = 0,
    ) -> list[tuple[int, int]]:
        """Compute clean orthogonal (rectilinear) polyline waypoints [(x,y), ...]."""
        s_idx, s_cnt = src_port
        t_idx, t_cnt = tgt_port

        # Self-loop or explicit loopback: route cleanly over the top
        if is_loopback or src.node_id == tgt.node_id:
            arc_y = min(src.y, tgt.y) - 42 - abs(channel_offset) * 18
            sx = src.x + WaypointRoutingEngine._port_offset(src.width, s_idx, s_cnt)
            tx = tgt.x + WaypointRoutingEngine._port_offset(tgt.width, t_idx, t_cnt)
            if src.node_id == tgt.node_id:
                sx = src.x + int(src.width * 0.35)
                tx = src.x + int(src.width * 0.70)
            return [(sx, src.y), (sx, arc_y), (tx, arc_y), (tx, tgt.y)]

        # Left-to-right flow
        if tgt.x >= src.x + src.width:
            sy = src.y + WaypointRoutingEngine._port_offset(src.height, s_idx, s_cnt)
            ty = tgt.y + WaypointRoutingEngine._port_offset(tgt.height, t_idx, t_cnt)
            sx = src.x + src.width
            tx = tgt.x
            if abs(sy - ty) <= 4:
                return [(sx, sy), (tx, ty)]
            mid_x = (sx + tx) // 2 + channel_offset * 14
            mid_x = max(sx + 14, min(tx - 14, mid_x))
            return [(sx, sy), (mid_x, sy), (mid_x, ty), (tx, ty)]

        # Right-to-left flow
        if src.x >= tgt.x + tgt.width:
            sy = src.y + WaypointRoutingEngine._port_offset(src.height, s_idx, s_cnt)
            ty = tgt.y + WaypointRoutingEngine._port_offset(tgt.height, t_idx, t_cnt)
            sx = src.x
            tx = tgt.x + tgt.width
            if abs(sy - ty) <= 4:
                return [(sx, sy), (tx, ty)]
            mid_x = (sx + tx) // 2 + channel_offset * 14
            mid_x = max(tx + 14, min(sx - 14, mid_x))
            return [(sx, sy), (mid_x, sy), (mid_x, ty), (tx, ty)]

        # Bottom-to-top flow (e.g. Generalization)
        if src.y >= tgt.y + tgt.height:
            sx = src.x + WaypointRoutingEngine._port_offset(src.width, s_idx, s_cnt)
            tx = tgt.x + WaypointRoutingEngine._port_offset(tgt.width, t_idx, t_cnt)
            sy = src.y
            ty = tgt.y + tgt.height
            if abs(sx - tx) <= 4:
                return [(sx, sy), (tx, ty)]
            mid_y = (sy + ty) // 2 + channel_offset * 14
            mid_y = max(ty + 14, min(sy - 14, mid_y))
            return [(sx, sy), (sx, mid_y), (tx, mid_y), (tx, ty)]

        # Top-to-bottom flow
        if tgt.y >= src.y + src.height:
            sx = src.x + WaypointRoutingEngine._port_offset(src.width, s_idx, s_cnt)
            tx = tgt.x + WaypointRoutingEngine._port_offset(tgt.width, t_idx, t_cnt)
            sy = src.y + src.height
            ty = tgt.y
            if abs(sx - tx) <= 4:
                return [(sx, sy), (tx, ty)]
            mid_y = (sy + ty) // 2 + channel_offset * 14
            mid_y = max(sy + 14, min(ty - 14, mid_y))
            return [(sx, sy), (sx, mid_y), (tx, mid_y), (tx, ty)]

        # Overlapping/nested fallback: L-bend from right edge to top/bottom
        return [(src.center_x, src.center_y), (tgt.center_x, src.center_y), (tgt.center_x, tgt.center_y)]

    @staticmethod
    def calculate_waypoints(
        src: NodePlacement,
        tgt: NodePlacement,
        is_loopback: bool = False,
    ) -> tuple[tuple[int, int], tuple[int, int]]:
        """Backwards-compatible 2-endpoint helper returning (start, end)."""
        pts = WaypointRoutingEngine.calculate_orthogonal_route(src, tgt, is_loopback=is_loopback)
        return pts[0], pts[-1]


# ---------------------------------------------------------
# 8. Layouts for Additional UML 2.5 Diagrams & DFD
# ---------------------------------------------------------

class ObjectDiagramLayout:
    """Balanced grid layout for UML Object Diagram instances with slot-aware sizing."""

    def __init__(self, start_x: int = 70, start_y: int = 70, gap_x: int = 90, gap_y: int = 80):
        self.start_x = start_x
        self.start_y = start_y
        self.gap_x = gap_x
        self.gap_y = gap_y

    def layout(self, state: ProjectState) -> dict[str, NodePlacement]:
        placements: dict[str, NodePlacement] = {}
        objs = list(state.objects.values())
        if not objs:
            return placements
        cols = max(1, min(4, int(math.ceil(math.sqrt(len(objs))))))
        curr_x, curr_y, row_h = self.start_x, self.start_y, 0
        for idx, obj in enumerate(objs):
            if idx > 0 and idx % cols == 0:
                curr_x = self.start_x
                curr_y += row_h + self.gap_y
                row_h = 0
            title = f"{obj.name} : {obj.classifier}" if obj.classifier else obj.name
            max_len = max([len(title)] + [len(s) for s in obj.slots])
            w = max(170, int(max_len * 8.2) + 40)
            h = max(64, 42 + len(obj.slots) * 20)
            placements[obj.id] = NodePlacement(node_id=obj.id, shape_id=f"shape_{obj.id}", x=curr_x, y=curr_y, width=w, height=h)
            curr_x += w + self.gap_x
            row_h = max(row_h, h)
        return placements


class PackageDiagramLayout:
    """Recursive container layout for UML Package / Model / Subsystem diagrams."""

    def __init__(self, start_x: int = 60, start_y: int = 60, gap_x: int = 70, gap_y: int = 70):
        self.start_x = start_x
        self.start_y = start_y
        self.gap_x = gap_x
        self.gap_y = gap_y

    def layout(self, state: ProjectState) -> dict[str, NodePlacement]:
        placements: dict[str, NodePlacement] = {}
        nodes = state.package_nodes
        if not nodes:
            return placements

        children_map: dict[str, list[str]] = {}
        roots: list[str] = []
        for nid, n in nodes.items():
            if n.parent_id and n.parent_id in nodes and n.parent_id != nid:
                children_map.setdefault(n.parent_id, []).append(nid)
            else:
                roots.append(nid)

        def _measure(nid: str, visited: set[str]) -> tuple[int, int]:
            if nid in visited:
                return 180, 90
            visited.add(nid)
            kids = children_map.get(nid, [])
            base_w = max(180, len(nodes[nid].name) * 9 + 50)
            if not kids:
                return base_w, 95
            k_dims = [_measure(k, visited) for k in kids]
            total_w = sum(d[0] for d in k_dims) + max(0, len(k_dims) - 1) * 32 + 56
            max_h = max(d[1] for d in k_dims) + 74
            return max(base_w, total_w), max(140, max_h)

        def _place(nid: str, x: int, y: int, visited: set[str]) -> tuple[int, int]:
            if nid in visited:
                return 180, 90
            visited.add(nid)
            w, h = _measure(nid, set(visited) - {nid})
            placements[nid] = NodePlacement(node_id=nid, shape_id=f"shape_{nid}", x=x, y=y, width=w, height=h)
            cx = x + 28
            cy = y + 46
            for k in children_map.get(nid, []):
                kw, _ = _place(k, cx, cy, visited)
                cx += kw + 32
            return w, h

        curr_x, curr_y, row_h = self.start_x, self.start_y, 0
        cols = max(1, min(3, len(roots)))
        for idx, rid in enumerate(roots):
            if idx > 0 and idx % cols == 0:
                curr_x = self.start_x
                curr_y += row_h + self.gap_y
                row_h = 0
            rw, rh = _place(rid, curr_x, curr_y, set())
            curr_x += rw + self.gap_x
            row_h = max(row_h, rh)
        return placements


class CompositeStructureLayout:
    """Container-aware layout placing Parts inside StructuredClasses and Ports on container borders."""

    def __init__(self, start_x: int = 70, start_y: int = 70, gap_x: int = 90, gap_y: int = 80):
        self.start_x = start_x
        self.start_y = start_y
        self.gap_x = gap_x
        self.gap_y = gap_y

    def layout(self, state: ProjectState) -> dict[str, NodePlacement]:
        placements: dict[str, NodePlacement] = {}
        nodes = state.composite_nodes
        if not nodes:
            return placements

        children_map: dict[str, list[str]] = {}
        roots: list[str] = []
        for nid, n in nodes.items():
            if n.parent_id and n.parent_id in nodes and n.parent_id != nid:
                children_map.setdefault(n.parent_id, []).append(nid)
            else:
                roots.append(nid)

        curr_x = self.start_x
        curr_y = self.start_y
        for rid in roots:
            r = nodes[rid]
            kids = children_map.get(rid, [])
            parts = [nodes[k] for k in kids if nodes[k].kind != "Port"]
            ports = [nodes[k] for k in kids if nodes[k].kind == "Port"]

            if not parts and not ports:
                w = max(180, len(r.name) * 9 + 50)
                h = 80
                placements[rid] = NodePlacement(node_id=rid, shape_id=f"shape_{rid}", x=curr_x, y=curr_y, width=w, height=h)
                curr_x += w + self.gap_x
                continue

            cols = max(1, min(3, len(parts) or 1))
            part_w, part_h = 175, 70
            rows = max(1, int(math.ceil(max(1, len(parts)) / cols)))
            cont_w = max(260, cols * part_w + (cols - 1) * 50 + 90)
            cont_h = max(180, rows * part_h + (rows - 1) * 50 + 95)
            placements[rid] = NodePlacement(node_id=rid, shape_id=f"shape_{rid}", x=curr_x, y=curr_y, width=cont_w, height=cont_h)

            for idx, p in enumerate(parts):
                col = idx % cols
                row = idx // cols
                px = curr_x + 45 + col * (part_w + 50)
                py = curr_y + 52 + row * (part_h + 50)
                placements[p.id] = NodePlacement(node_id=p.id, shape_id=f"shape_{p.id}", x=px, y=py, width=part_w, height=part_h)

            for idx, pt in enumerate(ports):
                on_left = (idx % 2 == 0)
                slot = idx // 2
                px = curr_x - 10 if on_left else (curr_x + cont_w - 10)
                py = curr_y + 65 + slot * 45
                placements[pt.id] = NodePlacement(node_id=pt.id, shape_id=f"shape_{pt.id}", x=px, y=py, width=20, height=20)

            curr_x += cont_w + self.gap_x
        return placements


class CommunicationLayout:
    """Spacious 2-row grid layout for UML Communication Diagram lifelines leaving room for numbered messages."""

    def __init__(self, start_x: int = 80, start_y: int = 90, gap_x: int = 210, gap_y: int = 160):
        self.start_x = start_x
        self.start_y = start_y
        self.gap_x = gap_x
        self.gap_y = gap_y

    def layout(self, state: ProjectState) -> dict[str, NodePlacement]:
        placements: dict[str, NodePlacement] = {}
        parts = list(state.comm_participants.values())
        if not parts:
            return placements
        cols = max(2, min(4, int(math.ceil(len(parts) / 2.0))))
        for idx, p in enumerate(parts):
            col = idx % cols
            row = idx // cols
            w = 70 if p.kind == "Actor" else max(150, len(p.name) * 9 + 40)
            h = 85 if p.kind == "Actor" else 64
            x = self.start_x + col * (170 + self.gap_x)
            y = self.start_y + row * (90 + self.gap_y)
            placements[p.id] = NodePlacement(node_id=p.id, shape_id=f"shape_{p.id}", x=x, y=y, width=w, height=h)
        return placements


class InteractionOverviewLayout:
    """Top-down layered flow layout for UML Interaction Overview Diagrams."""

    def __init__(self, start_x: int = 260, start_y: int = 60, gap_x: int = 160, gap_y: int = 75):
        self.start_x = start_x
        self.start_y = start_y
        self.gap_x = gap_x
        self.gap_y = gap_y

    def layout(self, state: ProjectState) -> dict[str, NodePlacement]:
        placements: dict[str, NodePlacement] = {}
        nodes = state.overview_nodes
        if not nodes:
            return placements

        depth: dict[str, int] = {}
        starts = [n.id for n in nodes.values() if n.kind == "Initial"] or [next(iter(nodes.keys()))]
        q = [(s, 0) for s in starts]
        for s in starts:
            depth[s] = 0
        ov_rels = [r for r in state.relations if r.source_id in nodes and r.target_id in nodes]
        while q:
            nid, d = q.pop(0)
            for r in ov_rels:
                if r.source_id == nid and r.target_id not in depth:
                    depth[r.target_id] = d + 1
                    q.append((r.target_id, d + 1))
        max_d = max(depth.values(), default=0)
        for nid in nodes:
            if nid not in depth:
                max_d += 1
                depth[nid] = max_d

        rows: dict[int, list[str]] = {}
        for nid, d in depth.items():
            rows.setdefault(d, []).append(nid)

        curr_y = self.start_y
        for d in sorted(rows.keys()):
            r_ids = rows[d]
            dims = []
            for nid in r_ids:
                k = nodes[nid].kind
                if k in ("Initial", "Final", "FlowFinal"):
                    dims.append((28, 28))
                elif k in ("Decision", "Merge"):
                    dims.append((44, 44))
                elif k in ("Fork", "Join"):
                    dims.append((130, 10))
                else:
                    dims.append((max(190, len(nodes[nid].name) * 9 + 45), 76))
            total_w = sum(w for w, _ in dims) + max(0, len(dims) - 1) * self.gap_x
            cx = max(60, self.start_x + 120 - total_w // 2)
            row_h = max(h for _, h in dims)
            for nid, (w, h) in zip(r_ids, dims):
                placements[nid] = NodePlacement(node_id=nid, shape_id=f"shape_{nid}", x=cx, y=curr_y + (row_h - h) // 2, width=w, height=h)
                cx += w + self.gap_x
            curr_y += row_h + self.gap_y
        return placements


class ProfileDiagramLayout:
    """Two-tier layout: Metaclasses on top row, Profile containers with Stereotypes below."""

    def __init__(self, start_x: int = 70, start_y: int = 60, gap_x: int = 70, gap_y: int = 100):
        self.start_x = start_x
        self.start_y = start_y
        self.gap_x = gap_x
        self.gap_y = gap_y

    def layout(self, state: ProjectState) -> dict[str, NodePlacement]:
        placements: dict[str, NodePlacement] = {}
        nodes = state.profile_nodes
        if not nodes:
            return placements

        metas = [n for n in nodes.values() if n.kind == "Metaclass"]
        profiles = [n for n in nodes.values() if n.kind == "Profile"]
        stereos = [n for n in nodes.values() if n.kind == "Stereotype"]

        cx = self.start_x
        for m in metas:
            w = max(165, len(m.name) * 9 + 55)
            placements[m.id] = NodePlacement(node_id=m.id, shape_id=f"shape_{m.id}", x=cx, y=self.start_y, width=w, height=64)
            cx += w + self.gap_x

        row2_y = self.start_y + (64 + self.gap_y if metas else 0)
        cx = self.start_x
        placed_stereos: set[str] = set()
        for prof in profiles:
            kids = [s for s in stereos if s.parent_id == prof.id]
            s_dims = [(max(175, len(s.name) * 9 + 50), max(66, 44 + len(s.attributes) * 18)) for s in kids]
            pw = max(240, sum(d[0] for d in s_dims) + max(0, len(s_dims) - 1) * 40 + 60)
            ph = max(145, (max((d[1] for d in s_dims), default=66)) + 78)
            placements[prof.id] = NodePlacement(node_id=prof.id, shape_id=f"shape_{prof.id}", x=cx, y=row2_y, width=pw, height=ph)
            sx = cx + 30
            for s, (sw, sh) in zip(kids, s_dims):
                placements[s.id] = NodePlacement(node_id=s.id, shape_id=f"shape_{s.id}", x=sx, y=row2_y + 48, width=sw, height=sh)
                placed_stereos.add(s.id)
                sx += sw + 40
            cx += pw + self.gap_x

        for s in stereos:
            if s.id in placed_stereos:
                continue
            sw = max(175, len(s.name) * 9 + 50)
            sh = max(66, 44 + len(s.attributes) * 18)
            placements[s.id] = NodePlacement(node_id=s.id, shape_id=f"shape_{s.id}", x=cx, y=row2_y, width=sw, height=sh)
            cx += sw + self.gap_x
        return placements


class DFDLayeredLayout:
    """Canonical Yourdon / Gane-Sarson DFD layout: External Entities on left/right, Processes in center, Data Stores along bottom."""

    def __init__(self, start_x: int = 60, start_y: int = 70, gap_x: int = 120, gap_y: int = 95):
        self.start_x = start_x
        self.start_y = start_y
        self.gap_x = gap_x
        self.gap_y = gap_y

    def layout(self, state: ProjectState) -> dict[str, NodePlacement]:
        placements: dict[str, NodePlacement] = {}
        nodes = state.dfd_nodes
        if not nodes:
            return placements

        entities = [n for n in nodes.values() if n.kind == "ExternalEntity"]
        processes = [n for n in nodes.values() if n.kind == "Process"]
        stores = [n for n in nodes.values() if n.kind == "DataStore"]

        # Split external entities between left boundary and right boundary
        left_ents = entities[: max(1, (len(entities) + 1) // 2)] if entities else []
        right_ents = entities[len(left_ents) :] if entities else []

        # Center process grid (1 or 2 columns)
        proc_cols = 1 if len(processes) <= 3 else 2
        proc_w, proc_h = 195, 92
        left_w = 165 if left_ents else 0
        proc_start_x = self.start_x + (left_w + self.gap_x if left_ents else 0)

        max_proc_x = proc_start_x
        max_proc_y = self.start_y
        for idx, p in enumerate(processes):
            c = idx % proc_cols
            r = idx // proc_cols
            px = proc_start_x + c * (proc_w + self.gap_x)
            py = self.start_y + r * (proc_h + self.gap_y)
            placements[p.id] = NodePlacement(node_id=p.id, shape_id=f"shape_{p.id}", x=px, y=py, width=proc_w, height=proc_h)
            max_proc_x = max(max_proc_x, px + proc_w)
            max_proc_y = max(max_proc_y, py + proc_h)

        # Left external entities
        cy = self.start_y + 20
        for e in left_ents:
            placements[e.id] = NodePlacement(node_id=e.id, shape_id=f"shape_{e.id}", x=self.start_x, y=cy, width=165, height=72)
            cy += 72 + self.gap_y
        max_proc_y = max(max_proc_y, cy - self.gap_y)

        # Right external entities
        right_x = max_proc_x + self.gap_x
        cy = self.start_y + 20
        for e in right_ents:
            placements[e.id] = NodePlacement(node_id=e.id, shape_id=f"shape_{e.id}", x=right_x, y=cy, width=175, height=72)
            cy += 72 + self.gap_y
        max_proc_y = max(max_proc_y, cy - self.gap_y)

        # Bottom Data Stores row
        store_y = max_proc_y + self.gap_y
        sx = self.start_x
        for st in stores:
            sw = max(175, len(st.name) * 9 + 55)
            placements[st.id] = NodePlacement(node_id=st.id, shape_id=f"shape_{st.id}", x=sx, y=store_y, width=sw, height=56)
            sx += sw + self.gap_x

        return placements
