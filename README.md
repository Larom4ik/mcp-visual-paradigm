<div align="center">

<img src="assets/banner.svg" alt="MCP Visual Paradigm" width="900">

<p>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+"></a>
  <a href="https://modelcontextprotocol.io/"><img src="https://img.shields.io/badge/MCP-stdio-412991?style=flat-square" alt="MCP"></a>
  <a href="https://www.visual-paradigm.com/"><img src="https://img.shields.io/badge/Visual%20Paradigm-14.x--18.x%2B-00599C?style=flat-square" alt="Visual Paradigm 14-18+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-2ea44f?style=flat-square" alt="MIT License"></a>
</p>

<p>
  Model Context Protocol (MCP) server and universal Java plugin for building UML and ER diagrams directly inside <strong>Visual Paradigm</strong> from AI coding assistants.
</p>

<p>
  <a href="#features">Features</a> &middot;
  <a href="#supported-diagrams">Supported Diagrams</a> &middot;
  <a href="#installation">Installation</a> &middot;
  <a href="#mcp-client-configuration">Client Setup</a> &middot;
  <a href="#tools-reference">Tools</a> &middot;
  <a href="#troubleshooting">Troubleshooting</a>
</p>

</div>

---

## Features

- **Native Live Sync (Zero XMI)** — Sends compact JSON to the embedded plugin server (`http://127.0.0.1:19842`) and renders native Visual Paradigm models and shapes directly through the VP OpenAPI (`IModelElementFactory` + `DiagramManager`).
- **Universal Plugin (VP 14.x – 18.x+)** — Compiled to Java 8 bytecode with automatic Visual Paradigm installation detection across versions and editions.
- **Native Layout & Orthogonal Routing** — Uses Visual Paradigm's built-in `fitSize()`, hierarchical/orthogonal layout engines, rectilinear edge router with line jumps, and automatic label placement.
- **Low Token Footprint** — Consolidates the full modeling workflow into 7 focused tools (~1,500 schema tokens total) with a 1-line compact DSL that cuts LLM output tokens by 60–70%.
- **Offline XMI 2.1 Fallback** — Works even when Visual Paradigm is closed by exporting OMG XMI 2.1 files with Visual Paradigm native extensions (`DBTable`, `DBForeignKey`, `State2`) and orthogonal connector waypoints.
- **On-Demand PNG Export & Live Inspection** — Inspect open diagrams in the active VP project or export PNG snapshots directly from an AI agent.

---

## Supported Diagrams

| Diagram Type | `diagram_type` | Key Elements & Relations |
| :--- | :--- | :--- |
| **Class Diagram** | `class` | Nested packages, classes, abstract classes, interfaces, attributes, methods, `Composition`, `Aggregation`, `Generalization`, `Realization`, `Dependency`, `Usage` (`<<use>>`), `Association`, notes |
| **ER Diagram** | `erd` | `DBTable`, `DBColumn`, PostgreSQL & ANSI SQL types with precision/scale, single-PK enforcement, `UNIQUE` / `NOT NULL`, identifying & non-identifying FKs (`1:1`, `1:N`, `N:1`, `M:N`) |
| **Use Case Diagram** | `use_case` | Actors, native `System Boundary`, use cases, `Association`, `<<Include>>`, `<<Extend>>` with named extension points, `Generalization` |
| **State Machine** | `state` | `Initial`, `State` (`entry` / `do` / `exit`), nested composite states, `Final`, guarded transitions |
| **Activity Diagram** | `activity` | Flow-aligned swimlanes (`ActivityPartition`), `Initial`, `Action`, `Decision`, `Merge`, `Fork`, `Join`, `Final`, `FlowFinal`, guarded flows |
| **Deployment Diagram** | `deployment` | Equal-height tiered `Node`, `<<device>>`, nested `<<executionEnvironment>>`, deployed `<<artifact>>`, protocol-labeled `CommunicationPath`, `<<deploy>>` |
| **Component Diagram** | `component` | Nested packages and components, stereotypes, ports, interfaces, `Realization`, `Usage` (`<<use>>`), `Dependency`, `Association` |
| **Sequence Diagram** | `sequence` | Actor and object lifelines, numbered sync calls, dashed returns, self-messages, `alt` / `opt` / `loop` / `par` combined fragments with guarded operands |

---

## Installation

### Prerequisites

