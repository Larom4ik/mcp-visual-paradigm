package com.mcp.visualparadigm;

import com.vp.plugin.ActionManager;
import com.vp.plugin.ApplicationManager;
import com.vp.plugin.VPPlugin;
import com.vp.plugin.VPPluginInfo;
import com.vp.plugin.ViewManager;
import com.vp.plugin.action.VPAction;

import javax.swing.AbstractButton;
import javax.swing.Icon;
import javax.swing.ImageIcon;
import javax.swing.SwingUtilities;
import javax.swing.Timer;
import java.awt.Component;
import java.awt.Container;
import java.awt.Window;
import java.awt.event.ActionEvent;
import java.awt.event.ActionListener;
import java.io.File;

/**
 * Main plugin lifecycle entry point and shared UI state controller for Visual Paradigm.
 * Keeps Connect / Disconnect ribbon and menu buttons strictly mutually exclusive and greyed out
 * when unavailable, across all Visual Paradigm versions (14.x - 18.x+).
 */
public class MCPPlugin implements VPPlugin {

    public static final String ACTION_START_SERVER = "com.mcp.visualparadigm.actions.StartServerAction";
    public static final String ACTION_STOP_SERVER  = "com.mcp.visualparadigm.actions.StopServerAction";

    private static VPPluginInfo pluginInfo;
    private static volatile VPAction cachedStartAction;
    private static volatile VPAction cachedStopAction;

    private static Icon iconConnectActive;
    private static Icon iconConnectDisabled;
    private static Icon iconDisconnectActive;
    private static Icon iconDisconnectDisabled;
    private static Icon iconConnectActive16;
    private static Icon iconConnectDisabled16;
    private static Icon iconDisconnectActive16;
    private static Icon iconDisconnectDisabled16;

    public static VPPluginInfo getPluginInfo() {
        return pluginInfo;
    }

    public static void registerStartAction(VPAction action) {
        if (action != null) {
            cachedStartAction = action;
        }
    }

