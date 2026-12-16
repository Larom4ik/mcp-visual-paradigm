package com.mcp.visualparadigm;

import com.vp.plugin.ApplicationManager;
import com.vp.plugin.DiagramManager;
import com.vp.plugin.ExportDiagramAsImageOption;
import com.vp.plugin.diagram.IDiagramUIModel;
import com.vp.plugin.model.IProject;

import javax.swing.SwingUtilities;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.ThreadFactory;

/**
 * Pure Java 8 socket HTTP server for Visual Paradigm Live Sync.
 * Zero external dependencies and Java 8 bytecode target ensure compatibility
 * across all Visual Paradigm versions (14.x - 18.x+).
 *
 * Endpoints:
 *   GET  /health        - server & project status
 *   GET  /catalog       - live cached openapi.jar catalog (diagrams, elements, shapes, inspect_type)
 *   GET  /project       - inspect open diagrams, shapes, metadata & optional styles
 *   POST /render        - native OpenAPI diagram creation + styling + auto-layout (no XMI)
 *   POST /patch         - live in-place edits (style, properties, stereotypes, tagged values, raw elements)
 *   POST /layout        - apply VP native layout & orthogonal connector routing
 *   POST /import        - legacy/offline XMI 2.1 import
 *   POST /export_image  - export active or named diagram to PNG
 */
public class MCPSyncServer {

    public static final int DEFAULT_PORT = 19842;
    public static final String PROTOCOL_VERSION = "2.2";
    private static final int MAX_BODY_BYTES = 10 * 1024 * 1024; // 10 MB
    private static final int MAX_LINE_BYTES = 8192;
    private static final int MAX_HEADERS = 64;
    private static final int MAX_WORKERS = 8;

    public static int resolvePort() {
        String raw = System.getenv("VP_MCP_PORT");
        if (raw == null || raw.trim().isEmpty()) {
            raw = System.getProperty("vp.mcp.port");
        }
        if (raw != null && !raw.trim().isEmpty()) {
            try {
                int p = Integer.parseInt(raw.trim());
                if (p >= 1 && p <= 65535) {
                    return p;
                }
            } catch (NumberFormatException ignored) {}
        }
        return DEFAULT_PORT;
    }

    private static MCPSyncServer instance;

    private ServerSocket serverSocket;
    private Thread serverThread;
    private ExecutorService workerPool;
    private volatile boolean running = false;
    private volatile boolean visionEnabled = false;
    private int port = DEFAULT_PORT;

    private MCPSyncServer() {}

    public static synchronized MCPSyncServer getInstance() {
        if (instance == null) {
            instance = new MCPSyncServer();
        }
        return instance;
    }

    public synchronized boolean isRunning() {
        return running;
    }

    public synchronized int getPort() {
        return port;
    }

    public boolean isVisionEnabled() {
        return visionEnabled;
    }

    public void setVisionEnabled(boolean enabled) {
        this.visionEnabled = enabled;
    }

    public synchronized boolean toggleVisionEnabled() {
        this.visionEnabled = !this.visionEnabled;
        return this.visionEnabled;
    }

    public synchronized void start(int serverPort) throws IOException {
        if (running) {
            return;
        }
        this.port = serverPort;
        serverSocket = new ServerSocket();
        serverSocket.setReuseAddress(true);
        serverSocket.bind(new InetSocketAddress("127.0.0.1", port));
        workerPool = Executors.newFixedThreadPool(MAX_WORKERS, new ThreadFactory() {
            @Override
            public Thread newThread(Runnable r) {
                Thread t = new Thread(r, "MCP-Client-Handler");
                t.setDaemon(true);
                return t;
            }
        });
        running = true;

        serverThread = new Thread(new Runnable() {
            @Override
            public void run() {
                listenLoop();
            }
        }, "MCP-LiveSync-Worker");
        serverThread.setDaemon(true);
        serverThread.start();

        System.out.println("[MCP Plugin] Live Sync Server v" + PROTOCOL_VERSION + " listening on http://127.0.0.1:" + port);
    }

