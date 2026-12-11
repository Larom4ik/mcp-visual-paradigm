<div align="center">

<img src="assets/banner.svg" alt="MCP Visual Paradigm" width="900">

<p>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+"></a>
  <a href="https://modelcontextprotocol.io/"><img src="https://img.shields.io/badge/MCP-stdio-412991?style=flat-square&logo=anthropic&logoColor=white" alt="MCP"></a>
  <a href="https://www.visual-paradigm.com/"><img src="https://img.shields.io/badge/Visual%20Paradigm-14.x--18.x%2B-00599C?style=flat-square" alt="Visual Paradigm 14-18+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-2ea44f?style=flat-square" alt="MIT License"></a>
</p>

<p>
  Bidirectional Model Context Protocol (MCP) server and universal Java plugin for generating, inspecting, and reverse-engineering UML and ER diagrams directly inside <strong>Visual Paradigm</strong>.
</p>

<p>
  <a href="#why-this-server">Why This Server</a> &middot;
  <a href="#supported-diagrams">Diagrams</a> &middot;
  <a href="#quick-start">Quick Start</a> &middot;
  <a href="#mcp-client-configuration">Client Setup</a> &middot;
  <a href="#tools-resources--prompts">Tools &amp; Resources</a> &middot;
  <a href="#troubleshooting">Troubleshooting</a>
</p>

</div>

---

<div align="center">
  <img src="assets/workflow.svg" alt="MCP Visual Paradigm Capabilities" width="900">
</div>

---

## Why This Server

| Capability | `mcp-visual-paradigm` | Typical Granular VP Plugins |
| :--- | :--- | :--- |
| **Schema Overhead** | **9 tools (~2k tokens)** + on-demand MCP Resources | 100+ tools (~25k–35k tokens before first message) |
| **Calls per Diagram** | **1 call** via compact 1-line DSL | 15–40 sequential tool calls |
| **Visual Paradigm Support** | **Universal Java 8 plugin (VP 14.x – 18.x+, 58 KB JAR)** | Tied to specific VP/JDK version |
| **Offline Mode** | Full **OMG XMI 2.1 fallback** with orthogonal routing | Requires VP running |
| **Project Memory** | **Cross-Diagram Knowledge Graph + User Style Memory** | Stateless per call |
| **Reverse Engineering** | **Local multi-language codebase scanner** (~0 LLM tokens) | Manual file reading |
| **Layout Verification** | **Automatic structural Geometry Audit** (`overlaps`, `out_of_parent`) | Blind placement or costly vision loops |

### Core Features

- **Native Live Sync (Zero XMI)** — Streams compact JSON to the embedded plugin (`http://127.0.0.1:19842`) and creates native models/shapes through Visual Paradigm OpenAPI with `fitSize()`, hierarchical/orthogonal layout, rectilinear edge routing, and label placement.
- **Cross-Diagram Architecture Knowledge Graph** — Persists entities and relationships across all diagrams in `.vp-mcp/architecture_graph.json`, infers cross-diagram bridges (e.g. `ERD Table <-> Domain Class <-> Component`), and supports impact analysis.
- **User Style Memory** — Remembers your preferred diagramming language, SQL dialect (`PostgreSQL`, `MySQL`, `MSSQL`), connector style, vertical package stacking, and custom rules across sessions — and can learn them directly from an open Visual Paradigm diagram via `project_memory(action="learn_style")`.
- **Zero-Token Local Codebase Scanner** — Parses Python (AST), C# (.NET / EF Core), TypeScript/JavaScript, Prisma schemas, and SQL DDL locally into Class, ER, or Component diagrams without dumping source files into the LLM context window.
- **Deep Bidirectional Inspection** — Reads open Visual Paradigm diagrams including table columns, SQL types, PK/FK/Unique constraints, class attributes/methods, connectors, and geometry audit metrics — enabling diagram-to-SQL / diagram-to-code generation.

---

## Supported Diagrams

