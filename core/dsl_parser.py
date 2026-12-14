"""Compact DSL parser for token-efficient UML and ERD specifications.

Allows LLMs to express columns, attributes, methods, nodes, and relations using
concise 1-line strings instead of verbose nested JSON dictionaries (~60-70% fewer
output tokens), while remaining 100% backwards-compatible with dict specs.
"""

import re
from typing import Any


# ---------------------------------------------------------
# 1. Class Diagram Shorthands
# ---------------------------------------------------------

_VIS_PREFIX = {"+": "public", "-": "private", "#": "protected", "~": "public"}


def parse_class_attribute(item: Any) -> dict[str, Any]:
    """Parse either a dict or shorthand like '- price: Decimal' / '+ items: OrderItem [1..*]'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}

    visibility = "public"
    if raw[0] in _VIS_PREFIX:
        visibility = _VIS_PREFIX[raw[0]]
        raw = raw[1:].strip()

    multiplicity = ""
    mult_match = re.search(r"\[([^\]]+)\]\s*$", raw)
    if mult_match:
        multiplicity = mult_match.group(1).strip()
        raw = raw[: mult_match.start()].strip()

    if ":" in raw:
        name, attr_type = raw.split(":", 1)
    else:
        name, attr_type = raw, "string"

    return {
        "name": name.strip(),
        "type": attr_type.strip() or "string",
        "visibility": visibility,
        "multiplicity": multiplicity,
    }


def _split_top_level(text: str, sep: str = ",") -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in text:
        if ch in "([<":
            depth += 1
        elif ch in ")]>":
            depth = max(0, depth - 1)
        elif ch == sep and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
            continue
        buf.append(ch)
    if buf:
        parts.append("".join(buf).strip())
    return [p for p in parts if p]


def parse_class_method(item: Any) -> dict[str, Any]:
    """Parse either a dict or shorthand like '+ addItem(item: OrderItem, qty: int): void'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}

    if raw[0] in _VIS_PREFIX:
        raw = raw[1:].strip()

    m = re.match(r"^([^(]+)\(([^)]*)\)(?:\s*:\s*(.+))?$", raw)
    if not m:
        return {"name": raw.strip(), "return_type": "void", "params": []}

    name = m.group(1).strip()
    params_str = m.group(2).strip()
    ret_type = (m.group(3) or "void").strip()

    params: list[dict[str, str]] = []
    if params_str:
        for chunk in _split_top_level(params_str, ","):
            if ":" in chunk:
                p_name, p_type = chunk.split(":", 1)
                params.append({"name": p_name.strip(), "type": p_type.strip() or "string", "direction": "in"})
            else:
                params.append({"name": chunk, "type": "string", "direction": "in"})

    return {"name": name, "return_type": ret_type, "params": params}


_CLASS_REL_PATTERNS: list[tuple[str, str]] = [
    (r"\*--", "Composition"),
    (r"o--", "Aggregation"),
    (r"\.\.\|>", "Realization"),
    (r"--\|>", "Generalization"),
    (r"\.\.>", "Dependency"),
    (r"-->", "Association"),
    (r"--", "Association"),
]