    public synchronized void stop() {
        if (!running) {
            return;
        }
        running = false;
        try {
            if (serverSocket != null && !serverSocket.isClosed()) {
                serverSocket.close();
            }
        } catch (Exception ignored) {}
        if (workerPool != null) {
            workerPool.shutdownNow();
            workerPool = null;
        }
        serverSocket = null;
        serverThread = null;
        System.out.println("[MCP Plugin] Live Sync Server stopped.");
    }

    private void listenLoop() {
        while (running && serverSocket != null && !serverSocket.isClosed()) {
            try {
                final Socket client = serverSocket.accept();
                ExecutorService pool = workerPool;
                if (pool != null && !pool.isShutdown()) {
                    pool.execute(new Runnable() {
                        @Override
                        public void run() {
                            handleClient(client);
                        }
                    });
                } else {
                    try { client.close(); } catch (IOException ignored) {}
                }
            } catch (IOException e) {
                if (!running) {
                    break;
                }
            }
        }
    }

    private static boolean isAllowedHost(String hostHeader) {
        if (hostHeader == null || hostHeader.trim().isEmpty()) {
            return true;
        }
        String h = hostHeader.trim().toLowerCase();
        return h.equals("127.0.0.1") || h.startsWith("127.0.0.1:")
                || h.equals("localhost") || h.startsWith("localhost:")
                || h.equals("[::1]") || h.startsWith("[::1]:");
    }

