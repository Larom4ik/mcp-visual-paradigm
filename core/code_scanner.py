"""Zero-token local codebase reverse-engineering scanner for UML and ERD generation.

Parses Python (AST), C# (.NET/EF Core), TypeScript/JavaScript, Prisma schemas, and SQL DDL
locally into compact `build_diagram()` specifications without feeding raw source files into
the LLM context window.
"""

from __future__ import annotations

import ast
import os
import re
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    ".git", ".hg", ".svn", "__pycache__", ".venv", "venv", "env", "node_modules",
    "dist", "build", "bin", "obj", ".idea", ".vscode", ".vp-mcp", "target", ".next",
    ".mypy_cache", ".pytest_cache", "migrations", "site-packages",
}

PRIMITIVE_TYPES = {
    "str", "string", "int", "int2", "int4", "int8", "float", "double", "decimal",
    "bool", "boolean", "void", "none", "any", "object", "bytes", "date", "datetime",
    "timestamp", "uuid", "guid", "task", "list", "dict", "set", "tuple", "optional",
    "number", "unknown", "never", "char", "long", "short", "byte", "var",
}


MAX_SCAN_FILE_BYTES = 512 * 1024  # Skip oversized / minified bundle files


def _is_skippable_file(p: Path) -> bool:
    low = p.name.lower()
    if low.endswith((".min.js", ".min.ts", ".bundle.js", ".d.ts")):
        return True
    try:
        return p.stat().st_size > MAX_SCAN_FILE_BYTES
    except OSError:
        return True


def _iter_source_files(root: Path, extensions: set[str], max_files: int = 80) -> list[Path]:
    if root.is_file():
        if (root.suffix.lower() in extensions or root.name.lower() == "schema.prisma") and not _is_skippable_file(root):
            return [root]
        return []
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        for fn in sorted(filenames):
            p = Path(dirpath) / fn
            if (p.suffix.lower() in extensions or fn.lower() == "schema.prisma") and not _is_skippable_file(p):
                files.append(p)
                if len(files) >= max_files:
                    return files
    return files


def _package_name_for(root: Path, file_path: Path) -> str:
    if root.is_file():
        return root.parent.name or "Root"
    try:
        rel = file_path.relative_to(root)
        parts = rel.parts[:-1]
        if not parts:
            return root.name or "Root"
        return parts[-1]
    except ValueError:
        return file_path.parent.name or "Root"


def _extract_referenced_types(type_str: str) -> list[str]:
    found: list[str] = []
    for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", type_str or ""):
        if tok.lower() not in PRIMITIVE_TYPES:
            found.append(tok)
    return found


# ---------------------------------------------------------
# 1. Python AST Class & ORM Parser
# ---------------------------------------------------------

def _annotation_str(node: ast.AST | None) -> str:
    if node is None:
        return "Any"
    try:
        return ast.unparse(node)
    except Exception:
        return "Any"