def parse_class_relation(item: Any) -> dict[str, Any]:
    """Parse either a dict or shorthand like 'Order *-- OrderItem [1..1..*]' / 'Admin --|> User' / 'A ..> B <<use>>'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}

    force_usage = False
    if re.search(r"(?:<<|«)\s*use\s*(?:>>|»)", raw, flags=re.IGNORECASE):
        force_usage = True
        raw = re.sub(r"(?:<<|«)\s*use\s*(?:>>|»)", "", raw, flags=re.IGNORECASE).strip()

    for op_re, rel_type in _CLASS_REL_PATTERNS:
        m = re.match(
            rf"^(.+?)\s+(?:(?:\"([^\"]+)\"\s+)?){op_re}\s+(?:(?:\"([^\"]+)\"\s+)?)(.+)$",
            raw,
        )
        if m:
            src = m.group(1).strip()
            s_mult = (m.group(2) or "").strip()
            t_mult = (m.group(3) or "").strip()
            tgt_raw = m.group(4).strip()

            label = ""
            if ":" in tgt_raw:
                tgt_raw, label = tgt_raw.split(":", 1)
                tgt_raw = tgt_raw.strip()
                label = label.strip()
            tgt = tgt_raw

            # Optional trailing multiplicity syntax: e.g. Order *-- 1..* OrderItem
            if not t_mult:
                tm = re.match(r"^([\d\*]+(?:\.\.[\d\*]+)?)\s+(.+)$", tgt)
                if tm:
                    t_mult = tm.group(1).strip()
                    tgt = tm.group(2).strip()
            # Optional src multiplicity suffix: e.g. Order 1 *-- 1..* OrderItem
            if not s_mult:
                sm = re.match(r"^(.+?)\s+([\d\*]+(?:\.\.[\d\*]+)?)$", src)
                if sm:
                    src = sm.group(1).strip()
                    s_mult = sm.group(2).strip()

            final_type = "Usage" if (force_usage and rel_type == "Dependency") else rel_type
            return {
                "source": src,
                "target": tgt,
                "type": final_type,
                "name": label,
                "source_multiplicity": s_mult,
                "target_multiplicity": t_mult,
            }
    return {}


# ---------------------------------------------------------
# 2. ER Diagram Shorthands
# ---------------------------------------------------------

def parse_er_column(item: Any) -> dict[str, Any]:
    """Parse either a dict or shorthand like 'email: varchar(255) NOT NULL UNIQUE' / 'user_id: uuid FK'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}

    if ":" in raw:
        col_name, rest = raw.split(":", 1)
    else:
        parts = raw.split(None, 1)
        col_name = parts[0]
        rest = parts[1] if len(parts) > 1 else "varchar"

    col_name = col_name.strip()
    rest = rest.strip()
    rest_upper = rest.upper()

    is_pk = bool(re.search(r"\bPK\b|\bPRIMARY\s+KEY\b", rest_upper))
    is_fk = bool(re.search(r"\bFK\b|\bFOREIGN\s+KEY\b", rest_upper))
    is_unique = bool(re.search(r"\bUNIQUE\b|\bUQ\b", rest_upper))
    is_nullable = not (is_pk or bool(re.search(r"\bNOT\s+NULL\b|\bNN\b", rest_upper)))

    # Strip constraint keywords from type token
    type_part = re.sub(
        r"\b(PRIMARY\s+KEY|FOREIGN\s+KEY|NOT\s+NULL|PK|FK|UNIQUE|UQ|NN|NULL)\b",
        "",
        rest,
        flags=re.IGNORECASE,
    ).strip()

    length = None
    scale = None
    len_m = re.search(r"\((\d+)(?:\s*,\s*(\d+))?\)", type_part)
    if len_m:
        try:
            length = int(len_m.group(1))
            if len_m.group(2):
                scale = int(len_m.group(2))
        except ValueError:
            length = None
            scale = None
        type_part = re.sub(r"\([^)]*\)", "", type_part).strip()

    col_type = type_part or "varchar"
    return {
        "name": col_name,
        "type": col_type,
        "length": length,
        "scale": scale,
        "is_pk": is_pk,
        "is_fk": is_fk,
        "is_unique": False if is_pk else is_unique,
        "is_nullable": is_nullable,
    }