    /**
     * Byte-accurate HTTP parser so multi-byte UTF-8 bodies (e.g. Russian/Cyrillic JSON)
     * match Content-Length exactly without hanging or truncating.
     */
    private void handleClient(Socket socket) {
        try (Socket s = socket;
             InputStream in = s.getInputStream();
             OutputStream out = s.getOutputStream()) {

            s.setSoTimeout(15000);

            String requestLine;
            try {
                requestLine = readAsciiLine(in);
            } catch (IllegalArgumentException ex) {
                sendJson(out, 414, "URI Too Long", errorMap(ex.getMessage()));
                return;
            }
            if (requestLine == null || requestLine.trim().isEmpty()) {
                return;
            }

            String[] parts = requestLine.split(" ");
            if (parts.length < 2) {
                sendJson(out, 400, "Bad Request", errorMap("Malformed HTTP request line"));
                return;
            }
            String method = parts[0].toUpperCase();
            String uri = parts[1];

            // Read headers with strict count and line-length bounds
            Map<String, String> headers = new HashMap<String, String>();
            int contentLength = 0;
            boolean badContentLength = false;
            int headerCount = 0;
            String headerLine;
            try {
                while ((headerLine = readAsciiLine(in)) != null && !headerLine.isEmpty()) {
                    if (++headerCount > MAX_HEADERS) {
                        sendJson(out, 431, "Request Header Fields Too Large", errorMap("Too many HTTP headers"));
                        return;
                    }
                    int colon = headerLine.indexOf(':');
                    if (colon > 0) {
                        String key = headerLine.substring(0, colon).trim().toLowerCase();
                        String val = headerLine.substring(colon + 1).trim();
                        headers.put(key, val);
                        if ("content-length".equals(key)) {
                            try {
                                contentLength = Integer.parseInt(val);
                                if (contentLength < 0) {
                                    badContentLength = true;
                                }
                            } catch (NumberFormatException ex) {
                                badContentLength = true;
                            }
                        }
                    }
                }
            } catch (IllegalArgumentException ex) {
                sendJson(out, 431, "Request Header Fields Too Large", errorMap(ex.getMessage()));
                return;
            }

            // Anti-CSRF & anti-DNS-rebinding: reject browser cross-origin and non-loopback Host requests
            if (headers.containsKey("origin")) {
                sendJson(out, 403, "Forbidden", errorMap("Cross-origin browser requests are not permitted"));
                return;
            }
            if (!isAllowedHost(headers.get("host"))) {
                sendJson(out, 403, "Forbidden", errorMap("Invalid Host header; only loopback access is permitted"));
                return;
            }
            if (badContentLength) {
                sendJson(out, 400, "Bad Request", errorMap("Invalid Content-Length header"));
                return;
            }
            if (contentLength > MAX_BODY_BYTES) {
                sendJson(out, 413, "Payload Too Large", errorMap("Request body exceeds 10 MB limit"));
                return;
            }

            // Read exact byte count of body
            String body = "";
            if (contentLength > 0) {
                byte[] buf = new byte[contentLength];
                int offset = 0;
                while (offset < contentLength) {
                    int r = in.read(buf, offset, contentLength - offset);
                    if (r == -1) break;
                    offset += r;
                }
                body = new String(buf, 0, offset, StandardCharsets.UTF_8);
            }

            String path = uri;
            String query = "";
            int qIdx = uri.indexOf('?');
            if (qIdx >= 0) {
                path = uri.substring(0, qIdx);
                query = uri.substring(qIdx + 1);
            }

            if ("/health".equals(path) || "/status".equals(path)) {
                if (!"GET".equals(method)) { sendJson(out, 405, "Method Not Allowed", errorMap("Use GET for " + path)); return; }
                handleHealth(out);
            } else if ("/catalog".equals(path)) {
                if (!"GET".equals(method)) { sendJson(out, 405, "Method Not Allowed", errorMap("Use GET for /catalog")); return; }
                handleCatalog(out, query);
            } else if ("/project".equals(path)) {
                if (!"GET".equals(method)) { sendJson(out, 405, "Method Not Allowed", errorMap("Use GET for /project")); return; }
                handleProject(out, query);
            } else if ("/sync_ui".equals(path)) {
                if (!"POST".equals(method)) { sendJson(out, 405, "Method Not Allowed", errorMap("Use POST for /sync_ui")); return; }
                handleSyncUi(out);
            } else if ("/render".equals(path)) {
                if (!"POST".equals(method)) { sendJson(out, 405, "Method Not Allowed", errorMap("Use POST for /render")); return; }
                handleRender(out, body);
            } else if ("/patch".equals(path)) {
                if (!"POST".equals(method)) { sendJson(out, 405, "Method Not Allowed", errorMap("Use POST for /patch")); return; }
                handlePatch(out, body);
            } else if ("/layout".equals(path)) {
                if (!"POST".equals(method)) { sendJson(out, 405, "Method Not Allowed", errorMap("Use POST for /layout")); return; }
                handleLayout(out, body);
            } else if ("/import".equals(path)) {
                if (!"POST".equals(method)) { sendJson(out, 405, "Method Not Allowed", errorMap("Use POST for /import")); return; }
                handleImport(out, query, body);
            } else if ("/export_image".equals(path)) {
                if (!"POST".equals(method)) { sendJson(out, 405, "Method Not Allowed", errorMap("Use POST for /export_image")); return; }
                handleExportImage(out, query, body);
            } else {
                sendJson(out, 404, "Not Found", errorMap("Unknown endpoint: " + path));
            }

        } catch (Exception e) {
            e.printStackTrace();
        }
    }

    private static String readAsciiLine(InputStream in) throws IOException {
        ByteArrayOutputStream baos = new ByteArrayOutputStream(128);
        int b;
        boolean any = false;
        while ((b = in.read()) != -1) {
            any = true;
            if (b == '\n') {
                break;
            }
            if (b != '\r') {
                if (baos.size() >= MAX_LINE_BYTES) {
                    throw new IllegalArgumentException("HTTP line exceeds maximum allowed length");
                }
                baos.write(b);
            }
        }
        if (!any) {
            return null;
        }
        return new String(baos.toByteArray(), StandardCharsets.ISO_8859_1);
    }

