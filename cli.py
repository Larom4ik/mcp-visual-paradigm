"""CLI entrypoint for `mcp-visual-paradigm` (supports `uvx` zero-clone setup).

Usage:
    mcp-visual-paradigm                  Start the MCP server over stdio (default)
    mcp-visual-paradigm install-plugin   Install the universal Java 8 plugin into Visual Paradigm
    mcp-visual-paradigm uninstall-plugin Remove the plugin from Visual Paradigm
    mcp-visual-paradigm status           Check plugin installation and Live Sync bridge status
    mcp-visual-paradigm --version        Print package version
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import sys
from pathlib import Path

__version__ = "2.1.0"
PLUGIN_ID = "com.mcp.visualparadigm"


def _vp_plugins_root() -> Path:
    system = platform.system().lower()
    if system == "windows":
        appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(appdata) / "VisualParadigm" / "plugins"
    if system == "darwin":
        return Path.home() / "Library" / "Application Support" / "VisualParadigm" / "plugins"
    return Path.home() / ".config" / "VisualParadigm" / "plugins"


def _find_plugin_source() -> Path | None:
    here = Path(__file__).resolve().parent
    candidates = [
        here / "plugin",
        here / "mcp_visual_paradigm_plugin",
        Path(sys.prefix) / "share" / "mcp-visual-paradigm" / "plugin",
    ]
    for cand in candidates:
        if (cand / "plugin.xml").exists() and (cand / "lib" / "mcp-plugin.jar").exists():
            return cand
    return None


def install_plugin(target_dir: str | None = None) -> int:
    src = _find_plugin_source()
    if src is None:
        print(
            "ERROR: Could not locate bundled plugin files (plugin.xml / lib/mcp-plugin.jar).\n"
            "If running from a source checkout, run `plugin\\build.ps1 -Deploy` first.",
            file=sys.stderr,
        )
        return 1

    dest = Path(target_dir) if target_dir else (_vp_plugins_root() / PLUGIN_ID)
    (dest / "lib").mkdir(parents=True, exist_ok=True)
    (dest / "icons").mkdir(parents=True, exist_ok=True)

    shutil.copy2(src / "plugin.xml", dest / "plugin.xml")
    shutil.copy2(src / "lib" / "mcp-plugin.jar", dest / "lib" / "mcp-plugin.jar")

    icons_src = src / "icons"
    copied_icons = 0
    if icons_src.exists():
        for icon in icons_src.glob("*.png"):
            shutil.copy2(icon, dest / "icons" / icon.name)
            copied_icons += 1

    print(f"Installed Universal Visual Paradigm Plugin v{__version__}")
    print(f"  Target: {dest}")
    print(f"  Files : plugin.xml, lib/mcp-plugin.jar, {copied_icons} icon(s)")
    print("  Next  : Restart Visual Paradigm -> open the MCP toolbar tab -> click Connect.")
    return 0


def uninstall_plugin(target_dir: str | None = None) -> int:
    dest = Path(target_dir).resolve() if target_dir else (_vp_plugins_root() / PLUGIN_ID)
    if not dest.exists():
        print(f"Plugin is not installed at {dest}.")
        return 0
    if not (dest / "plugin.xml").exists():
        print(
            f"ERROR: Refusing to remove '{dest}' because plugin.xml was not found inside it.",
            file=sys.stderr,
        )
        return 1
    shutil.rmtree(dest)
    print(f"Removed Visual Paradigm plugin from {dest}. Restart Visual Paradigm to apply.")
    return 0


def check_status() -> int:
    from exporters.native_payload import check_vp_bridge, get_vp_bridge_url

    dest = _vp_plugins_root() / PLUGIN_ID
    jar_ok = (dest / "lib" / "mcp-plugin.jar").exists()
    print(f"mcp-visual-paradigm v{__version__}")
    print(f"  Plugin installed : {'YES' if jar_ok else 'NO'} ({dest})")

    bridge_url = get_vp_bridge_url()
    bridge = check_vp_bridge()
    if bridge:
        print(
            f"  VP Live Sync     : CONNECTED ({bridge_url} | "
            f"project='{bridge.get('project', '')}', diagrams={bridge.get('diagram_count', 0)}, "
            f"java={bridge.get('java', '')})"
        )
    else:
        print(f"  VP Live Sync     : OFFLINE (start Visual Paradigm and click MCP -> Connect on {bridge_url}; offline XMI mode still works)")
    return 0


def cli_main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if not args:
        from main import main as run_mcp_server
        run_mcp_server()
        return

    parser = argparse.ArgumentParser(
        prog="mcp-visual-paradigm",
        description="MCP server and universal Java plugin installer for Visual Paradigm (14.x-18.x+).",
    )
    parser.add_argument("--version", action="version", version=f"mcp-visual-paradigm {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_inst = sub.add_parser("install-plugin", help="Install the universal VP plugin (no JDK required)")
    p_inst.add_argument("--dir", dest="target_dir", default=None, help="Custom plugin target directory")

    p_uninst = sub.add_parser("uninstall-plugin", help="Remove the installed VP plugin")
    p_uninst.add_argument("--dir", dest="target_dir", default=None, help="Custom plugin target directory")

    sub.add_parser("status", help="Check plugin installation and Live Sync bridge status")
    sub.add_parser("serve", help="Run the MCP stdio server explicitly")

    parsed = parser.parse_args(args)
    if parsed.command == "install-plugin":
        sys.exit(install_plugin(parsed.target_dir))
    elif parsed.command == "uninstall-plugin":
        sys.exit(uninstall_plugin(parsed.target_dir))
    elif parsed.command == "status":
        sys.exit(check_status())
    else:
        from main import main as run_mcp_server
        run_mcp_server()


if __name__ == "__main__":
    cli_main()
