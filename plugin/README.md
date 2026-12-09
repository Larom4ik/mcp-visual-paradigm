# MCP Visual Paradigm Java Plugin

Universal native Java plugin for **Visual Paradigm 14.x / 15.x / 16.x / 17.x / 18.x+** (CE, SE, PE, EE), compiled to Java 8 bytecode for compatibility with all bundled JREs (Java 8, 11, 17, 21).

## Capabilities

1. **Native OpenAPI Rendering (`POST /render`) — No XMI Required**:
   - Directly creates UML and ERD models (`IClass`, `IPackage`, `IDBTable`, `IDBColumn`, `IDBForeignKey`, `IActor`, `IUseCase`, `ISystem`, `IState2`, `IActivityAction`, `IActivitySwimlane2`, `INode`, `IArtifact`, `INOTE`) via Visual Paradigm's official `IModelElementFactory` and `DiagramManager`.
   - Automatically calls `fitSize()` and resets captions so text is never clipped or overlapping.
   - Runs Visual Paradigm's built-in layout algorithms (`Hierarchical`, `Orthogonal`, `DirectedTree`, `SmartOrganic`), **Orthogonal Edge Router** (`setLocalCrossingMinimization(true)`), and **Label Layout** for clean right-angle connectors with arc line jumps.
   - Replaces existing diagrams of the same name cleanly instead of creating duplicates.

2. **On-Demand Layout & Live Project Inspection**:
   - `POST /layout` — re-runs Visual Paradigm's layout & orthogonal connector routing on any open diagram.
   - `GET /project` — returns a compact JSON inventory of diagrams and shapes in the open `.vpp` project.
   - `POST /export_image` — exports any diagram to PNG on demand.
   - `POST /import` — backwards-compatible XMI 2.1 import with optional post-import orthogonal connector routing.
   - `GET /health` — status, protocol version (`2.0`), Java runtime, and active project info.

3. **Menu & Ribbon Controls (`MCP` menu / `Plugins` toolbar)**:
   - **Connect** / **Disconnect** — start or stop the local HTTP bridge on `127.0.0.1:19842`.
   - **Import XMI** — one-click manual `.xmi` / `.xml` file import dialog.

## Installation

Run `install_plugin.bat` from the repository root, or run the PowerShell script directly:

```powershell
powershell -ExecutionPolicy Bypass -File plugin/build.ps1
```

`build.ps1` automatically:
1. Detects any installed Visual Paradigm version via `%APPDATA%\VisualParadigm\.vpsuite_installation.xml`, `Program Files`, and `Program Files (x86)` (or accepts `-VpDir "C:\Path\To\Visual Paradigm"`).
2. Compiles Java sources to universal **Java 8 bytecode** (`--release 8` / `-source 8 -target 8`).
3. Falls back to deploying the prebuilt universal `plugin/lib/mcp-plugin.jar` if no JDK is installed (`-DeployOnly`).
4. Deploys the plugin to `%APPDATA%\VisualParadigm\plugins\com.mcp.visualparadigm\`.

Restart Visual Paradigm to activate the plugin.
