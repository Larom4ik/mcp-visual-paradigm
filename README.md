<div align="center">

<p>
  <strong>EN English</strong> &middot; <a href="https://github.com/Larom4ik/mcp-visual-paradigm/blob/main/README.ru.md">RU Русский</a>
</p>

<img src="https://raw.githubusercontent.com/Larom4ik/mcp-visual-paradigm/main/assets/banner.png" alt="MCP Visual Paradigm" width="880">

<p>
  <a href="https://pypi.org/project/mcp-visual-paradigm/"><img src="https://img.shields.io/pypi/v/mcp-visual-paradigm?style=flat-square&color=2563eb" alt="PyPI"></a>
  <a href="https://github.com/Larom4ik/mcp-visual-paradigm/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Larom4ik/mcp-visual-paradigm/ci.yml?style=flat-square&label=CI" alt="CI"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+"></a>
  <a href="https://modelcontextprotocol.io/"><img src="https://img.shields.io/badge/MCP-stdio-412991?style=flat-square" alt="MCP"></a>
  <a href="https://www.visual-paradigm.com/"><img src="https://img.shields.io/badge/Visual%20Paradigm-14.x--18.x%2B-00599C?style=flat-square" alt="Visual Paradigm 14-18+"></a>
  <a href="https://github.com/Larom4ik/mcp-visual-paradigm/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-2ea44f?style=flat-square" alt="MIT License"></a>
</p>

<p>
  <a href="#features">Features</a> &middot;
  <a href="#installation">Installation</a> &middot;
  <a href="#client-setup">Client Setup</a> &middot;
  <a href="#example-prompts">Examples</a> &middot;
  <a href="#how-it-works">How It Works</a> &middot;
  <a href="#reference">Tools &amp; CLI</a> &middot;
  <a href="#troubleshooting">Troubleshooting</a>
</p>

</div>

---

**MCP Visual Paradigm** connects Visual Paradigm to AI assistants (Claude Desktop, Cursor, VS Code, Windsurf, Antigravity) over the Model Context Protocol. Instead of manually dragging boxes or fixing broken XML imports, you can describe a system, point the assistant at a specification document or codebase, and have native diagrams built directly inside Visual Paradigm.

<div align="center">
  <img src="https://raw.githubusercontent.com/Larom4ik/mcp-visual-paradigm/main/assets/demo.gif" alt="MCP Visual Paradigm live demo" width="880">
</div>

---

## Features

- **Direct rendering inside Visual Paradigm (Live Sync)**: Sends structured JSON over localhost (`127.0.0.1:19842`, configurable via `VP_MCP_PORT`) to a lightweight Java 8 plugin (~120 KB JAR) that creates native Visual Paradigm models and shapes via the VP OpenAPI — using VP's own `fitSize()`, orthogonal edge router, hierarchical/orthogonal auto-layout, and label placement.
- **Works on Visual Paradigm 14.x through 18.x+**: Compiled to Java 8 bytecode with no heavy frameworks or version-locked APIs. Tested on VP 16.2 and compatible across VP 14–18+.
- **Full System Design suite (16 native diagram types + universal OpenAPI engine)**: All **14 official UML 2.5 diagrams**, **100% Conceptual/Logical/Physical ERD** (composite PKs, views, indexes, triggers, stored procedures, sequences, `ON DELETE`/`ON UPDATE`), **Data Flow Diagrams (DFD)**, plus live access to all **1,318** Visual Paradigm model types and **93** diagram types via `vp_catalog` and `raw_elements`.
- **1-to-1 Visual Paradigm styling & instant live patching**: Supports native fill colors, vertical/horizontal gradients, borders, dashes, fonts, stereotypes, typed Tagged Values, compartment display modes, and in-place `POST /patch` edits directly on open diagrams without redrawing.
- **Optional AI Vision toggle**: A dedicated **Vision: OFF / ON** button in Visual Paradigm's `MCP` toolbar lets you control visual feedback with one click. Off by default (zero image tokens); when enabled, the server exports the diagram via VP's native image renderer (not a screen capture) and attaches a compact PNG preview directly to MCP responses so multimodal models can inspect layouts visually.
- **Manual layout preservation & Undo**: Updating an existing diagram preserves your manual shape coordinates and connector waypoints by default (`preserve_layout=true`), and the server keeps 10 in-memory snapshots so any edit can be reverted via `patch_diagram(ops=[{"op": "undo"}])`.
- **Small context footprint**: Uses only **10** annotated tools (`ToolAnnotations` + full parameter schemas), on-demand MCP Resources (`vp://dsl-guide`, `vp://styling-guide`), and a compact 1-line DSL (72–87% fewer tokens than verbose JSON with manual coordinates).
- **Local codebase scanner**: Parses Python, C# (.NET / EF Core), TypeScript/JavaScript, Prisma schemas, and SQL DDL locally and sends the result straight to Visual Paradigm without pasting source files into the LLM chat.
- **Two-way inspection**: Reads open Visual Paradigm diagrams back into the chat — including table columns, SQL types, PK/FK/Unique constraints, class attributes, methods, and connectors — so you can edit existing manual diagrams or generate SQL migrations and models from them.
- **Project graph, work log, and style memory**: Stores a temporal entity graph, done/pending task checklist, saved decisions/corrections, and manual VP edit drift detection in `.vp-mcp/architecture_graph.json`, while remembering your formatting habits in `~/.vp-mcp/style_profile.json`.
- **Offline XMI 2.1 fallback**: If Visual Paradigm is closed or the plugin is not installed, diagrams are saved as standalone `.xmi` files that you can import via `Project -> Import -> XMI...`.

