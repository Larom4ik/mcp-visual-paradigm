package com.mcp.visualparadigm.actions;

import com.mcp.visualparadigm.MCPPlugin;
import com.mcp.visualparadigm.MCPSyncServer;
import com.vp.plugin.ApplicationManager;
import com.vp.plugin.ViewManager;
import com.vp.plugin.action.VPAction;
import com.vp.plugin.action.VPActionController;

import javax.swing.Icon;

/**
 * Action controller to stop (disconnect) the MCP Live Sync background server.
 * Disabled and greyed out whenever the server is already stopped.
 */
public class StopServerActionController implements VPActionController {

    @Override
    public void performAction(VPAction action) {
        MCPPlugin.registerStopAction(action);
        MCPSyncServer server = MCPSyncServer.getInstance();
        if (!server.isRunning()) {
            MCPPlugin.syncButtonStates();
            return;
        }

        server.stop();
        if (action != null) {
            action.setEnabled(false);
            Icon ico = MCPPlugin.getDisconnectIcon(false);
            if (ico != null) action.setIcon(ico);
        }
        MCPPlugin.syncButtonStates();

        ViewManager viewManager = ApplicationManager.instance().getViewManager();
        if (viewManager != null) {
            viewManager.showMessage("MCP: Live Sync DISCONNECTED. Server stopped.");
        }
    }

    @Override
    public void update(VPAction action) {
        if (action == null) {
            return;
        }
        MCPPlugin.registerStopAction(action);
        boolean canDisconnect = MCPSyncServer.getInstance().isRunning();
        action.setEnabled(canDisconnect);
        action.setLabel("Disconnect");
        action.setTooltip(canDisconnect
                ? "Stop Live Sync background server"
                : "Live Sync is already disconnected");
        Icon ico = MCPPlugin.getDisconnectIcon(canDisconnect);
        if (ico != null) {
            action.setIcon(ico);
        }
    }
}