- **Python 3.10+**
- **Visual Paradigm** (14.x, 15.x, 16.x, 17.x, or 18.x+, any edition) — optional if using offline XMI export only

### 1. Clone and install Python dependencies

```bash
git clone https://github.com/Larom4ik/mcp-visual-paradigm.git
cd mcp-visual-paradigm
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Install the Visual Paradigm plugin

Run the installer script from the repository root:

```cmd
install_plugin.bat
```

The script automatically locates your Visual Paradigm installation, compiles the plugin to universal Java 8 bytecode (or deploys the prebuilt JAR if no JDK is found), and copies it to `%APPDATA%\VisualParadigm\plugins\com.mcp.visualparadigm\`.

> [!IMPORTANT]
> Restart Visual Paradigm after running `install_plugin.bat`. Open the **MCP** toolbar tab and click **Connect** to start the local bridge on `127.0.0.1:19842`.

<details>
<summary>Manual build or custom Visual Paradigm path</summary>

```powershell
# Auto-detect VP and deploy
powershell -ExecutionPolicy Bypass -File plugin\build.ps1 -Deploy

# Specify a custom Visual Paradigm installation directory
powershell -ExecutionPolicy Bypass -File plugin\build.ps1 -VpDir "C:\Program Files\Visual Paradigm 16.2" -Deploy

# Deploy prebuilt JAR without compiling (no JDK required)
powershell -ExecutionPolicy Bypass -File plugin\build.ps1 -DeployOnly
```

</details>

---

## MCP Client Configuration

Add the server to your MCP client and replace `C:\\path\\to\\mcp-visual-paradigm` (or `/path/to/mcp-visual-paradigm` on macOS/Linux) with the directory where you cloned this repository.

<details open>
<summary><strong>Cursor</strong> (<code>.cursor/mcp.json</code> or global MCP settings)</summary>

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

<details>
<summary><strong>Claude Desktop</strong> (<code>%APPDATA%\Claude\claude_desktop_config.json</code>)</summary>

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

<details>
<summary><strong>Antigravity IDE / Windsurf / VS Code</strong></summary>

Add the same `visual-paradigm` block inside your client's MCP configuration file (`.agents/mcp_config.json`, `mcp_config.json`, or `.vscode/mcp.json`):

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

## Tools Reference

| Tool | Description |
| :--- | :--- |
| `read_requirements(filepath)` | Reads `.docx`, `.md`, `.txt`, or `.json` specification documents into clean Markdown. |
| `build_diagram(diagram_type, spec, mode, diagram_name, layout, connector_style, export_path)` | Builds a complete diagram (`class`, `erd`, `use_case`, `state`, `activity`, `deployment`, `component`, `sequence`, or `batch`) in one call and renders natively in VP when connected. |
| `patch_diagram(ops, sync, layout, connector_style)` | Applies incremental edits (`add_attribute`, `add_method`, `add_column`, `add_relation`, `add_note`, `set_doc`, `remove`, `clear`) in a single call. |
| `layout_diagram(diagram_name, layout, connector_style)` | Re-runs Visual Paradigm native layout (`auto`, `hierarchical`, `orthogonal`, `tree`, `organic`, `route_only`) and connector routing (`rectilinear`, `round_rectilinear`, `oblique`, `curved`). |
| `inspect_project(source, diagram_name)` | Returns a compact summary of the in-memory model and/or diagrams currently open in Visual Paradigm. |
| `export_diagram(format, diagram_name, filepath, layout, connector_style)` | Syncs to Visual Paradigm (`live`), writes standalone OMG XMI 2.1 (`xmi`), or exports a rendered diagram image (`png`). |
| `get_blueprint(diagram_type, domain)` | Returns a canonical reference specification for any supported diagram type. |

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

- **Live Sync not reachable**: Verify Visual Paradigm is running and **MCP -> Connect** is active. You can test the bridge directly via `http://127.0.0.1:19842/health`.
- **Plugin updates not taking effect**: Visual Paradigm caches plugin JARs in memory while running. Always restart Visual Paradigm after running `install_plugin.bat` or `plugin\build.ps1 -Deploy`.
- **Offline mode (no plugin)**: If port `19842` is unreachable, `build_diagram` and `export_diagram(format="xmi")` automatically write a standalone `.xmi` file that you can import via **Project -> Import -> XMI...** in Visual Paradigm.

---

## License

Released under the [MIT License](LICENSE).
