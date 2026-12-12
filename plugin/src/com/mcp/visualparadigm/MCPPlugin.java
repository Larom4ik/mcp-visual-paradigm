package com.mcp.visualparadigm;

import com.vp.plugin.ActionManager;
import com.vp.plugin.ApplicationManager;
import com.vp.plugin.VPPlugin;
import com.vp.plugin.VPPluginInfo;
import com.vp.plugin.ViewManager;
import com.vp.plugin.action.VPAction;

import javax.swing.AbstractButton;
import javax.swing.Action;
import javax.swing.Icon;
import javax.swing.ImageIcon;
import javax.swing.SwingUtilities;
import javax.swing.Timer;
import java.awt.Component;
import java.awt.Container;
import java.awt.Dimension;
import java.awt.Image;
import java.awt.Window;
import java.awt.event.ActionEvent;
import java.awt.event.ActionListener;
import java.io.File;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Main plugin lifecycle entry point and shared UI state controller for Visual Paradigm.
 * Keeps Connect / Disconnect ribbon and menu buttons strictly mutually exclusive and greyed out
 * when unavailable, across all Visual Paradigm versions (14.x - 18.x+).
 */
public class MCPPlugin implements VPPlugin {

    public static final String ACTION_START_SERVER = "com.mcp.visualparadigm.actions.StartServerAction";
    public static final String ACTION_STOP_SERVER  = "com.mcp.visualparadigm.actions.StopServerAction";
    public static final String ACTION_TOGGLE_VISION = "com.mcp.visualparadigm.actions.ToggleVisionAction";

    private static VPPluginInfo pluginInfo;
    private static volatile VPAction cachedStartAction;
    private static volatile VPAction cachedStopAction;
    private static volatile VPAction cachedVisionAction;

    private static Icon iconConnectActive;
    private static Icon iconConnectDisabled;
    private static Icon iconDisconnectActive;
    private static Icon iconDisconnectDisabled;
    private static Icon iconConnectActive16;
    private static Icon iconConnectDisabled16;
    private static Icon iconDisconnectActive16;
    private static Icon iconDisconnectDisabled16;
    private static Icon iconVisionOn;
    private static Icon iconVisionOff;
    private static Icon iconVisionOn16;
    private static Icon iconVisionOff16;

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