| Diagram Type | `diagram_type` | Key Elements & Relations |
| :--- | :--- | :--- |
| **Class Diagram** | `class` | Nested packages, classes, abstract classes, interfaces, attributes, methods, `Composition`, `Aggregation`, `Generalization`, `Realization`, `Dependency`, `Usage` (`<<use>>`), `Association`, notes |
| **ER Diagram** | `erd` | `DBTable`, `DBColumn`, PostgreSQL & ANSI SQL types with precision/scale (`numeric(15, 2)`), single-PK enforcement, `UNIQUE` / `NOT NULL`, identifying & non-identifying FKs (`1:1`, `1:N`, `N:1`, `M:N`) |
| **Use Case Diagram** | `use_case` | Actors, native `System Boundary`, use cases, `Association`, `<<Include>>`, `<<Extend>>` with named extension points, `Generalization` |
| **State Machine** | `state` | `Initial`, `State` (`entry` / `do` / `exit`), nested composite states, `Final`, guarded transitions |
| **Activity Diagram** | `activity` | Flow-aligned swimlanes (`ActivityPartition`), `Initial`, `Action`, `Decision`, `Merge`, `Fork`, `Join`, `Final`, `FlowFinal`, guarded flows |
| **Deployment Diagram** | `deployment` | Equal-height tiered `Node`, `<<device>>`, nested `<<executionEnvironment>>`, deployed `<<artifact>>`, protocol-labeled `CommunicationPath`, `<<deploy>>` |
| **Component Diagram** | `component` | Nested packages and components, stereotypes, ports, interfaces, `Realization`, `Usage` (`<<use>>`), `Dependency`, `Association` |
| **Sequence Diagram** | `sequence` | Actor and object lifelines, numbered sync calls, dashed returns, self-messages, `alt` / `opt` / `loop` / `par` combined fragments with guarded operands |

---

## Quick Start

### Prerequisites