def _parse_python_classes(file_path: Path, pkg_name: str) -> tuple[list[dict[str, Any]], list[tuple[str, str, str]]]:
    classes: list[dict[str, Any]] = []
    raw_rels: list[tuple[str, str, str]] = []
    try:
        src = file_path.read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(src, filename=str(file_path))
    except SyntaxError:
        return classes, raw_rels

    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        bases = [_annotation_str(b).split(".")[-1] for b in node.bases]
        is_abstract = any(b in ("ABC", "Protocol") for b in bases)
        is_interface = "Protocol" in bases

        attrs: list[str] = []
        methods: list[str] = []
        seen_attrs: set[str] = set()

        for item in node.body:
            if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                aname = item.target.id
                if aname.startswith("__") and aname.endswith("__"):
                    continue
                atype = _annotation_str(item.annotation)
                vis = "-" if aname.startswith("_") else "+"
                attrs.append(f"{vis} {aname}: {atype}")
                seen_attrs.add(aname)
                for ref in _extract_referenced_types(atype):
                    if ref != node.name:
                        raw_rels.append((node.name, ref, "Usage"))
            elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fname = item.name
                if fname == "__init__":
                    for stmt in ast.walk(item):
                        if (
                            isinstance(stmt, ast.AnnAssign)
                            and isinstance(stmt.target, ast.Attribute)
                            and isinstance(stmt.target.value, ast.Name)
                            and stmt.target.value.id == "self"
                        ):
                            aname = stmt.target.attr
                            if aname not in seen_attrs:
                                atype = _annotation_str(stmt.annotation)
                                vis = "-" if aname.startswith("_") else "+"
                                attrs.append(f"{vis} {aname}: {atype}")
                                seen_attrs.add(aname)
                                for ref in _extract_referenced_types(atype):
                                    if ref != node.name:
                                        raw_rels.append((node.name, ref, "Usage"))
                    continue
                if fname.startswith("__") and fname.endswith("__"):
                    continue
                params = []
                for arg in item.args.args:
                    if arg.arg in ("self", "cls"):
                        continue
                    pt = _annotation_str(arg.annotation) if arg.annotation else "Any"
                    params.append(f"{arg.arg}: {pt}")
                ret = _annotation_str(item.returns) if item.returns else "void"
                vis = "-" if fname.startswith("_") else "+"
                methods.append(f"{vis} {fname}({', '.join(params[:4])}): {ret}")

        classes.append({
            "name": node.name,
            "package": pkg_name,
            "is_abstract": is_abstract,
            "is_interface": is_interface,
            "attributes": attrs[:12],
            "methods": methods[:12],
        })
        for base in bases:
            if base not in ("object", "ABC", "Protocol", "BaseModel", "Enum", "Exception"):
                raw_rels.append((node.name, base, "Generalization"))

    return classes, raw_rels


# ---------------------------------------------------------
# 2. C# & TypeScript Class Parser
# ---------------------------------------------------------

_CS_TYPE_RE = re.compile(
    r"(?:public|internal|private|protected)?\s*(abstract\s+)?(?:sealed\s+|partial\s+|static\s+)?"
    r"(class|interface|record)\s+([A-Za-z_][A-Za-z0-9_]*)(?:<[^>]+>)?\s*(?::\s*([^{]+))?\s*\{"
)
_CS_PROP_RE = re.compile(
    r"(public|private|protected|internal)\s+(?:virtual\s+|override\s+|readonly\s+|static\s+)?"
    r"([A-Za-z_][A-Za-z0-9_<>,\.\?\s\[\]]+?)\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?:\{\s*get;|;)"
)
_CS_METHOD_RE = re.compile(
    r"(public|private|protected|internal)\s+(?:async\s+)?(?:virtual\s+|override\s+|static\s+|abstract\s+)?"
    r"([A-Za-z_][A-Za-z0-9_<>,\.\?\s\[\]]+?)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)"
)


def _extract_brace_block(src: str, open_idx: int) -> str:
    depth = 0
    for i in range(open_idx, len(src)):
        if src[i] == "{":
            depth += 1
        elif src[i] == "}":
            depth -= 1
            if depth == 0:
                return src[open_idx + 1 : i]
    return src[open_idx + 1 :]


