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

_VIS_PREFIX = {"+": "public", "-": "private", "#": "protected", "~": "package"}


def parse_class_attribute(item: Any) -> dict[str, Any]:
    """Parse either a dict or shorthand like '- price: Decimal = 0 {readonly}' / '+ /total: float [1..*]'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}

    visibility = "public"
    if raw[0] in _VIS_PREFIX:
        visibility = _VIS_PREFIX[raw[0]]
        raw = raw[1:].strip()

    is_static = False
    is_readonly = False
    for mod in re.findall(r"\{([^}]+)\}", raw):
        for tok in mod.split(","):
            t = tok.strip().lower()
            if t == "static":
                is_static = True
            elif t in ("readonly", "read_only", "final", "const"):
                is_readonly = True
    raw = re.sub(r"\{[^}]+\}", "", raw).strip()

    multiplicity = ""
    mult_match = re.search(r"\[([^\]]+)\]\s*$", raw)
    if mult_match:
        multiplicity = mult_match.group(1).strip()
        raw = raw[: mult_match.start()].strip()

    default_value = ""
    if "=" in raw:
        raw, default_value = raw.split("=", 1)
        raw = raw.strip()
        default_value = default_value.strip()

    if not multiplicity:
        mult_match = re.search(r"\[([^\]]+)\]\s*$", raw)
        if mult_match:
            multiplicity = mult_match.group(1).strip()
            raw = raw[: mult_match.start()].strip()

    if ":" in raw:
        name, attr_type = raw.split(":", 1)
    else:
        name, attr_type = raw, "string"

    name = name.strip()
    is_derived = False
    if name.startswith("/"):
        is_derived = True
        name = name[1:].strip()

    return {
        "name": name,
        "type": attr_type.strip() or "string",
        "visibility": visibility,
        "multiplicity": multiplicity,
        "is_static": is_static,
        "is_readonly": is_readonly,
        "is_derived": is_derived,
        "default_value": default_value,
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
    """Parse either a dict or shorthand like '+ addItem(item: OrderItem, out ok: bool): void {abstract}'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}

    visibility = "public"
    if raw[0] in _VIS_PREFIX:
        visibility = _VIS_PREFIX[raw[0]]
        raw = raw[1:].strip()

    is_abstract = False
    is_static = False
    for mod in re.findall(r"\{([^}]+)\}", raw):
        for tok in mod.split(","):
            t = tok.strip().lower()
            if t == "abstract":
                is_abstract = True
            elif t == "static":
                is_static = True
    raw = re.sub(r"\{[^}]+\}", "", raw).strip()

    m = re.match(r"^([^(]+)\(([^)]*)\)(?:\s*:\s*(.+))?$", raw)
    if not m:
        return {
            "name": raw.strip(),
            "return_type": "void",
            "visibility": visibility,
            "is_abstract": is_abstract,
            "is_static": is_static,
            "params": [],
        }

    name = m.group(1).strip()
    params_str = m.group(2).strip()
    ret_type = (m.group(3) or "void").strip()

    params: list[dict[str, str]] = []
    if params_str:
        for chunk in _split_top_level(params_str, ","):
            direction = "in"
            dir_m = re.match(r"^(in|out|inout)\s+(.+)$", chunk, flags=re.IGNORECASE)
            if dir_m:
                direction = dir_m.group(1).lower()
                chunk = dir_m.group(2).strip()
            if ":" in chunk:
                p_name, p_type = chunk.split(":", 1)
                params.append({"name": p_name.strip(), "type": p_type.strip() or "string", "direction": direction})
            else:
                params.append({"name": chunk, "type": "string", "direction": direction})

    return {
        "name": name,
        "return_type": ret_type,
        "visibility": visibility,
        "is_abstract": is_abstract,
        "is_static": is_static,
        "params": params,
    }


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

    forced_type = ""
    for tag, rtype in (
        ("use", "Usage"),
        ("import", "PackageImport"),
        ("merge", "PackageMerge"),
        ("access", "ElementImport"),
    ):
        pat = rf"(?:<<|«)\s*{tag}\s*(?:>>|»)"
        if re.search(pat, raw, flags=re.IGNORECASE):
            forced_type = rtype
            raw = re.sub(pat, "", raw, flags=re.IGNORECASE).strip()
            break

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

            final_type = forced_type if (forced_type and rel_type == "Dependency") else rel_type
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
    """Parse dict or shorthand like 'status: varchar(20) NOT NULL DEFAULT \"new\" CHECK(status != \"\")' / 'id: int4 PK IDENTITY'."""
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

    check_constraint = ""
    chk_m = re.search(r"\bCHECK\s*\((.+)\)", rest, flags=re.IGNORECASE)
    if chk_m:
        check_constraint = chk_m.group(1).strip()
        rest = (rest[: chk_m.start()] + " " + rest[chk_m.end() :]).strip()

    default_value = ""
    def_m = re.search(r"\bDEFAULT\s+('[^']*'|\"[^\"]*\"|[^\s,]+)", rest, flags=re.IGNORECASE)
    if def_m:
        default_value = def_m.group(1).strip()
        rest = (rest[: def_m.start()] + " " + rest[def_m.end() :]).strip()

    rest_upper = rest.upper()
    is_pk = bool(re.search(r"\bPK\b|\bPRIMARY\s+KEY\b", rest_upper))
    is_fk = bool(re.search(r"\bFK\b|\bFOREIGN\s+KEY\b", rest_upper))
    is_unique = bool(re.search(r"\bUNIQUE\b|\bUQ\b", rest_upper))
    is_nullable = not (is_pk or bool(re.search(r"\bNOT\s+NULL\b|\bNN\b", rest_upper)))
    unsigned = bool(re.search(r"\bUNSIGNED\b", rest_upper))

    id_generator = ""
    if re.search(r"\bAUTO_INCREMENT\b|\bIDENTITY\b|\bSERIAL\b", rest_upper):
        id_generator = "identity"
    elif re.search(r"\bGEN_UUID\b|\bUUID_GEN\b", rest_upper):
        id_generator = "uuid"
    elif re.search(r"\bSEQ_GEN\b", rest_upper):
        id_generator = "sequence"

    # Strip constraint keywords from type token
    type_part = re.sub(
        r"\b(PRIMARY\s+KEY|FOREIGN\s+KEY|NOT\s+NULL|AUTO_INCREMENT|IDENTITY|UNSIGNED|GEN_UUID|UUID_GEN|SEQ_GEN|PK|FK|UNIQUE|UQ|NN|NULL)\b",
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
        "default_value": default_value,
        "check_constraint": check_constraint,
        "id_generator": id_generator,
        "unsigned": unsigned,
    }