---

## Supported Diagrams

| Diagram | `diagram_type` | Supported Elements |
| :--- | :--- | :--- |
| Class Diagram | `class` | Nested packages, `Class`, `Interface`, `Enumeration` (literals), `DataType`, `PrimitiveType`, `Signal`, `AssociationClass`, templates `<T>`, static/readonly/derived modifiers, all UML relations + `<<import>>`/`<<merge>>` |
| ER Diagram | `erd` | Conceptual / Logical / Physical `DBTable`, composite PKs, `DEFAULT`/`CHECK`/`IDENTITY`, `DBIndex`, `DBTrigger`, `DBView`, `Stored Procedures`, `DBSequence`, identifying/non-identifying FK, `ON DELETE`/`ON UPDATE` |
| Use Case Diagram | `use_case` | Actors, System Boundary, use cases, Association, `<<Include>>`, `<<Extend>>` with named extension points, Generalization |
| State Machine | `state` | All 14 UML 2.5 vertex types: Initial, State (`entry`/`do`/`exit`), Composite/Region, Choice, Junction, Fork, Join, Shallow/Deep History (`H`/`H*`), Entry/Exit Points, Submachine, Terminate, Final, `trigger [guard] / effect` |
| Activity Diagram | `activity` | Swimlanes (`ActivityPartition`), Initial, Action, CallBehavior, SendSignal, AcceptEvent, Timer, Decision, Merge, Fork, Join, ObjectNode, DataStore, CentralBuffer, Final, FlowFinal |
| Deployment Diagram | `deployment` | Tiered `Node`, `<<device>>`, `<<executionEnvironment>>`, `DeploymentSpecification`, deployed `<<artifact>>` and `Component`, protocol-labeled communication paths |
| Component Diagram | `component` | Nested packages, components, artifacts, stereotypes, ports, native Ball & Socket interfaces, Realization, Usage (`<<use>>`), Dependency, Association |
| Sequence Diagram | `sequence` | Actor/object lifelines, Sync/Async/Return/Self/Create/Destroy messages, all 12 `CombinedFragment` operators (`alt`, `opt`, `loop`, `par`, `break`, `critical`, `neg`, `assert`, `strict`, `seq`, `ignore`, `consider`) |
| Object Diagram | `object` | `InstanceSpecification` (`obj : Class`), `Slot` values, `Link` |
| Package Diagram | `package` | Nested `Package`, `Model`, `Subsystem`, `<<import>>`, `<<merge>>`, `<<access>>`, `Containment`, `Dependency` |
| Composite Structure | `composite_structure` | `StructuredClass`, `Part` (with multiplicity), `Port`, `Collaboration`, `CollaborationUse`, `Connector` |
| Communication Diagram | `communication` | Lifelines, actors, links with numbered messages (`1:`, `1.1:`, `2:`) |
| Interaction Overview | `interaction_overview` | Initial, Final, Decision, Merge, Fork, Join, `InteractionUse` (`ref`), `ControlFlow` |
| Timing Diagram | `timing` | `TimingFrame`, `StateLifeline` / `ValueLifeline`, `TimeUnit`, `StateCondition`, `TimeMessage` |
| Profile Diagram | `profile` | `Profile`, `Stereotype` (with attributes), `<<metaclass>>`, `<<extend>>`, `Generalization` |
| Data Flow Diagram | `dfd` | Yourdon / Gane & Sarson `DFExternalEntity`, numbered `DFProcess` (with location), `DFDataStore`, unidirectional & bidirectional `DFDataFlow` |

---

## Installation

### Prerequisites

