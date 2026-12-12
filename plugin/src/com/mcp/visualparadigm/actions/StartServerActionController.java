package com.mcp.visualparadigm.actions;

import com.mcp.visualparadigm.MCPPlugin;
import com.mcp.visualparadigm.MCPSyncServer;
import com.vp.plugin.ApplicationManager;
import com.vp.plugin.ViewManager;
import com.vp.plugin.action.VPAction;
import com.vp.plugin.action.VPActionController;

import javax.swing.Icon;
import java.awt.Component;

/**
 * Action controller to start (connect) the MCP Live Sync background server.
 * Disabled and greyed out whenever the server is already running.
 */
public class StartServerActionController implements VPActionController {

    @Override
    public void performAction(VPAction action) {
        MCPPlugin.registerStartAction(action);
        MCPSyncServer server = MCPSyncServer.getInstance();
        if (server.isRunning()) {
            MCPPlugin.syncButtonStates();
            return;
        }

        ViewManager viewManager = ApplicationManager.instance().getViewManager();
        Component parent = (viewManager != null) ? viewManager.getRootFrame() : null;

        try {
            server.start(MCPSyncServer.resolvePort());
            if (action != null) {
                action.setEnabled(false);
                Icon ico = MCPPlugin.getConnectIcon(false);
                if (ico != null) action.setIcon(ico);
            }
            MCPPlugin.syncButtonStates();
            if (viewManager != null) {
                viewManager.showMessage("MCP: Live Sync CONNECTED on http://127.0.0.1:" + server.getPort());
            }
        } catch (Exception e) {
            MCPPlugin.syncButtonStates();
            if (viewManager != null) {
                viewManager.showMessageDialog(
                        parent,
                        "Failed to start Live Sync Server: " + e.getMessage(),
                        "MCP Server Error",
                        0
                );
            }
        }
    }

    @Override
    public void update(VPAction action) {
        if (action == null) {
            return;
        }
        MCPPlugin.registerStartAction(action);
        boolean canConnect = !MCPSyncServer.getInstance().isRunning();
        action.setEnabled(canConnect);
        action.setLabel("Connect");
        int port = MCPSyncServer.resolvePort();
        action.setTooltip(canConnect
                ? "Start Live Sync server on 127.0.0.1:" + port
                : "Live Sync is already connected (127.0.0.1:" + port + ")");
        Icon ico = MCPPlugin.getConnectIcon(canConnect);
        if (ico != null) {
            action.setIcon(ico);
        }
    }
}