    public static void registerVisionAction(VPAction action) {
        if (action != null) {
            cachedVisionAction = action;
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

    public static Icon getVisionIcon(boolean enabled) {
        ensureIconsLoaded();
        return enabled ? iconVisionOn : iconVisionOff;
    }

    private static File resolvePluginDir() {
        if (pluginInfo != null && pluginInfo.getPluginDir() != null) {
            return pluginInfo.getPluginDir();
        }
        try {
            File jarFile = new File(MCPPlugin.class.getProtectionDomain().getCodeSource().getLocation().toURI());
            File libDir = jarFile.getParentFile();
            if (libDir != null && "lib".equalsIgnoreCase(libDir.getName())) {
                return libDir.getParentFile();
            }
            return libDir;
        } catch (Throwable ignored) {}
        return null;
    }

    private static synchronized void ensureIconsLoaded() {
        if (iconConnectActive != null && iconConnectDisabled != null
                && iconDisconnectActive != null && iconDisconnectDisabled != null
                && iconVisionOn != null && iconVisionOff != null) {
            return;
        }
        File baseDir = resolvePluginDir();
        iconConnectActive        = loadIcon(baseDir, "icons/connect.png");
        iconConnectDisabled      = loadIcon(baseDir, "icons/connect_disabled.png");
        iconDisconnectActive     = loadIcon(baseDir, "icons/disconnect.png");
        iconDisconnectDisabled   = loadIcon(baseDir, "icons/disconnect_disabled.png");
        iconConnectActive16      = loadIcon(baseDir, "icons/connect_16.png");
        iconConnectDisabled16    = loadIcon(baseDir, "icons/connect_disabled_16.png");
        iconDisconnectActive16   = loadIcon(baseDir, "icons/disconnect_16.png");
        iconDisconnectDisabled16 = loadIcon(baseDir, "icons/disconnect_disabled_16.png");
        iconVisionOn             = loadIcon(baseDir, "icons/vision_on.png");
        iconVisionOff            = loadIcon(baseDir, "icons/vision_off.png");
        iconVisionOn16           = loadIcon(baseDir, "icons/vision_on_16.png");
        iconVisionOff16          = loadIcon(baseDir, "icons/vision_off_16.png");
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
     * Synchronize Connect / Disconnect enabled state AND active/grey icons across VPAction,
     * Swing Action, and live Ribbon / Toolbar / Menu buttons.
     */
    public static void syncButtonStates() {
        Runnable task = new Runnable() {
            @Override
            public void run() {
                syncButtonStatesOnEdt();
            }
        };

        if (SwingUtilities.isEventDispatchThread()) {
            task.run();
        } else {
            SwingUtilities.invokeLater(task);
        }
    }

    public static Map<String, Object> syncButtonStatesOnEdt() {
        Map<String, Object> debug = new LinkedHashMap<String, Object>();
        List<String> matched = new ArrayList<String>();
        try {
            ensureIconsLoaded();
            boolean running = MCPSyncServer.getInstance().isRunning();
            boolean visionOn = MCPSyncServer.getInstance().isVisionEnabled();
            boolean enableConnect = !running;
            boolean enableDisconnect = running;

            debug.put("running", Boolean.valueOf(running));
            debug.put("vision_enabled", Boolean.valueOf(visionOn));
            debug.put("vision_icons_loaded", Boolean.valueOf(iconVisionOn != null && iconVisionOff != null));
            debug.put("enable_connect", Boolean.valueOf(enableConnect));
            debug.put("enable_disconnect", Boolean.valueOf(enableDisconnect));

            ApplicationManager app = ApplicationManager.instance();
            ActionManager am = (app != null) ? app.getActionManager() : null;

            int port = MCPSyncServer.resolvePort();
            VPAction startAction = cachedStartAction != null ? cachedStartAction : (am != null ? am.getAction(ACTION_START_SERVER) : null);
            applyActionState(
                    startAction,
                    enableConnect,
                    "Connect",
                    enableConnect
                            ? "Start Live Sync server on 127.0.0.1:" + port
                            : "Live Sync is already connected (127.0.0.1:" + port + ")",
                    getConnectIcon(enableConnect)
            );

            VPAction stopAction = cachedStopAction != null ? cachedStopAction : (am != null ? am.getAction(ACTION_STOP_SERVER) : null);
            applyActionState(
                    stopAction,
                    enableDisconnect,
                    "Disconnect",
                    enableDisconnect
                            ? "Stop Live Sync background server"
                            : "Live Sync is already disconnected",
                    getDisconnectIcon(enableDisconnect)
            );

            VPAction visionAction = cachedVisionAction != null ? cachedVisionAction : (am != null ? am.getAction(ACTION_TOGGLE_VISION) : null);
            if (visionAction != null) {
                try { visionAction.setSelected(visionOn); } catch (Throwable ignored) {}
            }
            applyActionState(
                    visionAction,
                    true,
                    visionOn ? "Vision: ON" : "Vision: OFF",
                    visionOn
                            ? "AI Vision: ON — click to disable PNG image feedback to AI"
                            : "AI Vision: OFF — click to let AI visually inspect rendered diagrams as PNG",
                    getVisionIcon(visionOn)
            );

            if (app != null && app.getViewManager() != null) {
                ViewManager vm = app.getViewManager();
                Component root = vm.getRootFrame();
                if (root instanceof Container) {
                    syncContainerButtons((Container) root, enableConnect, enableDisconnect, visionOn, matched);
                }
            }
            for (Window w : Window.getWindows()) {
                if (w != null && w.isDisplayable()) {
                    syncContainerButtons(w, enableConnect, enableDisconnect, visionOn, matched);
                }
            }

            if (am != null) {
                am.queryStatus();
            }
        } catch (Throwable ex) {
            debug.put("error", ex.getMessage());
        }
        debug.put("matched_buttons", matched);
        return debug;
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

    private static String cleanLabel(String raw) {
        if (raw == null) return "";
        // Strip basic HTML tags VP uses on multi-line ribbon labels (e.g. <html>Connect</html>)
        String stripped = raw.replaceAll("<[^>]+>", " ").replace("&nbsp;", " ").trim();
        return stripped.replaceAll("\\s+", " ");
    }

    private static String extractComponentText(Component c) {
        if (c instanceof AbstractButton) {
            return cleanLabel(((AbstractButton) c).getText());
        }
        try {
            Object t = c.getClass().getMethod("getText").invoke(c);
            if (t instanceof String) {
                return cleanLabel((String) t);
            }
        } catch (Throwable ignored) {}
        return "";
    }

    private static boolean hasMcpSibling(Container parent) {
        if (parent == null) return false;
        boolean sawConnect = false;
        boolean sawDisconnect = false;
        boolean sawImportXmi = false;
        Container scope = parent;
        // Check parent and grandparent (in case each ribbon button is wrapped in a small panel)
        for (int depth = 0; depth < 3 && scope != null; depth++) {
            List<String> labels = new ArrayList<String>();
            collectLabelsShallow(scope, labels, 0, 3);
            for (String lbl : labels) {
                if ("Connect".equals(lbl)) sawConnect = true;
                else if ("Disconnect".equals(lbl)) sawDisconnect = true;
                else if ("Import XMI".equals(lbl)) sawImportXmi = true;
            }
            if ((sawConnect && sawDisconnect) || sawImportXmi) {
                return true;
            }
            scope = scope.getParent();
        }
        return false;
    }

    private static void collectLabelsShallow(Container container, List<String> out, int depth, int maxDepth) {
        if (depth > maxDepth) return;
        Component[] kids = container.getComponents();
        if (kids == null) return;
        for (Component c : kids) {
            String txt = extractComponentText(c);
            if (!txt.isEmpty()) out.add(txt);
            if (c instanceof Container && depth < maxDepth) {
                collectLabelsShallow((Container) c, out, depth + 1, maxDepth);
            }
        }
    }

    private static void syncContainerButtons(
            Container container,
            boolean enableConnect,
            boolean enableDisconnect,
            boolean visionOn,
            List<String> matched
    ) {
        Component[] children = container.getComponents();
        if (children == null) return;
        for (Component c : children) {
            String label = extractComponentText(c);
            boolean isConnect = "Connect".equals(label);
            boolean isDisconnect = "Disconnect".equals(label);
            boolean isVision = "AI Vision".equals(label) || "Vision: ON".equals(label) || "Vision: OFF".equals(label);

            if ((isConnect || isDisconnect) && hasMcpSibling(c.getParent())) {
                boolean enable = isConnect ? enableConnect : enableDisconnect;
                applyComponentEnabledAndIcon(c, isConnect, enable);
                matched.add(label + " (" + c.getClass().getSimpleName() + ") -> enabled=" + enable);
            } else if (isVision && hasMcpSibling(c.getParent())) {
                applyVisionIcon(c, visionOn);
                matched.add(label + " (" + c.getClass().getSimpleName() + ", absBtn=" + (c instanceof AbstractButton) + ") -> vision=" + visionOn);
            }
            if (c instanceof Container) {
                syncContainerButtons((Container) c, enableConnect, enableDisconnect, visionOn, matched);
            }
        }
    }

    private static void applyVisionIcon(Component c, boolean visionOn) {
        String text = visionOn ? "Vision: ON" : "Vision: OFF";
        String tipTitle = visionOn ? "AI Vision: ON" : "AI Vision: OFF";
        String tipDesc = visionOn
                ? "Rendered diagrams are automatically exported as PNG for AI visual inspection. Click to disable."
                : "Text-only mode (zero image tokens). Click to let AI visually inspect rendered diagrams as PNG.";
        if (c instanceof AbstractButton) {
            AbstractButton btn = (AbstractButton) c;
            Icon cur = btn.getIcon();
            boolean small = (cur != null && cur.getIconWidth() <= 20);
            Icon ico = visionOn
                    ? (small && iconVisionOn16 != null ? iconVisionOn16 : iconVisionOn)
                    : (small && iconVisionOff16 != null ? iconVisionOff16 : iconVisionOff);
            Icon largeIco = visionOn ? iconVisionOn : iconVisionOff;
            Icon smallIco = visionOn ? (iconVisionOn16 != null ? iconVisionOn16 : iconVisionOn)
                                     : (iconVisionOff16 != null ? iconVisionOff16 : iconVisionOff);
            Action swingAction = btn.getAction();
            if (swingAction != null) {
                swingAction.putValue(Action.NAME, text);
                swingAction.putValue(Action.SHORT_DESCRIPTION, tipTitle + " — " + tipDesc);
                if (smallIco != null) swingAction.putValue(Action.SMALL_ICON, smallIco);
                if (largeIco != null) swingAction.putValue(Action.LARGE_ICON_KEY, largeIco);
                swingAction.putValue(Action.SELECTED_KEY, Boolean.valueOf(visionOn));
            }
            btn.setText(text);
            btn.setToolTipText(tipTitle + " — " + tipDesc);
            btn.setSelected(visionOn);
            if (ico != null) {
                btn.setIcon(ico);
                btn.setSelectedIcon(ico);
                btn.setRolloverIcon(ico);
                btn.setRolloverSelectedIcon(ico);
                btn.setPressedIcon(ico);
            }
            btn.setEnabled(true);
            btn.revalidate();
            btn.repaint();
        } else {
            try {
                ClassLoader cl = c.getClass().getClassLoader();
                Icon ico = visionOn ? iconVisionOn : iconVisionOff;
                try { c.getClass().getMethod("setText", String.class).invoke(c, text); } catch (Throwable ignored) {}

                // VP Ribbon buttons extend Flamingo AbstractCommandButton (ResizableIcon + RichTooltip + ActionButtonModel)
                if (ico instanceof ImageIcon) {
                    try {
                        Class<?> wrapperCls = Class.forName("org.pushingpixels.flamingo.api.common.icon.ImageWrapperResizableIcon", false, cl);
                        Class<?> resIconCls = Class.forName("org.pushingpixels.flamingo.api.common.icon.ResizableIcon", false, cl);
                        int dim = 32;
                        try {
                            Object curIco = c.getClass().getMethod("getIcon").invoke(c);
                            if (curIco != null) {
                                int w = ((Integer) curIco.getClass().getMethod("getIconWidth").invoke(curIco)).intValue();
                                if (w > 0 && w <= 48) dim = w;
                            }
                        } catch (Throwable ignored) {}
                        Image img = ((ImageIcon) ico).getImage();
                        Object resIcon = wrapperCls.getMethod("getIcon", Image.class, Dimension.class)
                                .invoke(null, img, new Dimension(dim, dim));
                        c.getClass().getMethod("setIcon", resIconCls).invoke(c, resIcon);
                    } catch (Throwable ignored) {}
                }

                try {
                    Class<?> rtCls = Class.forName("org.pushingpixels.flamingo.api.common.RichTooltip", false, cl);
                    Object rt = rtCls.getConstructor(String.class, String.class).newInstance(tipTitle, tipDesc);
                    c.getClass().getMethod("setActionRichTooltip", rtCls).invoke(c, rt);
                } catch (Throwable ignored) {}

                try {
                    Object model = c.getClass().getMethod("getActionModel").invoke(c);
                    if (model != null) {
                        model.getClass().getMethod("setSelected", boolean.class).invoke(model, Boolean.valueOf(visionOn));
                    }
                } catch (Throwable ignored) {}

                c.revalidate();
                c.repaint();
            } catch (Throwable ignored) {}
        }
    }

    private static void applyComponentEnabledAndIcon(Component c, boolean isConnect, boolean enable) {
        boolean small = false;
        if (c instanceof AbstractButton) {
            AbstractButton btn = (AbstractButton) c;
            Icon cur = btn.getIcon();
            small = (cur != null && cur.getIconWidth() <= 20);
            Icon activeIco   = isConnect ? (small && iconConnectActive16 != null ? iconConnectActive16 : iconConnectActive)
                                         : (small && iconDisconnectActive16 != null ? iconDisconnectActive16 : iconDisconnectActive);
            Icon disabledIco = isConnect ? (small && iconConnectDisabled16 != null ? iconConnectDisabled16 : iconConnectDisabled)
                                         : (small && iconDisconnectDisabled16 != null ? iconDisconnectDisabled16 : iconDisconnectDisabled);

            // Setting enabled on the underlying Swing Action automatically greys out BOTH icon & label text
            Action swingAction = btn.getAction();
            if (swingAction != null) {
                swingAction.setEnabled(enable);
                if (activeIco != null) {
                    swingAction.putValue(Action.SMALL_ICON, enable ? activeIco : disabledIco);
                }
            }
            btn.setEnabled(enable);
            if (activeIco != null)   btn.setIcon(enable ? activeIco : disabledIco);
            if (disabledIco != null) btn.setDisabledIcon(disabledIco);
            btn.repaint();
        } else {
            // Reflection fallback for custom VP Ribbon components
            try {
                c.setEnabled(enable);
                Icon activeIco   = isConnect ? iconConnectActive : iconDisconnectActive;
                Icon disabledIco = isConnect ? iconConnectDisabled : iconDisconnectDisabled;
                try {
                    Object act = c.getClass().getMethod("getAction").invoke(c);
                    if (act instanceof Action) {
                        ((Action) act).setEnabled(enable);
                    }
                } catch (Throwable ignored) {}
                try {
                    c.getClass().getMethod("setIcon", Icon.class).invoke(c, enable ? activeIco : disabledIco);
                } catch (Throwable ignored) {}
                try {
                    c.getClass().getMethod("setDisabledIcon", Icon.class).invoke(c, disabledIco);
                } catch (Throwable ignored) {}
                c.repaint();
            } catch (Throwable ignored) {}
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

        int port = MCPSyncServer.resolvePort();
        try {
            MCPSyncServer.getInstance().start(port);
        } catch (Exception e) {
            System.err.println("[MCP Plugin] Failed to start Live Sync server: " + e.getMessage());
            e.printStackTrace();
        }

        // Sync ribbon/menu buttons after VP finishes constructing its Ribbon UI
        syncButtonStates();
        scheduleDelayedSync(800);
        scheduleDelayedSync(2500);
        scheduleDelayedSync(5000);

        // Show welcome status message in VP
        try {
            if (ApplicationManager.instance() != null && ApplicationManager.instance().getViewManager() != null) {
                ApplicationManager.instance().getViewManager().showMessage(
                        "MCP Visual Paradigm Live Sync v" + MCPSyncServer.PROTOCOL_VERSION + " is active (port " + port + ")."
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
        cachedVisionAction = null;
        pluginInfo = null;
    }
}