    private void handleHealth(OutputStream out) throws IOException {
        String projectName = "No Project";
        int diagramCount = 0;
        try {
            ApplicationManager app = ApplicationManager.instance();
            if (app != null && app.getProjectManager() != null) {
                IProject project = app.getProjectManager().getProject();
                if (project != null) {
                    if (project.getName() != null) {
                        projectName = project.getName();
                    }
                    IDiagramUIModel[] diags = project.toDiagramArray();
                    diagramCount = (diags != null) ? diags.length : 0;
                }
            }
        } catch (Throwable ignored) {}

        Map<String, Object> res = new LinkedHashMap<String, Object>();
        res.put("status", "ok");
        res.put("protocol", PROTOCOL_VERSION);
        res.put("native_render", Boolean.TRUE);
        res.put("universal_engine", Boolean.TRUE);
        res.put("app", "Visual Paradigm");
        res.put("java", System.getProperty("java.version", "unknown"));
        res.put("project", projectName);
        res.put("diagram_count", diagramCount);
        res.put("vision_enabled", Boolean.valueOf(visionEnabled));
        sendJson(out, 200, "OK", res);
    }

    private void handleCatalog(OutputStream out, String query) throws IOException {
        Map<String, String> params = parseQueryParams(query);
        String scope = params.get("scope");
        String q = params.get("query");
        int limit = 50;
        String rawLimit = params.get("limit");
        if (rawLimit != null && !rawLimit.trim().isEmpty()) {
            try { limit = Integer.parseInt(rawLimit.trim()); } catch (NumberFormatException ignored) {}
        }
        Map<String, Object> res = CatalogIntrospector.query(scope, q, limit);
        sendJson(out, 200, "OK", res);
    }

    private void handlePatch(OutputStream out, String body) throws IOException {
        if (body == null || body.trim().isEmpty()) {
            sendJson(out, 400, "Bad Request", errorMap("Empty JSON body for /patch"));
            return;
        }
        final Map<String, Object> payload;
        try {
            payload = SimpleJson.parseObject(body);
        } catch (Exception ex) {
            sendJson(out, 400, "Bad Request", errorMap("Invalid JSON: " + ex.getMessage()));
            return;
        }

        final Map<String, Object>[] resultHolder = createMapHolder();
        runOnEdtAndWait(new Runnable() {
            @Override
            public void run() {
                try {
                    resultHolder[0] = UniversalModelEngine.applyLivePatch(payload);
                } catch (Throwable ex) {
                    ex.printStackTrace();
                    resultHolder[0] = errorMap("Patch error: " + ex.getMessage());
                }
            }
        }, resultHolder);

        sendJson(out, 200, "OK", resultHolder[0]);
    }

    private void handleSyncUi(OutputStream out) throws IOException {
        final Map<String, Object>[] holder = createMapHolder();
        runOnEdtAndWait(new Runnable() {
            @Override
            public void run() {
                holder[0] = MCPPlugin.syncButtonStatesOnEdt();
            }
        }, holder);
        sendJson(out, 200, "OK", holder[0]);
    }

    private void handleProject(OutputStream out, String query) throws IOException {
        Map<String, String> params = parseQueryParams(query);
        final String filterDiag = params.get("diagram");
        final boolean includeStyles = "true".equalsIgnoreCase(params.get("styles"))
                || "true".equalsIgnoreCase(params.get("detailed"))
                || "1".equals(params.get("styles"));
        final Map<String, Object>[] resultHolder = createMapHolder();

        runOnEdtAndWait(new Runnable() {
            @Override
            public void run() {
                resultHolder[0] = NativeDiagramRenderer.inspectProject(filterDiag, includeStyles);
            }
        }, resultHolder);

        sendJson(out, 200, "OK", resultHolder[0]);
    }