def parse_er_index(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'idx_orders_user (user_id, created_at) UNIQUE'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}
    is_unique = bool(re.search(r"\bUNIQUE\b", raw, flags=re.IGNORECASE))
    raw = re.sub(r"\bUNIQUE\b", "", raw, flags=re.IGNORECASE).strip()
    m = re.match(r"^([^\s(]+)\s*\(([^)]+)\)$", raw)
    if m:
        cols = [c.strip() for c in m.group(2).split(",") if c.strip()]
        return {"name": m.group(1).strip(), "columns": cols, "is_unique": is_unique}
    return {"name": raw, "columns": [], "is_unique": is_unique}


def parse_er_trigger(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'trg_audit AFTER INSERT,UPDATE : INSERT INTO audit_log...'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}
    stmt = ""
    if ":" in raw:
        raw, stmt = raw.split(":", 1)
        raw = raw.strip()
        stmt = stmt.strip()
    m = re.match(r"^(\S+)\s+(BEFORE|AFTER|INSTEAD\s+OF)\s+(.+)$", raw, flags=re.IGNORECASE)
    if m:
        return {
            "name": m.group(1).strip(),
            "timing": m.group(2).upper(),
            "events": m.group(3).upper().strip(),
            "statement": stmt,
        }
    return {"name": raw, "timing": "AFTER", "events": "INSERT", "statement": stmt}


