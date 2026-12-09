<div align="center">

# MCP Visual Paradigm

**Token-efficient Model Context Protocol (MCP) bridge between AI agents and Visual Paradigm**

Design and natively render **6 UML & ERD diagram types** directly inside **Visual Paradigm (14.x – 18.x+)** with automatic orthogonal connector routing, native `fitSize()` typography, and an offline OMG XMI 2.1 fallback.

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-Model_Context_Protocol-412991?style=for-the-badge&logo=anthropic&logoColor=white)](https://modelcontextprotocol.io/)
[![Visual Paradigm](https://img.shields.io/badge/Visual_Paradigm-14.x_--_18.x+-00599C?style=for-the-badge)](https://www.visual-paradigm.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)](LICENSE)

</div>

---

## Architecture & Modes

```text
[ AI Agent / IDE (Claude, Gemini, Cursor, Windsurf, Antigravity) ]
        │  MCP stdio (7 compact tools, ~1,500 tokens total)
        ▼
┌────────────────────────────────────────────────────────────────┐
│                  MCP Visual Paradigm Server                    │
│  • Compact DSL Parser (60-70% fewer LLM output tokens)         │
│  • Rules Engine, Label Sanitizer & Auto-Fix Linter             │
│  • Smart Layout & Orthogonal Multi-Point Waypoint Engine       │
└───────────────────────────────┬────────────────────────────────┘
                                │
        ┌───────────────────────┴───────────────────────┐
        ▼                                               ▼
[ 1. Live Sync (Recommended) ]              [ 2. Standalone Offline ]
Universal Java 8 Plugin (VP 14-18+)         OMG XMI 2.1 + Orthogonal Routes
HTTP JSON → Native VP OpenAPI               Saved locally as .xmi file
Built-in fitSize() + yFiles Auto-Layout     Project → Import → XMI...
Orthogonal Edge Router & Label Layout
```

### 1. Native Live Sync Mode (Recommended, Zero XMI)
- Sends compact JSON to the universal Java plugin (`http://127.0.0.1:19842/render`).
- Creates native Visual Paradigm models and shapes directly via `IModelElementFactory` and `DiagramManager`.
- Uses Visual Paradigm's own `fitSize()`, `Hierarchical` / `Orthogonal` auto-layout, **Orthogonal Edge Router** (right-angle connectors with crossing minimization and arc jumps), and **Label Layout**.
- Updates diagrams cleanly by name without creating duplicate tabs, and supports live project inspection (`GET /project`).

### 2. Standalone XMI 2.1 Fallback Mode
- Works without installing the plugin or running Visual Paradigm.
- Generates OMG XMI 2.1 with native Visual Paradigm extensions (`DBTable`, `DBColumn`, `DBForeignKey`, `State2`, `Transition2`), per-column FK binding, and multi-point orthogonal connector waypoints.

---

## Supported Diagrams (8 Types)

1. **UML Class Diagram** — nested packages, classes, abstract classes, interfaces, attributes, methods, `Composition`, `Aggregation`, `Generalization`, `Realization`, `Dependency`, `Usage` (`«use»`), `Association`, wrapped notes.
2. **ER Diagram (Physical Database Schema)** — `DBTable`, `DBColumn`, PostgreSQL & ANSI SQL types (`uuid`, `int4`, `int8`, `varchar`, `text`, `numeric`, `timestamp with time zone`, `bool`, `bytea`, etc.), strict single-PK validation, identifying & non-identifying foreign keys (`1:1`, `1:N`, `N:1`, `M:N`).
3. **UML Use Case Diagram** — primary/secondary actors, system boundary containment, `Association`, `«Include»`, `«Extend»` with named extension points, `Generalization`.
4. **UML State Machine Diagram** — `Initial`, `State` (with `entry`, `do`, `exit` and nested composite states), `Final`, guarded transitions, branch-aware layered layout.
5. **UML Activity Diagram** — flow-aligned swimlanes (`ActivityPartition`), `Initial`, `Action`, `Decision`, `Merge`, `Fork`, `Join`, `Final`, `FlowFinal`, guarded `ControlFlow` & `ObjectFlow`.
6. **UML Deployment Diagram** — equal-height tiered infrastructure (`Node`, `Device`, nested `ExecutionEnvironment`), deployed `Artifact`s, protocol-labeled `CommunicationPath`s, `«deploy»` links.
7. **UML Component Diagram** — nested packages & components, stereotypes, ports, provided/required interfaces (`Realization`, `Usage`), `Dependency`, `Association`.
8. **UML Sequence Diagram** — Actor & Object lifelines, numbered sync calls, dashed returns, self-messages, and `alt` / `opt` / `loop` / `par` Combined Fragments with guarded operands.

---

## Quick Start

### 1. Install Python Dependencies (Python 3.10+)

```bash
git clone https://github.com/Larom4ik/mcp-visual-paradigm.git
cd mcp-visual-paradigm
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Install the Universal Visual Paradigm Plugin (VP 14.x – 18.x+)

```cmd
install_plugin.bat
```

The installer automatically detects your installed Visual Paradigm directory (any version/edition), compiles to universal Java 8 bytecode (or deploys the prebuilt JAR if no JDK is present), and installs to `%APPDATA%\VisualParadigm\plugins\com.mcp.visualparadigm\`. Restart Visual Paradigm to activate the **MCP** menu (`Connect` / `Disconnect` / `Import XMI`).

### 3. Connect Your MCP Client

Add to Cursor (`.cursor/mcp.json`), Claude Desktop (`claude_desktop_config.json`), or Antigravity IDE (`.agents/mcp_config.json`):

```json
{
  "mcpServers": {
    "visual-paradigm": {
      "command": "python",
      "args": ["D:\\mcp\\mcp-visual-paradigm\\main.py"]
    }
  }
}
```

---

## MCP Tools (7 Focused Tools)

Designed for minimal context consumption (~1,500 tokens total instead of ~10,000+ for granular toolsets):

| Tool | Purpose |
| :--- | :--- |
| `read_requirements(filepath)` | Read `.docx`, `.md`, `.txt`, or `.json` technical specs directly as Markdown. |
| `build_diagram(diagram_type, spec, mode, diagram_name, layout, connector_style, export_path)` | Build an entire diagram (`class`, `erd`, `use_case`, `state`, `activity`, `deployment`, or `batch`) in one call using compact 1-line DSL strings or full dicts. Renders natively in VP when connected or exports XMI when offline. |
| `patch_diagram(ops, sync, layout, connector_style)` | Apply incremental edits (`add_attribute`, `add_method`, `add_column`, `add_relation`, `add_note`, `set_doc`, `remove`, `clear`) in a single batch call. |
| `layout_diagram(diagram_name, layout, connector_style)` | Re-run Visual Paradigm's native layout (`auto`, `hierarchical`, `orthogonal`, `tree`, `organic`, `route_only`) and connector styling (`rectilinear`, `round_rectilinear`, `oblique`, `curved`). |
| `inspect_project(source, diagram_name)` | Compact summary of the in-memory model and/or live diagrams open in Visual Paradigm. |
| `export_diagram(format, diagram_name, filepath, layout, connector_style)` | Sync to VP (`live`), write standalone `xmi`, or export on-demand `png`. |
| `get_blueprint(diagram_type, domain)` | Retrieve a canonical reference schema for any diagram type. |

### Compact DSL Example (ERD)

```json
{
  "project_name": "ShopDB",
  "entities": [
    { "name": "users", "columns": ["id: uuid PK", "email: varchar(255) NOT NULL UNIQUE"] },
    { "name": "orders", "columns": ["id: uuid PK", "user_id: uuid FK NOT NULL", "total: numeric(12)"] }
  ],
  "relations": ["users 1:N orders"]
}
```