def _parse_csharp_classes(file_path: Path, pkg_name: str) -> tuple[list[dict[str, Any]], list[tuple[str, str, str]]]:
    classes: list[dict[str, Any]] = []
    raw_rels: list[tuple[str, str, str]] = []
    src = file_path.read_text(encoding="utf-8", errors="ignore")
    ns_m = re.search(r"namespace\s+([A-Za-z0-9_\.]+)", src)
    pkg = ns_m.group(1).split(".")[-1] if ns_m else pkg_name

    for m in _CS_TYPE_RE.finditer(src):
        is_abs = bool(m.group(1))
        kind = m.group(2)
        name = m.group(3)
        bases_str = (m.group(4) or "").strip()
        body = _extract_brace_block(src, m.end() - 1)

        attrs: list[str] = []
        methods: list[str] = []
        seen_names: set[str] = set()

        for pm in _CS_PROP_RE.finditer(body):
            vis_kw, ptype, pname = pm.group(1), pm.group(2).strip(), pm.group(3)
            if ptype.lower() in ("class", "interface", "return", "new", "var") or pname in seen_names:
                continue
            seen_names.add(pname)
            vis = "+" if vis_kw == "public" else ("#" if vis_kw == "protected" else "-")
            attrs.append(f"{vis} {pname}: {ptype}")
            for ref in _extract_referenced_types(ptype):
                if ref != name:
                    raw_rels.append((name, ref, "Usage"))

        for mm in _CS_METHOD_RE.finditer(body):
            vis_kw, rtype, mname, params_raw = mm.group(1), mm.group(2).strip(), mm.group(3), mm.group(4).strip()
            if mname == name or mname in seen_names or rtype.lower() in ("if", "for", "while", "switch", "return", "new"):
                continue
            seen_names.add(mname)
            vis = "+" if vis_kw == "public" else ("#" if vis_kw == "protected" else "-")
            params_clean = []
            if params_raw:
                for p in params_raw.split(",")[:4]:
                    parts = p.strip().split()
                    if len(parts) >= 2:
                        params_clean.append(f"{parts[-1]}: {' '.join(parts[:-1])}")
            methods.append(f"{vis} {mname}({', '.join(params_clean)}): {rtype}")

        classes.append({
            "name": name,
            "package": pkg,
            "is_abstract": is_abs,
            "is_interface": kind == "interface",
            "attributes": attrs[:12],
            "methods": methods[:12],
        })
        if bases_str:
            for base in bases_str.split(","):
                bclean = base.strip().split("<")[0].strip()
                if bclean and bclean not in ("ControllerBase", "Controller", "DbContext", "Attribute"):
                    rel_kind = "Realization" if (bclean.startswith("I") and len(bclean) > 1 and bclean[1].isupper()) else "Generalization"
                    raw_rels.append((name, bclean, rel_kind))

    return classes, raw_rels


_TS_TYPE_RE = re.compile(
    r"(?:export\s+)?(?:default\s+)?(abstract\s+)?(class|interface)\s+([A-Za-z_][A-Za-z0-9_]*)"
    r"(?:<[^>]+>)?(?:\s+extends\s+([A-Za-z0-9_,\s<>]+?))?(?:\s+implements\s+([A-Za-z0-9_,\s<>]+?))?\s*\{"
)


def _parse_ts_classes(file_path: Path, pkg_name: str) -> tuple[list[dict[str, Any]], list[tuple[str, str, str]]]:
    classes: list[dict[str, Any]] = []
    raw_rels: list[tuple[str, str, str]] = []
    src = file_path.read_text(encoding="utf-8", errors="ignore")

    for m in _TS_TYPE_RE.finditer(src):
        is_abs = bool(m.group(1))
        kind = m.group(2)
        name = m.group(3)
        ext_str = (m.group(4) or "").strip()
        impl_str = (m.group(5) or "").strip()
        body = _extract_brace_block(src, m.end() - 1)

        attrs: list[str] = []
        methods: list[str] = []
        for line in body.splitlines():
            s = line.strip()
            if not s or s.startswith(("//", "*", "/*", "constructor")):
                continue
            mm = re.match(r"^(?:(public|private|protected)\s+)?(?:async\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)\s*(?::\s*([A-Za-z0-9_<>\[\]\|\s]+))?", s)
            if mm and mm.group(2) not in ("if", "for", "while", "switch", "return", "catch"):
                vis = "-" if mm.group(1) == "private" else ("#" if mm.group(1) == "protected" else "+")
                ret = (mm.group(4) or "void").strip()
                methods.append(f"{vis} {mm.group(2)}({mm.group(3).strip()[:40]}): {ret}")
                continue
            pm = re.match(r"^(?:(public|private|protected)\s+)?(?:readonly\s+)?([A-Za-z_][A-Za-z0-9_]*)\??\s*:\s*([A-Za-z0-9_<>\[\]\|\s]+?)\s*[;=,]", s)
            if pm:
                vis = "-" if pm.group(1) == "private" else ("#" if pm.group(1) == "protected" else "+")
                ptype = pm.group(3).strip()
                attrs.append(f"{vis} {pm.group(2)}: {ptype}")
                for ref in _extract_referenced_types(ptype):
                    if ref != name:
                        raw_rels.append((name, ref, "Usage"))

        classes.append({
            "name": name,
            "package": pkg_name,
            "is_abstract": is_abs,
            "is_interface": kind == "interface",
            "attributes": attrs[:12],
            "methods": methods[:12],
        })
        for b in ext_str.split(","):
            bc = b.strip().split("<")[0].strip()
            if bc:
                raw_rels.append((name, bc, "Generalization"))
        for b in impl_str.split(","):
            bc = b.strip().split("<")[0].strip()
            if bc:
                raw_rels.append((name, bc, "Realization"))

    return classes, raw_rels