- **Python 3.10+** (or [`uv`](https://docs.astral.sh/uv/) for zero-clone `uvx` execution)
- **Visual Paradigm** (14.x, 15.x, 16.x, 17.x, or 18.x+, any edition) — optional if using offline XMI export only

### Option A: Zero-Clone Install via `uvx` (Recommended)

Install the universal Visual Paradigm plugin in one command (no JDK or git clone required):

```bash
uvx mcp-visual-paradigm install-plugin
```

Restart Visual Paradigm, open the **MCP** toolbar tab, and click **Connect**. You can verify the bridge at any time:

```bash
uvx mcp-visual-paradigm status
```

### Option B: Install from Source

<details>
<summary>Clone repository and build locally</summary>

```bash
git clone https://github.com/Larom4ik/mcp-visual-paradigm.git
cd mcp-visual-paradigm
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Install the universal plugin (auto-detects Visual Paradigm 14–18+ and compiles to Java 8 bytecode, or deploys the bundled JAR if no JDK is present):

```cmd
install_plugin.bat
```

Or deploy via CLI on Windows / macOS / Linux:

```bash
python cli.py install-plugin
```

</details>

---

## MCP Client Configuration

### Using `uvx` (Recommended)

Works identically in **Cursor** (`.cursor/mcp.json`), **Claude Desktop** (`claude_desktop_config.json`), **Antigravity IDE** (`.agents/mcp_config.json`), **Windsurf**, and **VS Code** (`.vscode/mcp.json`):

```json
{
  "mcpServers": {
    "visual-paradigm": {
      "command": "uvx",
      "args": ["mcp-visual-paradigm"]
    }
  }
}
```

<details>
<summary>Using a local source checkout instead of <code>uvx</code></summary>

Replace `C:\\path\\to\\mcp-visual-paradigm` (or `/path/to/mcp-visual-paradigm` on macOS/Linux) with the directory where you cloned this repository:

```json
{
  "mcpServers": {
    "visual-paradigm": {
      "command": "C:\\path\\to\\mcp-visual-paradigm\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\mcp-visual-paradigm\\main.py"]
    }
  }
}
```

</details>

---

## Tools, Resources & Prompts

### MCP Tools (9 Focused Tools)

| Tool | Description |
| :--- | :--- |
| `build_diagram(diagram_type, spec, ...)` | Builds any of the 8 diagram types (or `batch`) in one call using compact 1-line DSL, renders natively in VP, updates the Knowledge Graph, and returns a Geometry Audit. |
| `patch_diagram(ops, sync, ...)` | Applies incremental edits (`add_attribute`, `add_method`, `add_column`, `add_relation`, `add_note`, `set_doc`, `remove`, `clear`) in a single call. |
| `scan_codebase(path, diagram_type, ...)` | Locally parses Python, C#, TypeScript, Prisma, or SQL DDL into Class, ER, or Component diagrams in VP with near-zero LLM input tokens. |
| `project_memory(action, target, data, scope)` | Manages the persistent Architecture Knowledge Graph (`summary`, `query`, `impact`, `sync_vp`, `clear`) and User Style Memory (`set_style`, `learn_style`). |
| `inspect_project(source, diagram_name, detailed)` | Returns a compact summary or deep structural dump (columns, SQL types, PK/FK, attributes, methods, connectors, geometry audit) of open VP diagrams. |
| `layout_diagram(diagram_name, layout, connector_style)` | Re-runs Visual Paradigm native layout (`auto`, `hierarchical`, `orthogonal`, `tree`, `organic`, `route_only`) and returns an updated Geometry Audit. |
| `export_diagram(format, diagram_name, filepath, ...)` | Syncs to Visual Paradigm (`live`), exports standalone OMG XMI 2.1 (`xmi`), or exports a rendered diagram image (`png`). |
| `read_requirements(filepath)` | Reads `.docx`, `.md`, `.txt`, or `.json` specification documents into clean Markdown. |
| `get_blueprint(diagram_type, domain)` | Returns a canonical reference specification for any supported diagram type. |

### MCP Resources (Zero-Overhead On-Demand Context)

- `vp://dsl-guide` — Compact 1-line DSL reference across all 8 diagram types.
- `vp://style-profile` — Active user styling conventions and custom rules.
- `vp://architecture-graph` — Persistent cross-diagram project entity and relationship graph.

### MCP Prompts (Built-in Workflow Templates)

- `spec_to_architecture` — Convert a requirements file into a coordinated UML & ERD suite following saved user style conventions.
- `code_to_diagrams` — Reverse-engineer a local repository into Class, ERD, and Component diagrams via `scan_codebase`.
- `vp_to_code` — Inspect an open Visual Paradigm diagram deeply and generate PostgreSQL DDL, EF Core, Pydantic, or TypeScript code.
- `audit_diagram` — Audit open diagrams for geometry overlaps, escaped containers, and cross-diagram drift.

<details>
<summary>Compact DSL Examples</summary>

**ER Diagram**
```json
{
  "entities": [
    {
      "name": "users",
      "columns": [
        "id: int4 PK",
        "email: varchar(255) NOT NULL UNIQUE",
        "created_at: timestamp NOT NULL"
      ]
    },
    {
      "name": "orders",
      "columns": [
        "id: int4 PK",
        "user_id: int4 FK NOT NULL",
        "total: numeric(15, 2) NOT NULL"
      ]
    }
  ],
  "relations": ["users 1:N orders"]
}
```

**Class Diagram**
```json
{
  "packages": [{"name": "Services"}, {"name": "Domain"}],
  "classes": [
    {
      "name": "OrderService",
      "package": "Services",
      "attributes": ["- repo: IOrderRepository"],
      "methods": ["+ createOrder(userId: int): Order"]
    },
    {
      "name": "IOrderRepository",
      "package": "Domain",
      "is_interface": true,
      "methods": ["+ save(order: Order): void"]
    }
  ],
  "relations": ["OrderService ..> IOrderRepository <<use>>"]
}
```

**Deployment Diagram**
```json
{
  "nodes": [
    "Client PC [device]",
    "Application Server [device]",
    ".NET 8 Runtime [env] @Application Server",
    "Database Server [device]",
    "PostgreSQL [env] @Database Server"
  ],
  "artifacts": [
    "index.html @Client PC",
    "Api.dll @.NET 8 Runtime",
    "app_db @PostgreSQL"
  ],
  "paths": [
    "Client PC -- Application Server : HTTPS (Port 443)",
    "Application Server -- Database Server : TCP/IP (Port 5432)"
  ]
}
```

</details>

---

## Troubleshooting

- **Live Sync not reachable**: Verify Visual Paradigm is running and **MCP -> Connect** is active, or run `uvx mcp-visual-paradigm status` (checks `http://127.0.0.1:19842/health`).
- **Plugin updates not taking effect**: Visual Paradigm caches plugin JARs in memory while running. Always restart Visual Paradigm after installing or rebuilding the plugin.
- **Offline mode (no plugin)**: When port `19842` is unreachable, `build_diagram` and `export_diagram(format="xmi")` write a standalone `.xmi` file that can be imported via **Project -> Import -> XMI...**.

---

## License

Released under the [MIT License](LICENSE).