- **Python 3.10 or newer** (and [`uv`](https://docs.astral.sh/uv/) if you want to run via `uvx` without cloning the repository)
- **Visual Paradigm** (14.x, 15.x, 16.x, 17.x, or 18.x+, any edition) — optional if you only need offline XMI export

### 1. Install the Visual Paradigm plugin

#### Option A: One-command install via `uvx` (recommended)

No git clone and no JDK required — the prebuilt Java 8 plugin JAR is bundled inside the PyPI package:

```bash
uvx mcp-visual-paradigm install-plugin
```

This copies the plugin into Visual Paradigm's user plugins directory:
- Windows: `%APPDATA%\VisualParadigm\plugins\com.mcp.visualparadigm`
- macOS: `~/Library/Application Support/VisualParadigm/plugins/com.mcp.visualparadigm`
- Linux: `~/.config/VisualParadigm/plugins/com.mcp.visualparadigm`

#### Option B: Install from source

<details>
<summary>Clone the repository and install or rebuild the plugin locally</summary>

```bash
git clone https://github.com/Larom4ik/mcp-visual-paradigm.git
cd mcp-visual-paradigm
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Install the bundled plugin via CLI (Windows / macOS / Linux):

```bash
python cli.py install-plugin
```

Or compile from Java sources on Windows (auto-detects any installed VP version and JDK):

```cmd
install_plugin.bat
```

</details>

### 2. Enable Live Sync in Visual Paradigm

1. Restart Visual Paradigm after installing the plugin.
2. Open the **MCP** tab in the Visual Paradigm toolbar.
3. Click **Connect**. The `Connect` button disables once active and the local bridge starts listening on `http://127.0.0.1:19842`.
4. *(Optional)* Click **Vision: OFF** to switch it to **Vision: ON** (blue eye icon with a green checkmark) whenever you want the assistant to visually inspect rendered diagrams as PNG images.

You can check that everything is wired properly from your terminal:

```bash
uvx mcp-visual-paradigm status
```

---

## Client Setup

Add the `visual-paradigm` entry to your MCP client's config file and restart the client.

### Claude Desktop

Edit `%APPDATA%\Claude\claude_desktop_config.json` (Windows) or `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS):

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

### Cursor

Edit `.cursor/mcp.json` in your workspace (or Cursor Settings -> MCP -> Add new global MCP server):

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

### VS Code / Windsurf / Antigravity IDE

Add the same server block to `.vscode/mcp.json`, `mcp_config.json`, or `.agents/mcp_config.json`:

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
<summary>Running from a local git clone instead of <code>uvx</code></summary>

Replace `C:\\path\\to\\mcp-visual-paradigm` (or `/path/to/mcp-visual-paradigm` on macOS/Linux) with your clone path:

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

## Example Prompts

Once connected, you can ask your assistant things like:

- *"Read `spec.docx` and build a PostgreSQL ER diagram and a Use Case diagram in Visual Paradigm."*
- *"Scan `./src` and generate a Class diagram and a Component diagram without reading all the files manually."*
- *"Look at the open ER diagram in Visual Paradigm, learn my naming and formatting style, and save it for future diagrams."*
- *"Read the currently open ER diagram in Visual Paradigm and generate PostgreSQL `CREATE TABLE` migrations and Pydantic models."*
- *"Add a `notifications` table linked 1:N to `users` and re-route the connectors cleanly."*
- *"What diagrams and components would be affected if I change the `Order` entity?"*

---

## How It Works

### Two components

1. **Python MCP Server (`main.py` / `cli.py`)**: Talks to your AI client over MCP `stdio`, parses compact 1-line diagram specs, runs layout/linting checks, scans local repositories, and manages local project memory.
2. **Visual Paradigm Java Plugin (`plugin/`)**: Runs a lightweight local HTTP server on `127.0.0.1:19842` inside Visual Paradigm's JVM. It exposes `/health`, `/project`, `/render`, `/layout`, `/import`, and `/export_image`.

### Automatic geometry check & AI Vision

Every time a diagram is rendered or laid out in Visual Paradigm, the plugin runs a fast structural geometry pass and returns `overlaps`, `out_of_parent`, and canvas dimensions alongside the render response. This catches layout issues immediately with zero image tokens.

If you also want visual inspection, click **Vision: OFF** in Visual Paradigm's `MCP` toolbar to toggle **Vision: ON**. When enabled, rendered diagrams are exported cleanly through VP's native `exportDiagramAsImage` API (working even when Visual Paradigm is minimized or behind other windows), resized to at most `1024px` wide, and returned directly as MCP `ImageContent`.

### Project graph and style memory

Both memory files stay local on disk as plain human-readable JSON (and `.vp-mcp/` is gitignored by default):

- `.vp-mcp/architecture_graph.json` — tracks entities across all 8 diagram types, temporal edge history (`valid_from` / `valid_until`), cross-diagram links, done/pending tasks, saved decisions/corrections, and manual VP edit drift.
- `~/.vp-mcp/style_profile.json` — stores your preferred language, SQL dialect, connector style, package layout, detail level, and custom rules across projects. You can set rules manually or infer them from an open diagram via `project_memory(action="learn_style")`.

### Diagram showcase

Native exports from Visual Paradigm 16.2 (zero manual post-editing):

<div align="center">
  <img src="https://raw.githubusercontent.com/Larom4ik/mcp-visual-paradigm/main/assets/showcase.png" alt="Visual Paradigm diagram examples" width="880">
</div>

---

## Reference

### CLI Commands

```bash
uvx mcp-visual-paradigm                  # Start the MCP stdio server (default)
uvx mcp-visual-paradigm install-plugin   # Install the universal VP plugin
uvx mcp-visual-paradigm uninstall-plugin # Remove the VP plugin
uvx mcp-visual-paradigm status           # Check plugin install & Live Sync bridge
uvx mcp-visual-paradigm --version        # Print version
```

### MCP Tools

| Tool | Purpose |
| :--- | :--- |
| `build_diagram` | Build any of the 8 diagram types (or `batch`) in one call and render natively in VP (preserving manual layout when `preserve_layout=true`, or saving XMI if offline). |
| `patch_diagram` | Apply batch edits (`add_attribute`, `add_method`, `add_column`, `add_relation`, `add_note`, `set_doc`, `remove`, `clear`, `undo`). |
| `scan_codebase` | Parse local Python, C#, TypeScript, Prisma, or SQL files into `class`, `erd`, or `component` diagrams. |
| `project_memory` | Query or update the project graph (`summary`, `query`, `impact`, `remember`, `tasks`, `timeline`, `sync_vp`, `clear`) and style profile (`set_style`, `learn_style`). |
| `inspect_project` | Inspect the in-memory model and/or live open VP diagrams (`detailed=True` includes columns, types, attributes, methods, connectors, and geometry audit). |
| `layout_diagram` | Re-run VP layout (`auto`, `hierarchical`, `orthogonal`, `tree`, `organic`, `route_only`) and connector styling (`rectilinear`, `straight`, `curved`). |
| `export_diagram` | Push to VP (`live`), export standalone OMG XMI 2.1 (`xmi`), or export a diagram image (`png`, with optional `return_image` or VP's AI Vision toggle). |
| `read_requirements` | Read `.docx`, `.md`, `.txt`, or `.json` spec files as Markdown. |
| `get_blueprint` | Return a reference spec for a diagram type. |

### MCP Resources & Prompts

- **Resources**: `vp://dsl-guide` (compact syntax reference), `vp://style-profile` (saved conventions), `vp://architecture-graph` (project entity graph), `vp://work-log` (done/pending tasks and recent timeline).
- **Prompts**: `spec_to_architecture`, `code_to_diagrams`, `vp_to_code`, `audit_diagram`.

<details>
<summary>Compact 1-Line DSL Examples</summary>

**ER Diagram**
```json
{
  "entities": [
    {
      "name": "users",
      "columns": ["id: int4 PK", "email: varchar(255) NOT NULL UNIQUE", "created_at: timestamp NOT NULL"]
    },
    {
      "name": "orders",
      "columns": ["id: int4 PK", "user_id: int4 FK NOT NULL", "total: numeric(15, 2) NOT NULL"]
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

**Component Diagram (with Ball & Socket interfaces)**
```json
{
  "components": [
    "WebClient [package]",
    "api @WebClient",
    "REST API [interface]",
    "Backend [package]",
    "Controllers @Backend"
  ],
  "relations": [
    "api ..> REST API <<use>>",
    "Controllers ..> REST API"
  ]
}
```

</details>

---

## Troubleshooting

- **Plugin does not appear in Visual Paradigm**: Make sure you restarted Visual Paradigm completely after running `install-plugin`. Check that `plugin.xml` and `lib/mcp-plugin.jar` exist in `%APPDATA%\VisualParadigm\plugins\com.mcp.visualparadigm` (Windows) or your OS equivalent.
- **Bridge offline / connection refused on `127.0.0.1:19842`**: Open the **MCP** tab in Visual Paradigm and click **Connect**. You can verify directly in a browser by opening `http://127.0.0.1:19842/health`. If port `19842` is already in use, set `VP_MCP_PORT` in your environment for both Visual Paradigm and your MCP client.
- **Changes after updating the plugin don't show up**: Visual Paradigm keeps plugin JARs loaded in its JVM until exit. Always restart Visual Paradigm after updating or rebuilding the plugin.
- **New arrows I draw manually are right-angled**: Generated diagrams set `Rectilinear` as the diagram-level connector style in Visual Paradigm (other diagrams are unaffected). Right-click the diagram background -> `Connectors -> Style -> Oblique` to switch back at any time.
- **Using without Visual Paradigm running**: Leave VP closed — `build_diagram` automatically falls back to exporting a standalone `.xmi` file that you can import later via `Project -> Import -> XMI...`.

---

## License

MIT — see [LICENSE](LICENSE).

<!-- mcp-name: io.github.Larom4ik/mcp-visual-paradigm -->