# ---------------------------------------------------------
# 3. SQL DDL & Prisma ERD Parser
# ---------------------------------------------------------

_SQL_CREATE_TABLE_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:[\"`\[]?[A-Za-z0-9_]+[\"`\]]?\.)?[\"`\[]?([A-Za-z0-9_а-яА-ЯёЁ\s\-]+?)[\"`\]]?\s*\(",
    flags=re.IGNORECASE,
)


def _extract_paren_block(src: str, open_idx: int) -> str:
    depth = 0
    for i in range(open_idx, len(src)):
        if src[i] == "(":
            depth += 1
        elif src[i] == ")":
            depth -= 1
            if depth == 0:
                return src[open_idx + 1 : i]
    return src[open_idx + 1 :]


def _split_sql_items(block: str) -> list[str]:
    items: list[str] = []
    curr: list[str] = []
    depth = 0
    for ch in block:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            items.append("".join(curr).strip())
            curr = []
            continue
        curr.append(ch)
    if curr:
        items.append("".join(curr).strip())
    return [it for it in items if it]


def _parse_sql_erd(file_path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    entities: list[dict[str, Any]] = []
    relations: list[str] = []
    src = file_path.read_text(encoding="utf-8", errors="ignore")
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.DOTALL)
    src = re.sub(r"--[^\n]*", "", src)

    for m in _SQL_CREATE_TABLE_RE.finditer(src):
        tname = m.group(1).strip()
        block = _extract_paren_block(src, m.end() - 1)
        cols: list[str] = []
        pk_cols: set[str] = set()
        fk_cols: set[str] = set()

        items = _split_sql_items(block)
        # First pass: table-level constraints
        for it in items:
            upper = it.upper()
            pkm = re.search(r"PRIMARY\s+KEY\s*\(([^)]+)\)", it, flags=re.IGNORECASE)
            if upper.startswith(("PRIMARY KEY", "CONSTRAINT")) and pkm:
                for c in pkm.group(1).split(","):
                    pk_cols.add(c.strip().strip('"`[]'))
            fkm = re.search(
                r"FOREIGN\s+KEY\s*\(([^)]+)\)\s*REFERENCES\s+(?:[\"`\[]?[A-Za-z0-9_]+[\"`\]]?\.)?[\"`\[]?([A-Za-z0-9_а-яА-ЯёЁ\s\-]+?)[\"`\]]?\s*\(",
                it,
                flags=re.IGNORECASE,
            )
            if fkm:
                for c in fkm.group(1).split(","):
                    fk_cols.add(c.strip().strip('"`[]'))
                ref_table = fkm.group(2).strip()
                relations.append(f"{ref_table} 1:N {tname}")

        # Second pass: column definitions
        for it in items:
            upper = it.upper().lstrip()
            if upper.startswith(("PRIMARY KEY", "FOREIGN KEY", "CONSTRAINT", "UNIQUE", "CHECK", "INDEX", "KEY ")):
                continue
            cm = re.match(r'^[\"`\[]?([A-Za-z0-9_а-яА-ЯёЁ]+)[\"`\]]?\s+([A-Za-z0-9_]+(?:\s*\(\s*\d+(?:\s*,\s*\d+)?\s*\))?)', it)
            if not cm:
                continue
            cname = cm.group(1).strip()
            ctype = cm.group(2).strip()
            flags: list[str] = []
            if "PRIMARY KEY" in upper or cname in pk_cols:
                flags.append("PK")
            ref_m = re.search(r"REFERENCES\s+(?:[\"`\[]?[A-Za-z0-9_]+[\"`\]]?\.)?[\"`\[]?([A-Za-z0-9_а-яА-ЯёЁ\s\-]+?)[\"`\]]?(?:\s*\(|$|\s)", it, flags=re.IGNORECASE)
            if ref_m or cname in fk_cols:
                flags.append("FK")
                if ref_m:
                    relations.append(f"{ref_m.group(1).strip()} 1:N {tname}")
            if "UNIQUE" in upper and "PK" not in flags:
                flags.append("UNIQUE")
            if "NOT NULL" in upper and "PK" not in flags:
                flags.append("NOT NULL")
            cols.append(f"{cname}: {ctype}" + (f" {' '.join(flags)}" if flags else ""))

        if cols:
            entities.append({"name": tname, "columns": cols})

    return entities, list(dict.fromkeys(relations))