def parse_er_relation(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'users 1:N orders [identifying, on_delete=CASCADE] : places'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}

    identifying = False
    on_delete = ""
    on_update = ""
    label = ""

    opt_m = re.search(r"\[([^\]]+)\]", raw)
    if opt_m:
        opts = opt_m.group(1)
        raw = (raw[: opt_m.start()] + raw[opt_m.end() :]).strip()
        for tok in opts.split(","):
            t = tok.strip()
            tl = t.lower()
            if tl == "identifying":
                identifying = True
            elif tl in ("non_identifying", "non-identifying"):
                identifying = False
            elif tl.startswith("on_delete=") or tl.startswith("delete="):
                on_delete = t.split("=", 1)[1].strip().upper()
            elif tl.startswith("on_update=") or tl.startswith("update="):
                on_update = t.split("=", 1)[1].strip().upper()

    if " : " in raw:
        raw, label = raw.split(" : ", 1)
        raw = raw.strip()
        label = label.strip()

    m = re.match(r"^(.+?)\s+(1:1|1:N|N:1|M:1|M:N|N:M|1\.\.1|1\.\.N|N\.\.1|M\.\.N)\s+(.+)$", raw, flags=re.IGNORECASE)
    if m:
        res: dict[str, Any] = {
            "source": m.group(1).strip(),
            "type": m.group(2).upper(),
            "target": m.group(3).strip(),
        }
        if label:
            res["name"] = label
        if identifying:
            res["identifying"] = True
        if on_delete:
            res["on_delete"] = on_delete
        if on_update:
            res["on_update"] = on_update
        return res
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

_STATE_TYPE_MAP = {
    "initial": "Initial",
    "final": "Final",
    "state": "State",
    "choice": "Choice",
    "junction": "Junction",
    "fork": "Fork",
    "join": "Join",
    "shallow_history": "ShallowHistory",
    "shallowhistory": "ShallowHistory",
    "h": "ShallowHistory",
    "deep_history": "DeepHistory",
    "deephistory": "DeepHistory",
    "h*": "DeepHistory",
    "entry_point": "EntryPoint",
    "entrypoint": "EntryPoint",
    "entry": "EntryPoint",
    "exit_point": "ExitPoint",
    "exitpoint": "ExitPoint",
    "exit": "ExitPoint",
    "terminate": "Terminate",
    "term": "Terminate",
    "submachine": "Submachine",
    "region": "Region",
}