    private void handleRender(OutputStream out, String body) throws IOException {
        if (body == null || body.trim().isEmpty()) {
            sendJson(out, 400, "Bad Request", errorMap("Empty JSON body for /render"));
            return;
        }

        final Map<String, Object> payload;
        try {
            payload = SimpleJson.parseObject(body);
        } catch (Exception ex) {
            sendJson(out, 400, "Bad Request", errorMap("Invalid JSON: " + ex.getMessage()));
            return;
        }

        final Map<String, Object>[] resultHolder = createMapHolder();
        runOnEdtAndWait(new Runnable() {
            @Override
            public void run() {
                try {
                    resultHolder[0] = NativeDiagramRenderer.renderPayload(payload);
                    if (Boolean.TRUE.equals(resultHolder[0].get("success"))) {
                        showVpMessage("MCP: " + resultHolder[0].get("message"));
                    }
                } catch (Throwable ex) {
                    ex.printStackTrace();
                    resultHolder[0] = errorMap("Render error: " + ex.getMessage());
                    showVpMessage("MCP Render Error: " + ex.getMessage());
                }
            }
        }, resultHolder);

        sendJson(out, 200, "OK", resultHolder[0]);
    }

    private void handleLayout(OutputStream out, String body) throws IOException {
        final Map<String, Object> payload;
        try {
            payload = (body != null && !body.trim().isEmpty())
                    ? SimpleJson.parseObject(body)
                    : new LinkedHashMap<String, Object>();
        } catch (Exception ex) {
            sendJson(out, 400, "Bad Request", errorMap("Invalid JSON: " + ex.getMessage()));
            return;
        }

        final Map<String, Object>[] resultHolder = createMapHolder();
        runOnEdtAndWait(new Runnable() {
            @Override
            public void run() {
                try {
                    resultHolder[0] = NativeDiagramRenderer.applyLayoutRequest(payload);
                } catch (Throwable ex) {
                    ex.printStackTrace();
                    resultHolder[0] = errorMap("Layout error: " + ex.getMessage());
                }
            }
        }, resultHolder);

        sendJson(out, 200, "OK", resultHolder[0]);
    }

    private void handleImport(OutputStream out, String query, String body) throws IOException {
        Map<String, String> params = parseQueryParams(query);
        String filePath = params.get("file");

        if ((filePath == null || filePath.trim().isEmpty()) && body != null && !body.trim().isEmpty()) {
            try {
                Map<String, Object> parsed = SimpleJson.parseObject(body);
                filePath = SimpleJson.str(parsed, "file", "");
            } catch (Exception ignored) {
                filePath = body.trim();
            }
        }

        if (filePath == null || filePath.trim().isEmpty()) {
            sendJson(out, 400, "Bad Request", errorMap("Missing 'file' parameter"));
            return;
        }
        String lowerImport = filePath.trim().toLowerCase();
        if (!lowerImport.endsWith(".xmi") && !lowerImport.endsWith(".xml")) {
            sendJson(out, 400, "Bad Request", errorMap("Only .xmi and .xml files may be imported"));
            return;
        }

        final File targetFile = new File(filePath.trim());
        if (!targetFile.exists() || !targetFile.isFile()) {
            sendJson(out, 404, "Not Found", errorMap("File not found: " + filePath));
            return;
        }

        final boolean autoRoute = !"false".equalsIgnoreCase(params.get("auto_route"));

        SwingUtilities.invokeLater(new Runnable() {
            @Override
            public void run() {
                try {
                    System.out.println("[MCP Plugin] Importing XMI: " + targetFile.getAbsolutePath());
                    ApplicationManager app = ApplicationManager.instance();
                    if (app != null && app.getModelConvertionManager() != null) {
                        app.getModelConvertionManager().importXMI(targetFile);

                        if (app.getProjectManager() != null && app.getDiagramManager() != null) {
                            IProject proj = app.getProjectManager().getProject();
                            if (proj != null) {
                                IDiagramUIModel[] diags = proj.toDiagramArray();
                                if (diags != null && diags.length > 0) {
                                    IDiagramUIModel latest = diags[diags.length - 1];
                                    app.getDiagramManager().openDiagram(latest);
                                    if (autoRoute) {
                                        try {
                                            app.getDiagramManager().layout(latest, DiagramManager.LAYOUT_ROUTE_CONNECTORS_ORTHOGONAL);
                                            app.getDiagramManager().layout(latest, DiagramManager.LAYOUT_LABEL);
                                        } catch (Throwable ignored) {}
                                    }
                                }
                            }
                        }
                        showVpMessage("MCP: Imported and opened " + targetFile.getName());
                    }
                } catch (Throwable ex) {
                    ex.printStackTrace();
                    showVpMessage("MCP Import Error: " + ex.getMessage());
                }
            }
        });

        Map<String, Object> res = new LinkedHashMap<String, Object>();
        res.put("success", Boolean.TRUE);
        res.put("message", "Import initiated for " + targetFile.getName());
        sendJson(out, 200, "OK", res);
    }