def _parse_prisma_erd(file_path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    entities: list[dict[str, Any]] = []
    relations: list[str] = []
    src = file_path.read_text(encoding="utf-8", errors="ignore")
    prisma_types = {
        "Int": "int4", "BigInt": "int8", "String": "varchar(255)", "Boolean": "bool",
        "DateTime": "timestamp", "Float": "float8", "Decimal": "numeric(15, 2)", "Json": "jsonb",
    }

    for m in re.finditer(r"model\s+([A-Za-z_][A-Za-z0-9_]*)\s*\{", src):
        mname = m.group(1)
        body = _extract_brace_block(src, m.end() - 1)
        cols: list[str] = []
        fk_fields: set[str] = set()

        for line in body.splitlines():
            rel_m = re.search(r"@relation\([^)]*fields:\s*\[([^\]]+)\]", line)
            if rel_m:
                for f in rel_m.group(1).split(","):
                    fk_fields.add(f.strip())
                tm = re.match(r"^\s*[A-Za-z_][A-Za-z0-9_]*\s+([A-Za-z_][A-Za-z0-9_]*)", line)
                if tm:
                    relations.append(f"{tm.group(1)} 1:N {mname}")

        for line in body.splitlines():
            s = line.strip()
            if not s or s.startswith(("//", "@@")):
                continue
            fm = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s+([A-Za-z_][A-Za-z0-9_]*)(\[\]|\?)?(.*)$", s)
            if not fm:
                continue
            fname, ftype, mod, rest = fm.group(1), fm.group(2), fm.group(3) or "", fm.group(4)
            if mod == "[]" or ftype not in prisma_types:
                continue
            sql_t = prisma_types[ftype]
            flags: list[str] = []
            if "@id" in rest:
                flags.append("PK")
            if fname in fk_fields:
                flags.append("FK")
            if "@unique" in rest and "PK" not in flags:
                flags.append("UNIQUE")
            if mod != "?" and "PK" not in flags:
                flags.append("NOT NULL")
            cols.append(f"{fname}: {sql_t}" + (f" {' '.join(flags)}" if flags else ""))

        if cols:
            entities.append({"name": mname, "columns": cols})

    return entities, list(dict.fromkeys(relations))


# ---------------------------------------------------------
# 4. Component Architecture Scanner (Folder Modules + Imports)
# ---------------------------------------------------------

def _scan_components(root: Path, max_files: int = 80) -> dict[str, Any]:
    files = _iter_source_files(root, {".py", ".ts", ".tsx", ".js", ".cs", ".java"}, max_files=max_files)
    packages: dict[str, list[str]] = {}
    file_to_pkg: dict[str, str] = {}

    for f in files:
        pkg = _package_name_for(root, f)
        stem = f.stem
        if stem == "__init__":
            continue
        packages.setdefault(pkg, [])
        if stem not in packages[pkg]:
            packages[pkg].append(stem)
        file_to_pkg[stem.lower()] = pkg

    components: list[str] = []
    pkg_names = list(packages.keys())[:8]
    for pkg in pkg_names:
        components.append(f"{pkg} [package]")
        for mod in packages[pkg][:8]:
            components.append(f"{mod} @{pkg}")

    relations: list[str] = []
    seen_rels: set[tuple[str, str]] = set()
    valid_mods = {mod for pkg in pkg_names for mod in packages[pkg][:8]}

    for f in files:
        src_mod = f.stem
        if src_mod not in valid_mods:
            continue
        txt = f.read_text(encoding="utf-8", errors="ignore")
        targets: set[str] = set()
        for imp in re.findall(r"(?:from|import)\s+([A-Za-z0-9_\.]+)", txt):
            last = imp.split(".")[-1]
            if last in valid_mods and last != src_mod:
                targets.add(last)
        for imp in re.findall(r"from\s+['\"]([^'\"]+)['\"]", txt):
            last = Path(imp).stem
            if last in valid_mods and last != src_mod:
                targets.add(last)
        for tgt in sorted(targets):
            if (src_mod, tgt) not in seen_rels:
                seen_rels.add((src_mod, tgt))
                relations.append(f"{src_mod} ..> {tgt} <<use>>")

    return {"components": components, "relations": relations[:45]}


# ---------------------------------------------------------
# Public Scanner Entrypoint
# ---------------------------------------------------------

def scan_codebase_to_spec(
    target_path: str,
    diagram_type: str = "class",
    max_files: int = 60,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Scan a directory or file locally and return (build_diagram_spec, stats)."""
    root = Path(target_path).resolve()
    if not root.exists():
        raise FileNotFoundError(f"Path not found: {target_path}")

    dtype = (diagram_type or "class").strip().lower()
    if dtype in ("erd", "er", "database", "db"):
        files = _iter_source_files(root, {".sql", ".prisma", ".py", ".cs"}, max_files=max_files)
        entities: list[dict[str, Any]] = []
        relations: list[str] = []
        scanned = 0
        for f in files:
            if f.suffix.lower() == ".sql":
                ents, rels = _parse_sql_erd(f)
                entities.extend(ents)
                relations.extend(rels)
                scanned += 1
            elif f.suffix.lower() == ".prisma" or f.name.lower() == "schema.prisma":
                ents, rels = _parse_prisma_erd(f)
                entities.extend(ents)
                relations.extend(rels)
                scanned += 1

        # Fallback: extract Python/C# model classes as ERD tables if no SQL/Prisma found
        if not entities:
            cls_spec, _ = scan_codebase_to_spec(str(root), diagram_type="class", max_files=max_files)
            type_map = {
                "int": "int4", "int32": "int4", "int64": "int8", "long": "int8", "short": "int2",
                "bool": "bool", "boolean": "bool", "float": "float8", "double": "float8",
                "decimal": "numeric(15, 2)", "datetime": "timestamp", "date": "date",
                "uuid": "uuid", "guid": "uuid",
            }
            for c in cls_spec.get("classes", [])[:20]:
                if not c.get("attributes"):
                    continue
                cols = ["id: int4 PK"]
                for a in c["attributes"]:
                    cleaned = a.lstrip("+-# ").strip()
                    if ":" in cleaned:
                        an, at = cleaned.split(":", 1)
                        an_s = an.strip()
                        if an_s.lower() == "id":
                            continue
                        base_t = re.sub(r"Optional\[(.+)\]", r"\1", at.strip()).rstrip("?").split(".")[-1].lower()
                        sql_t = type_map.get(base_t, "varchar(255)")
                        fk_tag = " FK" if an_s.lower().endswith("_id") else ""
                        cols.append(f"{an_s}: {sql_t}{fk_tag}")
                entities.append({"name": c["name"], "columns": cols})
                scanned += 1

            # Auto-infer 1:N relations from *_id columns in fallback tables
            ent_lookup = {e["name"].lower().rstrip("s"): e["name"] for e in entities}
            for e in entities:
                for col_s in e["columns"]:
                    cname = col_s.split(":", 1)[0].strip().lower()
                    if cname.endswith("_id"):
                        ref = cname[:-3].rstrip("s")
                        if ref in ent_lookup and ent_lookup[ref] != e["name"]:
                            relations.append(f"{ent_lookup[ref]} 1:N {e['name']}")

        # Keep only relations whose endpoints exist
        ent_names = {e["name"].lower(): e["name"] for e in entities}
        clean_rels: list[str] = []
        for r in dict.fromkeys(relations):
            m = re.match(r"^(.+?)\s+(1:N|1:1|N:1|M:N)\s+(.+)$", r)
            if m and m.group(1).strip().lower() in ent_names and m.group(3).strip().lower() in ent_names:
                clean_rels.append(f"{ent_names[m.group(1).strip().lower()]} {m.group(2)} {ent_names[m.group(3).strip().lower()]}")

        spec = {"project_name": root.name, "entities": entities[:25], "relations": clean_rels[:40]}
        return spec, {"files_scanned": scanned, "entities": len(spec["entities"]), "relations": len(spec["relations"])}

    if dtype in ("component", "components"):
        spec = _scan_components(root, max_files=max_files)
        spec["project_name"] = root.name
        return spec, {"components": len(spec["components"]), "relations": len(spec["relations"])}

    # Default: Class Diagram
    files = _iter_source_files(root, {".py", ".cs", ".ts", ".tsx", ".js"}, max_files=max_files)
    all_classes: list[dict[str, Any]] = []
    all_raw_rels: list[tuple[str, str, str]] = []
    pkg_set: list[str] = []

    for f in files:
        pkg = _package_name_for(root, f)
        ext = f.suffix.lower()
        if ext == ".py":
            cls_list, rels = _parse_python_classes(f, pkg)
        elif ext == ".cs":
            cls_list, rels = _parse_csharp_classes(f, pkg)
        else:
            cls_list, rels = _parse_ts_classes(f, pkg)

        for c in cls_list:
            if c["package"] and c["package"] not in pkg_set:
                pkg_set.append(c["package"])
            all_classes.append(c)
        all_raw_rels.extend(rels)

    # Deduplicate classes by name (keep first) and cap for readable diagram size
    dedup_classes: list[dict[str, Any]] = []
    known_names: set[str] = set()
    for c in all_classes:
        if c["name"] not in known_names:
            known_names.add(c["name"])
            dedup_classes.append(c)
        if len(dedup_classes) >= 30:
            break

    used_pkgs = list(dict.fromkeys(c["package"] for c in dedup_classes if c.get("package")))
    rel_strings: list[str] = []
    seen_rel: set[tuple[str, str, str]] = set()
    for src, tgt, rtype in all_raw_rels:
        if src in known_names and tgt in known_names and src != tgt and (src, tgt, rtype) not in seen_rel:
            seen_rel.add((src, tgt, rtype))
            if rtype == "Generalization":
                rel_strings.append(f"{src} --|> {tgt}")
            elif rtype == "Realization":
                rel_strings.append(f"{src} ..|> {tgt}")
            else:
                rel_strings.append(f"{src} ..> {tgt} <<use>>")

    spec = {
        "project_name": root.name,
        "packages": [{"name": p} for p in used_pkgs],
        "classes": dedup_classes,
        "relations": rel_strings[:50],
    }
    stats = {
        "files_scanned": len(files),
        "packages": len(used_pkgs),
        "classes": len(dedup_classes),
        "relations": len(spec["relations"]),
    }
    return spec, stats