def parse_state_item(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Valid? [choice]' / 'H [h] @Active' / 'Ship [submachine]' / 'Abort [terminate]'."""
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
    tm = re.search(r"\[([^\]]+)\]", raw)
    if tm:
        key = tm.group(1).strip().lower().replace("-", "_").replace(" ", "_")
        if key in _STATE_TYPE_MAP:
            st_type = _STATE_TYPE_MAP[key]
            raw = (raw[: tm.start()] + raw[tm.end() :]).strip()

    return {"name": raw, "type": st_type, "parent": parent_state, "entry": entry, "do": do_act, "exit": exit_act}


def parse_state_transition(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Draft -> Paid : pay [amount > 0] / sendReceipt()'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    m = re.match(r"^(.+?)\s*->\s*([^:]+?)(?:\s*:\s*(.+))?$", raw)
    if not m:
        return {}
    src = m.group(1).strip()
    tgt = m.group(2).strip()
    rest = (m.group(3) or "").strip()

    effect = ""
    if "/" in rest:
        rest, effect = rest.split("/", 1)
        rest = rest.strip()
        effect = effect.strip()

    guard = ""
    gm = re.search(r"\[([^\]]+)\]", rest)
    if gm:
        guard = f"[{gm.group(1).strip()}]"
        rest = (rest[: gm.start()] + rest[gm.end() :]).strip()

    return {"source": src, "target": tgt, "trigger": rest, "guard": guard, "effect": effect}


# ---------------------------------------------------------
# 5. Activity Diagram Shorthands
# ---------------------------------------------------------

_ACTIVITY_TYPE_MAP = {
    "initial": "Initial",
    "action": "Action",
    "call_behavior": "CallBehavior",
    "callbehavior": "CallBehavior",
    "send_signal": "SendSignal",
    "sendsignal": "SendSignal",
    "signal": "SendSignal",
    "accept_event": "AcceptEvent",
    "acceptevent": "AcceptEvent",
    "event": "AcceptEvent",
    "accept_time_event": "AcceptTimeEvent",
    "accepttimeevent": "AcceptTimeEvent",
    "timer": "AcceptTimeEvent",
    "decision": "Decision",
    "merge": "Merge",
    "fork": "Fork",
    "join": "Join",
    "object": "ObjectNode",
    "objectnode": "ObjectNode",
    "datastore": "DataStore",
    "data_store": "DataStore",
    "central_buffer": "CentralBuffer",
    "centralbuffer": "CentralBuffer",
    "final": "Final",
    "flowfinal": "FlowFinal",
    "flow_final": "FlowFinal",
}


def parse_activity_node(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Start [initial] @Customer' / 'Wait 5m [timer] @Worker' / 'Order [object]'."""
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
    tm = re.search(r"\[([^\]]+)\]", raw)
    if tm:
        key = tm.group(1).strip().lower().replace("-", "_").replace(" ", "_")
        if key in _ACTIVITY_TYPE_MAP:
            n_type = _ACTIVITY_TYPE_MAP[key]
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
    tm = re.search(r"\[(node|device|env|executionenvironment|spec|deploymentspecification|component)\]", raw, flags=re.IGNORECASE)
    if tm:
        key = tm.group(1).lower()
        if key == "device":
            node_type = "Device"
        elif key in ("env", "executionenvironment"):
            node_type = "ExecutionEnvironment"
        elif key in ("spec", "deploymentspecification"):
            node_type = "DeploymentSpecification"
        elif key == "component":
            node_type = "Component"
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
        elif tag.lower() == "artifact":
            comp_type = "Artifact"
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
    """Parse dict or shorthand like 'User -> Auth : login()' / 'Auth --> User : JWT' / 'A ->> B : notify()' / 'A ->x B : kill()'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}
    if "-->" in raw:
        src, tgt_raw = raw.split("-->", 1)
        kind = "Return"
    elif "->>" in raw:
        src, tgt_raw = raw.split("->>", 1)
        kind = "Async"
    elif "->x" in raw or "->X" in raw:
        src, tgt_raw = re.split(r"->[xX]", raw, maxsplit=1)
        kind = "Destroy"
    elif "->+" in raw:
        src, tgt_raw = raw.split("->+", 1)
        kind = "Create"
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
    if src_clean in ("[*]", "?", "found"):
        kind = "Found"
    elif tgt_clean in ("[*]", "?", "lost"):
        kind = "Lost"
    elif kind == "Call" and src_clean.lower() == tgt_clean.lower():
        kind = "Self"
    return {"source": src_clean, "target": tgt_clean, "name": label.strip(), "kind": kind}


# ---------------------------------------------------------
# 9. Additional UML 2.5 Diagrams & Data Flow Diagram (DFD)
# ---------------------------------------------------------

def parse_object_instance(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'order1 : Order (total = 1500, status = \"paid\") @Billing'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}
    pkg = None
    pm = re.search(r"@([^@()]+)$", raw)
    if pm:
        pkg = pm.group(1).strip()
        raw = raw[: pm.start()].strip()
    slots: list[str] = []
    sm = re.search(r"\(([^)]+)\)\s*$", raw)
    if sm:
        slots = [s.strip() for s in _split_top_level(sm.group(1), ",") if s.strip()]
        raw = raw[: sm.start()].strip()
    classifier = ""
    if ":" in raw:
        raw, classifier = raw.split(":", 1)
    return {"name": raw.strip(), "classifier": classifier.strip(), "slots": slots, "package": pkg}


def parse_object_link(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'order1 -- item1 : items'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    m = re.match(r"^(.+?)\s*(?:-->|--|->)\s*(.+)$", raw)
    if not m:
        return {}
    src = m.group(1).strip()
    tgt_raw = m.group(2).strip()
    label = ""
    if ":" in tgt_raw:
        tgt_raw, label = tgt_raw.split(":", 1)
    return {"source": src, "target": tgt_raw.strip(), "name": label.strip(), "type": "Link"}


def parse_package_node(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Billing [subsystem] @Enterprise'."""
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
    kind = "Package"
    tm = re.search(r"\[(package|model|subsystem)\]", raw, flags=re.IGNORECASE)
    if tm:
        kind = tm.group(1).capitalize()
        raw = (raw[: tm.start()] + raw[tm.end() :]).strip()
    return {"name": raw, "kind": kind, "parent": parent}


def parse_composite_node(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Car [structured]' / 'engine : Engine [1] @Car' / 'fuelPort [port] @Car'."""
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

    kind = "Part"
    mult = ""
    for tag_m in list(re.finditer(r"\[([^\]]+)\]", raw)):
        tag = tag_m.group(1).strip()
        tl = tag.lower().replace("-", "_").replace(" ", "_")
        if tl in ("structured", "structuredclass", "class"):
            kind = "StructuredClass"
        elif tl == "port":
            kind = "Port"
        elif tl == "collaboration":
            kind = "Collaboration"
        elif tl in ("collaborationuse", "collaboration_use"):
            kind = "CollaborationUse"
        elif tl == "part":
            kind = "Part"
        else:
            mult = tag
    raw = re.sub(r"\[[^\]]+\]", "", raw).strip()

    classifier = ""
    if ":" in raw:
        raw, classifier = raw.split(":", 1)
    return {
        "name": raw.strip(),
        "kind": kind,
        "classifier": classifier.strip(),
        "multiplicity": mult,
        "parent": parent,
    }


def parse_communication_message(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'User -> Auth : 1: login(creds)'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    m = re.match(r"^(.+?)\s*(?:-->|->|--)\s*([^:]+?)(?:\s*:\s*(.+))?$", raw)
    if not m:
        return {}
    src = m.group(1).strip()
    tgt = m.group(2).strip()
    rest = (m.group(3) or "").strip()
    seq_no = "1"
    label = rest
    sm = re.match(r"^(\d+(?:\.\d+)*[a-z]?)\s*:\s*(.+)$", rest)
    if sm:
        seq_no = sm.group(1).strip()
        label = sm.group(2).strip()
    return {"source": src, "target": tgt, "seq_no": seq_no, "label": label}


def parse_overview_node(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Start [initial]' / 'sd AuthFlow [ref]' / 'Valid? [decision]'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}
    kind = "InteractionUse"
    tm = re.search(r"\[(initial|final|flowfinal|decision|merge|fork|join|ref|interactionuse|interaction)\]", raw, flags=re.IGNORECASE)
    if tm:
        k = tm.group(1).lower()
        kmap = {
            "initial": "Initial", "final": "Final", "flowfinal": "FlowFinal",
            "decision": "Decision", "merge": "Merge", "fork": "Fork", "join": "Join",
            "ref": "InteractionUse", "interactionuse": "InteractionUse", "interaction": "Interaction",
        }
        kind = kmap.get(k, "InteractionUse")
        raw = (raw[: tm.start()] + raw[tm.end() :]).strip()
    return {"name": raw, "kind": kind}


def parse_timing_lifeline(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Order [state]: Idle, Pending, Paid @ 0=Idle, 10=Pending, 25=Paid'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}
    kind = "StateLifeline"
    tm = re.search(r"\[(state|statelifeline|value|valuelifeline)\]", raw, flags=re.IGNORECASE)
    if tm:
        kind = "ValueLifeline" if "value" in tm.group(1).lower() else "StateLifeline"
        raw = (raw[: tm.start()] + raw[tm.end() :]).strip()

    timeline: list[dict[str, Any]] = []
    if "@" in raw:
        raw, tl_part = raw.split("@", 1)
        for seg in tl_part.split(","):
            seg = seg.strip()
            if "=" in seg:
                t_val, st_val = seg.split("=", 1)
                timeline.append({"time": t_val.strip(), "state": st_val.strip()})
    states: list[str] = []
    if ":" in raw:
        name, st_part = raw.split(":", 1)
        states = [s.strip() for s in st_part.split(",") if s.strip()]
    else:
        name = raw
    if not states and timeline:
        seen: list[str] = []
        for ev in timeline:
            if ev["state"] not in seen:
                seen.append(ev["state"])
        states = seen
    return {"name": name.strip(), "kind": kind, "states": states, "timeline": timeline}


def parse_profile_node(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Service [stereotype] @CloudProfile (tier: String, replicas: int)' / 'Class [metaclass]'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}
    attrs: list[str] = []
    am = re.search(r"\(([^)]+)\)\s*$", raw)
    if am:
        attrs = [a.strip() for a in _split_top_level(am.group(1), ",") if a.strip()]
        raw = raw[: am.start()].strip()
    parent = None
    pm = re.search(r"@([^@\[]+)$", raw)
    if pm:
        parent = pm.group(1).strip()
        raw = raw[: pm.start()].strip()
    kind = "Stereotype"
    tm = re.search(r"\[(profile|stereotype|metaclass)\]", raw, flags=re.IGNORECASE)
    if tm:
        kind = tm.group(1).capitalize()
        raw = (raw[: tm.start()] + raw[tm.end() :]).strip()
    return {"name": raw, "kind": kind, "attributes": attrs, "parent": parent}


def parse_dfd_node(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Customer [entity] (E1)' / 'Receive Order [process] (1.0 | API)' / 'Orders DB [store] (2)'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}
    df_id = ""
    location = ""
    bm = re.search(r"\(([^)]+)\)\s*$", raw)
    if bm:
        inner = bm.group(1).strip()
        raw = raw[: bm.start()].strip()
        if "|" in inner:
            df_id, location = [x.strip() for x in inner.split("|", 1)]
        else:
            df_id = inner
    kind = "Process"
    tm = re.search(r"\[(entity|external|externalentity|process|store|datastore)\]", raw, flags=re.IGNORECASE)
    if tm:
        k = tm.group(1).lower()
        if "entity" in k or "external" in k:
            kind = "ExternalEntity"
        elif "store" in k:
            kind = "DataStore"
        else:
            kind = "Process"
        raw = (raw[: tm.start()] + raw[tm.end() :]).strip()
    return {"name": raw, "kind": kind, "df_id": df_id, "location": location}


def parse_dfd_flow(item: Any) -> dict[str, Any]:
    """Parse dict or shorthand like 'Customer -> Receive Order : Order Request' or 'Process Payment <-> Gateway : Charge / Auth'."""
    if isinstance(item, dict):
        return item
    raw = str(item).strip()
    if not raw:
        return {}
    bidirectional = False
    if "<->" in raw:
        src, tgt_raw = raw.split("<->", 1)
        bidirectional = True
    elif "->" in raw:
        src, tgt_raw = raw.split("->", 1)
    else:
        return {}
    label = ""
    if ":" in tgt_raw:
        tgt_raw, label = tgt_raw.split(":", 1)
    return {
        "source": src.strip(),
        "target": tgt_raw.strip(),
        "name": label.strip(),
        "bidirectional": bidirectional,
        "type": "DataFlow",
    }