    public static void registerStopAction(VPAction action) {
        if (action != null) {
            cachedStopAction = action;
        }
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
        iconConnectActive        = loadIcon(baseDir, "icons/connect.png");
        iconConnectDisabled      = loadIcon(baseDir, "icons/connect_disabled.png");
        iconDisconnectActive     = loadIcon(baseDir, "icons/disconnect.png");
        iconDisconnectDisabled   = loadIcon(baseDir, "icons/disconnect_disabled.png");
        iconConnectActive16      = loadIcon(baseDir, "icons/connect_16.png");
        iconConnectDisabled16    = loadIcon(baseDir, "icons/connect_disabled_16.png");
        iconDisconnectActive16   = loadIcon(baseDir, "icons/disconnect_16.png");
        iconDisconnectDisabled16 = loadIcon(baseDir, "icons/disconnect_disabled_16.png");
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
     * Synchronize Connect / Disconnect enabled state AND active/grey icons across both
     * VPAction objects and the live Swing Ribbon / Toolbar / Menu buttons.
     */
    public static void syncButtonStates() {
        Runnable task = new Runnable() {
            @Override
            public void run() {
                try {
                    ensureIconsLoaded();
                    boolean running = MCPSyncServer.getInstance().isRunning();
                    boolean enableConnect = !running;
                    boolean enableDisconnect = running;

                    ApplicationManager app = ApplicationManager.instance();
                    ActionManager am = (app != null) ? app.getActionManager() : null;

                    // 1. Update cached & ActionManager-resolved VPAction instances
                    VPAction startAction = cachedStartAction;
                    if (startAction == null && am != null) {
                        startAction = am.getAction(ACTION_START_SERVER);
                    }
                    applyActionState(
                            startAction,
                            enableConnect,
                            "Connect",
                            enableConnect
                                    ? "Start Live Sync server on 127.0.0.1:19842"
                                    : "Live Sync is already connected (127.0.0.1:19842)",
                            getConnectIcon(enableConnect)
                    );

                    VPAction stopAction = cachedStopAction;
                    if (stopAction == null && am != null) {
                        stopAction = am.getAction(ACTION_STOP_SERVER);
                    }
                    applyActionState(
                            stopAction,
                            enableDisconnect,
                            "Disconnect",
                            enableDisconnect
                                    ? "Stop Live Sync background server"
                                    : "Live Sync is already disconnected",
                            getDisconnectIcon(enableDisconnect)
                    );

                    // 2. Sync live Swing Ribbon/Toolbar buttons directly (VP 16.x ribbon does not always repaint from ActionManager alone)
                    if (app != null && app.getViewManager() != null) {
                        ViewManager vm = app.getViewManager();
                        Component root = vm.getRootFrame();
                        if (root instanceof Container) {
                            syncSwingButtons((Container) root, enableConnect, enableDisconnect);
                        }
                    }
                    for (Window w : Window.getWindows()) {
                        if (w != null && w.isDisplayable()) {
                            syncSwingButtons(w, enableConnect, enableDisconnect);
                        }
                    }

                    if (am != null) {
                        am.queryStatus();
                    }
                } catch (Throwable ignored) {}
            }
        };

        if (SwingUtilities.isEventDispatchThread()) {
            task.run();
        } else {
            SwingUtilities.invokeLater(task);
        }
    }

    private static void applyActionState(VPAction action, boolean enabled, String label, String tooltip, Icon icon) {
        if (action == null) return;
        try {
            action.setEnabled(enabled);
            action.setLabel(label);
            action.setTooltip(tooltip);
            if (icon != null) {
                action.setIcon(icon);
            }
        } catch (Throwable ignored) {}
    }

    private static void syncSwingButtons(Container container, boolean enableConnect, boolean enableDisconnect) {
        Component[] children = container.getComponents();
        if (children == null) return;
        for (Component c : children) {
            if (c instanceof AbstractButton) {
                AbstractButton btn = (AbstractButton) c;
                String text = btn.getText();
                String tip = btn.getToolTipText();
                boolean isMcpTip = (tip != null) && (tip.contains("Live Sync") || tip.contains("19842") || tip.contains("MCP"));

                if ("Connect".equals(text) && isMcpTip) {
                    boolean small = isSmallButton(btn);
                    Icon activeIco   = small && iconConnectActive16 != null ? iconConnectActive16 : iconConnectActive;
                    Icon disabledIco = small && iconConnectDisabled16 != null ? iconConnectDisabled16 : iconConnectDisabled;
                    btn.setEnabled(enableConnect);
                    if (activeIco != null)   btn.setIcon(enableConnect ? activeIco : disabledIco);
                    if (disabledIco != null) btn.setDisabledIcon(disabledIco);
                    btn.setToolTipText(enableConnect
                            ? "Start Live Sync server on 127.0.0.1:19842"
                            : "Live Sync is already connected (127.0.0.1:19842)");
                    btn.repaint();
                } else if ("Disconnect".equals(text) && isMcpTip) {
                    boolean small = isSmallButton(btn);
                    Icon activeIco   = small && iconDisconnectActive16 != null ? iconDisconnectActive16 : iconDisconnectActive;
                    Icon disabledIco = small && iconDisconnectDisabled16 != null ? iconDisconnectDisabled16 : iconDisconnectDisabled;
                    btn.setEnabled(enableDisconnect);
                    if (activeIco != null)   btn.setIcon(enableDisconnect ? activeIco : disabledIco);
                    if (disabledIco != null) btn.setDisabledIcon(disabledIco);
                    btn.setToolTipText(enableDisconnect
                            ? "Stop Live Sync background server"
                            : "Live Sync is already disconnected");
                    btn.repaint();
                }
            }
            if (c instanceof Container) {
                syncSwingButtons((Container) c, enableConnect, enableDisconnect);
            }
        }
    }

    private static boolean isSmallButton(AbstractButton btn) {
        Icon cur = btn.getIcon();
        return (cur != null && cur.getIconWidth() <= 20);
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

        // Sync ribbon/menu buttons after startup once VP constructs its Ribbon toolbar
        syncButtonStates();
        scheduleDelayedSync(800);
        scheduleDelayedSync(2200);
        scheduleDelayedSync(4500);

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
        cachedStartAction = null;
        cachedStopAction = null;
        pluginInfo = null;
    }
}