    private void handleExportImage(OutputStream out, String query, String body) throws IOException {
        Map<String, String> params = parseQueryParams(query);
        String diagramName = params.get("diagram");
        String filePath = params.get("file");

        if ((filePath == null || filePath.trim().isEmpty()) && body != null && !body.trim().isEmpty()) {
            try {
                Map<String, Object> parsed = SimpleJson.parseObject(body);
                if (filePath == null || filePath.trim().isEmpty()) {
                    filePath = SimpleJson.str(parsed, "file", "");
                }
                if (diagramName == null || diagramName.trim().isEmpty()) {
                    diagramName = SimpleJson.str(parsed, "diagram", "");
                }
            } catch (Exception ignored) {}
        }

        if (filePath == null || filePath.trim().isEmpty()) {
            filePath = System.getProperty("java.io.tmpdir") + File.separator + "vp_diagram_" + System.currentTimeMillis() + ".png";
        } else if (!filePath.trim().toLowerCase().endsWith(".png")) {
            sendJson(out, 400, "Bad Request", errorMap("Export image path must end with .png"));
            return;
        }

        final File targetFile = new File(filePath.trim());
        final String reqDiagramName = diagramName;
        final Map<String, Object>[] resultHolder = createMapHolder();

        runOnEdtAndWait(new Runnable() {
            @Override
            public void run() {
                try {
                    ApplicationManager app = ApplicationManager.instance();
                    if (app == null) {
                        resultHolder[0] = errorMap("ApplicationManager instance is null");
                        return;
                    }

                    IDiagramUIModel targetDiagram = null;
                    if (reqDiagramName != null && !reqDiagramName.trim().isEmpty()
                            && app.getProjectManager() != null && app.getProjectManager().getProject() != null) {
                        IDiagramUIModel[] allDiagrams = app.getProjectManager().getProject().toDiagramArray();
                        if (allDiagrams != null) {
                            for (IDiagramUIModel d : allDiagrams) {
                                if (reqDiagramName.trim().equalsIgnoreCase(d.getName())) {
                                    targetDiagram = d;
                                    break;
                                }
                            }
                        }
                    }

                    if (targetDiagram == null && app.getDiagramManager() != null) {
                        targetDiagram = app.getDiagramManager().getActiveDiagram();
                    }
                    if (targetDiagram == null && app.getDiagramManager() != null) {
                        IDiagramUIModel[] opened = app.getDiagramManager().getOpenedDiagrams();
                        if (opened != null && opened.length > 0) {
                            targetDiagram = opened[0];
                        }
                    }
                    if (targetDiagram == null && app.getProjectManager() != null && app.getProjectManager().getProject() != null) {
                        IDiagramUIModel[] all = app.getProjectManager().getProject().toDiagramArray();
                        if (all != null && all.length > 0) {
                            targetDiagram = all[all.length - 1];
                            if (app.getDiagramManager() != null) {
                                app.getDiagramManager().openDiagram(targetDiagram);
                            }
                        }
                    }

                    if (targetDiagram == null) {
                        resultHolder[0] = errorMap("No active or opened diagram found in Visual Paradigm.");
                        return;
                    }

                    if (targetFile.getParentFile() != null && !targetFile.getParentFile().exists()) {
                        targetFile.getParentFile().mkdirs();
                    }

                    ExportDiagramAsImageOption option = new ExportDiagramAsImageOption(ExportDiagramAsImageOption.IMAGE_TYPE_PNG);
                    app.getModelConvertionManager().exportDiagramAsImage(targetDiagram, targetFile, option);

                    Map<String, Object> ok = new LinkedHashMap<String, Object>();
                    ok.put("success", Boolean.TRUE);
                    ok.put("diagram", targetDiagram.getName());
                    ok.put("image_path", targetFile.getAbsolutePath());
                    resultHolder[0] = ok;
                    showVpMessage("MCP: Exported diagram image to " + targetFile.getName());
                } catch (Throwable ex) {
                    ex.printStackTrace();
                    resultHolder[0] = errorMap(ex.getMessage());
                }
            }
        }, resultHolder);

        sendJson(out, 200, "OK", resultHolder[0]);
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object>[] createMapHolder() {
        return (Map<String, Object>[]) new Map[1];
    }

    private static void runOnEdtAndWait(Runnable task, Map<String, Object>[] resultHolder) {
        try {
            if (SwingUtilities.isEventDispatchThread()) {
                task.run();
            } else {
                SwingUtilities.invokeAndWait(task);
            }
        } catch (Exception ex) {
            resultHolder[0] = errorMap("EDT execution failed: " + ex.getMessage());
        }
        if (resultHolder[0] == null) {
            resultHolder[0] = errorMap("No response produced by Visual Paradigm task.");
        }
    }

    private static void showVpMessage(String msg) {
        try {
            ApplicationManager app = ApplicationManager.instance();
            if (app != null && app.getViewManager() != null) {
                app.getViewManager().showMessage(msg);
            }
        } catch (Throwable ignored) {}
    }

    private static Map<String, Object> errorMap(String message) {
        Map<String, Object> map = new LinkedHashMap<String, Object>();
        map.put("success", Boolean.FALSE);
        map.put("error", message != null ? message : "Unknown error");
        return map;
    }

    private static void sendJson(OutputStream out, int code, String statusText, Map<String, Object> data) throws IOException {
        sendResponse(out, code, statusText, "application/json", SimpleJson.stringify(data));
    }

    private static void sendResponse(OutputStream out, int code, String statusText, String contentType, String content) throws IOException {
        byte[] bytes = content.getBytes(StandardCharsets.UTF_8);
        String header = "HTTP/1.1 " + code + " " + statusText + "\r\n" +
                "Content-Type: " + contentType + "; charset=UTF-8\r\n" +
                "Content-Length: " + bytes.length + "\r\n" +
                "Connection: close\r\n" +
                "X-Content-Type-Options: nosniff\r\n" +
                "\r\n";
        out.write(header.getBytes(StandardCharsets.UTF_8));
        out.write(bytes);
        out.flush();
    }

    private static Map<String, String> parseQueryParams(String query) {
        Map<String, String> map = new HashMap<String, String>();
        if (query == null || query.trim().isEmpty()) {
            return map;
        }
        String[] pairs = query.split("&");
        for (String pair : pairs) {
            int idx = pair.indexOf('=');
            if (idx > 0) {
                try {
                    String key = URLDecoder.decode(pair.substring(0, idx), StandardCharsets.UTF_8.name());
                    String val = (idx < pair.length() - 1)
                            ? URLDecoder.decode(pair.substring(idx + 1), StandardCharsets.UTF_8.name())
                            : "";
                    map.put(key, val);
                } catch (Exception ignored) {}
            }
        }
        return map;
    }
}
