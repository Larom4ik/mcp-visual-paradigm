package com.mcp.visualparadigm.actions;

import com.mcp.visualparadigm.MCPPlugin;
import com.mcp.visualparadigm.MCPSyncServer;
import com.vp.plugin.ApplicationManager;
import com.vp.plugin.ViewManager;
import com.vp.plugin.action.VPAction;
import com.vp.plugin.action.VPActionController;

import javax.swing.Icon;

public class ToggleVisionActionController implements VPActionController {

    @Override
    public void performAction(VPAction action) {
        MCPPlugin.registerVisionAction(action);
        boolean enabled = MCPSyncServer.getInstance().toggleVisionEnabled();
        if (action != null) {
            action.setSelected(enabled);
            action.setLabel(labelFor(enabled));
            Icon ico = MCPPlugin.getVisionIcon(enabled);
            if (ico != null) action.setIcon(ico);
            action.setTooltip(tooltipFor(enabled));
        }
        MCPPlugin.syncButtonStates();

        ViewManager vm = ApplicationManager.instance().getViewManager();
        if (vm != null) {
            vm.showMessage(enabled
                    ? "MCP: AI Vision ON (diagrams exported as PNG for AI inspection)"
                    : "MCP: AI Vision OFF (text-only mode, zero image tokens)");
        }
    }

    @Override
    public void update(VPAction action) {
        if (action == null) return;
        MCPPlugin.registerVisionAction(action);
        boolean enabled = MCPSyncServer.getInstance().isVisionEnabled();
        action.setEnabled(true);
        action.setSelected(enabled);
        action.setLabel(labelFor(enabled));
        action.setTooltip(tooltipFor(enabled));
        Icon ico = MCPPlugin.getVisionIcon(enabled);
        if (ico != null) {
            action.setIcon(ico);
        }
    }

    public static String labelFor(boolean enabled) {
        return enabled ? "Vision: ON" : "Vision: OFF";
    }

    private static String tooltipFor(boolean enabled) {
        return enabled
                ? "AI Vision: ON — click to disable PNG image feedback to AI"
                : "AI Vision: OFF — click to let AI visually inspect rendered diagrams as PNG";
    }
}