def parse_er_relation(item: Any) -> dict[str, Any]:
    """Parse either a dict or shorthand like 'users 1:N orders' / 'Банковские счета 1:N Документ операция'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    m = re.match(r"^(.+?)\s+(1:1|1:N|N:1|M:1|M:N|N:M|1\.\.1|1\.\.N|N\.\.1|M\.\.N)\s+(.+)$", raw, flags=re.IGNORECASE)
    if m:
        return {"source": m.group(1).strip(), "type": m.group(2).upper(), "target": m.group(3).strip()}
    return {}


# ---------------------------------------------------------
# 3. Use Case Shorthands
# ---------------------------------------------------------

def parse_named_item(item: Any) -> dict[str, Any]:
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    return {"name": raw} if raw else {}


def parse_uc_relation(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Customer -- PlaceOrder' / 'PlaceOrder ..> Login <<include>>' / 'Filter ..> List <<extend: Применение фильтров>>'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}

    rel_type = "Association"
    ext_point = ""

    ext_m = re.search(r"(?:<<|«)\s*extend(?:\s*:\s*([^>»]+))?\s*(?:>>|»)", raw, flags=re.IGNORECASE)
    if ext_m:
        rel_type = "Extend"
        ext_point = (ext_m.group(1) or "").strip()
        raw = (raw[: ext_m.start()] + raw[ext_m.end() :]).strip()
    elif re.search(r"(?:<<|«)\s*include\s*(?:>>|»)|\binclude\b", raw, flags=re.IGNORECASE):
        rel_type = "Include"
        raw = re.sub(r"(?:<<|«)\s*include\s*(?:>>|»)", "", raw, flags=re.IGNORECASE).strip()
    elif re.search(r"\bextend\b", raw, flags=re.IGNORECASE):
        rel_type = "Extend"

    if "--|>" in raw:
        parts = raw.split("--|>", 1)
        return {"source": parts[0].strip(), "target": parts[1].strip(), "type": "Generalization", "extension_point": ""}

    m = re.match(r"^(.+?)\s*(?:\.\.>|--|->)\s*(.+)$", raw)
    if m:
        return {
            "source": m.group(1).strip(),
            "target": m.group(2).strip(),
            "type": rel_type,
            "extension_point": ext_point,
        }
    return {}


# ---------------------------------------------------------
# 4. State Machine Shorthands
# ---------------------------------------------------------

def parse_state_item(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Initial [initial]' / 'Главное меню @Активная сессия (entry: load)' / 'Done [final]'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}

    entry = do_act = exit_act = ""
    bm = re.search(r"\(([^)]*(?:entry|do|exit):[^)]*)\)\s*$", raw, flags=re.IGNORECASE)
    if bm:
        body = bm.group(1)
        raw = raw[: bm.start()].strip()
        for part in re.split(r"[/;]", body):
            part = part.strip()
            if part.lower().startswith("entry:"):
                entry = part[6:].strip()
            elif part.lower().startswith("do:"):
                do_act = part[3:].strip()
            elif part.lower().startswith("exit:"):
                exit_act = part[5:].strip()

    parent_state = None
    pm = re.search(r"@([^@\[]+)$", raw)
    if pm:
        parent_state = pm.group(1).strip()
        raw = raw[: pm.start()].strip()

    st_type = "State"
    tm = re.search(r"\[(initial|final|state)\]", raw, flags=re.IGNORECASE)
    if tm:
        st_type = tm.group(1).capitalize()
        raw = (raw[: tm.start()] + raw[tm.end() :]).strip()

    return {"name": raw, "type": st_type, "parent": parent_state, "entry": entry, "do": do_act, "exit": exit_act}


def parse_state_transition(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Draft -> Paid : pay [amount > 0]'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    m = re.match(r"^(.+?)\s*->\s*([^:]+?)(?:\s*:\s*(.+))?$", raw)
    if not m:
        return {}
    src = m.group(1).strip()
    tgt = m.group(2).strip()
    rest = (m.group(3) or "").strip()

    guard = ""
    gm = re.search(r"\[([^\]]+)\]", rest)
    if gm:
        guard = f"[{gm.group(1).strip()}]"
        rest = (rest[: gm.start()] + rest[gm.end() :]).strip()

    return {"source": src, "target": tgt, "trigger": rest, "guard": guard}


# ---------------------------------------------------------
# 5. Activity Diagram Shorthands
# ---------------------------------------------------------

def parse_activity_node(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Start [initial] @Customer' / 'InStock? [decision] @OrderService'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}

    partition = None
    pm = re.search(r"@([^@\[]+)$", raw)
    if pm:
        partition = pm.group(1).strip()
        raw = raw[: pm.start()].strip()

    n_type = "Action"
    tm = re.search(r"\[(initial|action|decision|merge|fork|join|final|flowfinal)\]", raw, flags=re.IGNORECASE)
    if tm:
        type_map = {
            "initial": "Initial",
            "action": "Action",
            "decision": "Decision",
            "merge": "Merge",
            "fork": "Fork",
            "join": "Join",
            "final": "Final",
            "flowfinal": "FlowFinal",
        }
        n_type = type_map.get(tm.group(1).lower(), "Action")
        raw = (raw[: tm.start()] + raw[tm.end() :]).strip()

    return {"name": raw, "type": n_type, "partition": partition}


def parse_activity_flow(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'InStock? -> ChargeCard [items in stock]'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    m = re.match(r"^(.+?)\s*->\s*([^\[]+?)(?:\s*(\[[^\]]+\]))?\s*$", raw)
    if not m:
        return {}
    return {
        "source": m.group(1).strip(),
        "target": m.group(2).strip(),
        "guard": (m.group(3) or "").strip(),
        "type": "ControlFlow",
    }


# ---------------------------------------------------------
# 6. Deployment Diagram Shorthands
# ---------------------------------------------------------

def parse_deployment_node(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Client [device]' / 'Docker [env] @AppServer'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}

    parent = None
    pm = re.search(r"@([^@\[]+)$", raw)
    if pm:
        parent = pm.group(1).strip()
        raw = raw[: pm.start()].strip()

    node_type = "Node"
    tm = re.search(r"\[(node|device|env|executionenvironment)\]", raw, flags=re.IGNORECASE)
    if tm:
        key = tm.group(1).lower()
        if key == "device":
            node_type = "Device"
        elif key in ("env", "executionenvironment"):
            node_type = "ExecutionEnvironment"
        raw = (raw[: tm.start()] + raw[tm.end() :]).strip()

    return {"name": raw, "node_type": node_type, "parent_node": parent}


def parse_artifact(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'order-service.jar @Docker'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}
    host = None
    if "@" in raw:
        raw, host = raw.rsplit("@", 1)
        raw = raw.strip()
        host = host.strip()
    return {"name": raw, "deployed_on": host, "file_name": raw}


def parse_comm_path(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Client -- API Gateway : HTTPS (443)'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    m = re.match(r"^(.+?)\s*(?:<-->|<->|-->|--|->)\s*(.+)$", raw)
    if not m:
        return {}
    src = m.group(1).strip()
    tgt_raw = m.group(2).strip()
    proto = ""
    if ":" in tgt_raw:
        tgt_raw, proto = tgt_raw.split(":", 1)
        tgt_raw = tgt_raw.strip()
        proto = proto.strip()
    return {"source": src, "target": tgt_raw, "protocol": proto}


# ---------------------------------------------------------
# 7. Component Diagram Shorthands
# ---------------------------------------------------------

def parse_component_node(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'REST API [interface]' / 'AuthService [service] @Backend (ports: HTTP, JWT)'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}

    ports: list[str] = []
    ports_m = re.search(r"\(ports?\s*:\s*([^)]+)\)\s*$", raw, flags=re.IGNORECASE)
    if ports_m:
        ports = [p.strip() for p in ports_m.group(1).split(",") if p.strip()]
        raw = raw[: ports_m.start()].strip()

    parent = None
    pm = re.search(r"@([^@\[]+)$", raw)
    if pm:
        parent = pm.group(1).strip()
        raw = raw[: pm.start()].strip()

    comp_type = "Component"
    stereotype = ""
    tm = re.search(r"\[([^\]]+)\]", raw)
    if tm:
        tag = tm.group(1).strip()
        if tag.lower() == "interface":
            comp_type = "Interface"
        elif tag.lower() in ("package", "pkg"):
            comp_type = "Package"
        elif tag.lower() != "component":
            stereotype = tag
        raw = (raw[: tm.start()] + raw[tm.end() :]).strip()

    return {
        "name": raw,
        "component_type": comp_type,
        "stereotype": stereotype,
        "parent": parent,
        "ports": ports,
    }


def parse_component_relation(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Backend ..|> REST API' / 'Frontend ..> REST API <<use>>' / 'A ..> B : HTTPS'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}

    force_usage = False
    if re.search(r"(?:<<|«)\s*use\s*(?:>>|»)", raw, flags=re.IGNORECASE):
        force_usage = True
        raw = re.sub(r"(?:<<|«)\s*use\s*(?:>>|»)", "", raw, flags=re.IGNORECASE).strip()

    for op_re, rtype in ((r"\.\.\|>", "Realization"), (r"\.\.>", "Usage" if force_usage else "Dependency"), (r"-->|--", "Association")):
        m = re.match(rf"^(.+?)\s*{op_re}\s*(.+)$", raw)
        if m:
            src = m.group(1).strip()
            tgt_raw = m.group(2).strip()
            label = ""
            if ":" in tgt_raw:
                tgt_raw, label = tgt_raw.split(":", 1)
                tgt_raw = tgt_raw.strip()
                label = label.strip()
            return {"source": src, "target": tgt_raw, "type": rtype, "name": label}
    return {}


# ---------------------------------------------------------
# 8. Sequence Diagram Shorthands
# ---------------------------------------------------------

def parse_sequence_lifeline(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Бухгалтер [actor]' / 'AuthController'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}
    lf_type = "Lifeline"
    if re.search(r"\[actor\]", raw, flags=re.IGNORECASE):
        lf_type = "Actor"
        raw = re.sub(r"\[actor\]", "", raw, flags=re.IGNORECASE).strip()
    return {"name": raw, "type": lf_type}


def parse_sequence_message(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Бухгалтер -> LoginPage : Ввод(login, password)' or 'AuthController --> LoginPage : JWT'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}
    if "-->" in raw:
        src, tgt_raw = raw.split("-->", 1)
        kind = "Return"
    elif "->" in raw:
        src, tgt_raw = raw.split("->", 1)
        kind = "Call"
    else:
        return {}
    label = ""
    if ":" in tgt_raw:
        tgt_raw, label = tgt_raw.split(":", 1)
    src_clean = src.strip()
    tgt_clean = tgt_raw.strip()
    if kind == "Call" and src_clean.lower() == tgt_clean.lower():
        kind = "Self"
    return {"source": src_clean, "target": tgt_clean, "name": label.strip(), "kind": kind}
