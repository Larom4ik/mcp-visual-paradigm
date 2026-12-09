package com.mcp.visualparadigm;

import com.vp.plugin.ActionManager;
import com.vp.plugin.ApplicationManager;
import com.vp.plugin.VPPlugin;
import com.vp.plugin.VPPluginInfo;
import com.vp.plugin.action.VPAction;

import javax.swing.Icon;
import javax.swing.ImageIcon;
import javax.swing.SwingUtilities;
import javax.swing.Timer;
import java.awt.event.ActionEvent;
import java.awt.event.ActionListener;
import java.io.File;

/**
 * Main plugin lifecycle entry point and shared UI state controller for Visual Paradigm.
 */
public class MCPPlugin implements VPPlugin {

    public static final String ACTION_START_SERVER = "com.mcp.visualparadigm.actions.StartServerAction";
    public static final String ACTION_STOP_SERVER  = "com.mcp.visualparadigm.actions.StopServerAction";

    private static VPPluginInfo pluginInfo;
    private static Icon iconConnectActive;
    private static Icon iconConnectDisabled;
    private static Icon iconDisconnectActive;
    private static Icon iconDisconnectDisabled;

    public static VPPluginInfo getPluginInfo() {
        return pluginInfo;
    }

    public static Icon getConnectIcon(boolean enabled) {
        ensureIconsLoaded();
        return enabled ? iconConnectActive : iconConnectDisabled;
    }

    public static Icon getDisconnectIcon(boolean enabled) {
        ensureIconsLoaded();
        return enabled ? iconDisconnectActive : iconDisconnectDisabled;
    }

    private static synchronized void ensureIconsLoaded() {
        if (iconConnectActive != null && iconConnectDisabled != null
                && iconDisconnectActive != null && iconDisconnectDisabled != null) {
            return;
        }
        File baseDir = (pluginInfo != null) ? pluginInfo.getPluginDir() : null;
        iconConnectActive      = loadIcon(baseDir, "icons/connect.png");
        iconConnectDisabled    = loadIcon(baseDir, "icons/connect_disabled.png");
        iconDisconnectActive   = loadIcon(baseDir, "icons/disconnect.png");
        iconDisconnectDisabled = loadIcon(baseDir, "icons/disconnect_disabled.png");
    }

    private static Icon loadIcon(File pluginDir, String relativePath) {
        try {
            if (pluginDir != null) {
                File f = new File(pluginDir, relativePath);
                if (f.exists()) {
                    return new ImageIcon(f.getAbsolutePath());
                }
            }
        } catch (Throwable ignored) {}
        return null;
    }

    /**
     * Synchronize Connect / Disconnect enabled state AND active/grey icons across ribbon & menus.
     */
    public static void syncButtonStates() {
        Runnable task = new Runnable() {
            @Override
            public void run() {
                try {
                    ApplicationManager app = ApplicationManager.instance();
                    if (app == null || app.getActionManager() == null) {
                        return;
                    }
                    ActionManager am = app.getActionManager();
                    boolean running = MCPSyncServer.getInstance().isRunning();

                    VPAction startAction = am.getAction(ACTION_START_SERVER);
                    if (startAction != null) {
                        boolean enableStart = !running;
                        startAction.setEnabled(enableStart);
                        Icon ico = getConnectIcon(enableStart);
                        if (ico != null) {
                            startAction.setIcon(ico);
                        }
                    }

                    VPAction stopAction = am.getAction(ACTION_STOP_SERVER);
                    if (stopAction != null) {
                        boolean enableStop = running;
                        stopAction.setEnabled(enableStop);
                        Icon ico = getDisconnectIcon(enableStop);
                        if (ico != null) {
                            stopAction.setIcon(ico);
                        }
                    }

                    am.queryStatus();
                } catch (Throwable ignored) {}
            }
        };

        if (SwingUtilities.isEventDispatchThread()) {
            task.run();
        } else {
            SwingUtilities.invokeLater(task);
        }
    }

    private static void scheduleDelayedSync(int delayMs) {
        SwingUtilities.invokeLater(new Runnable() {
            @Override
            public void run() {
                Timer t = new Timer(delayMs, new ActionListener() {
                    @Override
                    public void actionPerformed(ActionEvent e) {
                        syncButtonStates();
                    }
                });
                t.setRepeats(false);
                t.start();
            }
        });
    }

    @Override
    public void loaded(VPPluginInfo info) {
        pluginInfo = info;
        ensureIconsLoaded();
        System.out.println("[MCP Plugin] Loaded: " + (info != null ? info.getPluginId() : "com.mcp.visualparadigm"));

        // Auto-start Live Sync HTTP Server on background thread
        try {
            MCPSyncServer.getInstance().start(MCPSyncServer.DEFAULT_PORT);
        } catch (Exception e) {
            System.err.println("[MCP Plugin] Failed to start Live Sync server: " + e.getMessage());
            e.printStackTrace();
        }

        // Sync ribbon/menu buttons immediately AND after VP finishes building its toolbar
        syncButtonStates();
        scheduleDelayedSync(600);
        scheduleDelayedSync(2000);

        // Show welcome status message in VP
        try {
            if (ApplicationManager.instance() != null && ApplicationManager.instance().getViewManager() != null) {
                ApplicationManager.instance().getViewManager().showMessage(
                        "MCP Visual Paradigm Live Sync v" + MCPSyncServer.PROTOCOL_VERSION + " is active (port " + MCPSyncServer.DEFAULT_PORT + ")."
                );
            }
        } catch (Throwable ignored) {}
    }

    @Override
    public void unloaded() {
        System.out.println("[MCP Plugin] Unloading plugin...");
        try {
            MCPSyncServer.getInstance().stop();
        } catch (Exception e) {
            e.printStackTrace();
        }
        pluginInfo = null;
    }
}
