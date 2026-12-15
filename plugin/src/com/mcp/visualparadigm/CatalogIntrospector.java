package com.mcp.visualparadigm;

import com.vp.plugin.diagram.IDiagramTypeConstants;
import com.vp.plugin.diagram.IShapeTypeConstants;
import com.vp.plugin.model.IModelElement;
import com.vp.plugin.model.factory.IModelElementFactory;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * Live cached catalog of Visual Paradigm's official openapi.jar capabilities.
 * Serves GET /catalog without touching the Swing EDT (<5ms response).
 */
public final class CatalogIntrospector {

    private static volatile List<Map<String, Object>> cachedDiagrams = null;
    private static volatile List<Map<String, Object>> cachedElements = null;
    private static volatile List<Map<String, Object>> cachedShapes = null;

    private CatalogIntrospector() {}

    public static Map<String, Object> query(String scope, String queryText, int limit) {
        String sc = (scope == null || scope.trim().isEmpty()) ? "summary" : scope.trim().toLowerCase(Locale.ROOT);
        String q = (queryText == null) ? "" : queryText.trim().toLowerCase(Locale.ROOT);
        int maxItems = Math.max(1, Math.min(limit > 0 ? limit : 50, 200));

        Map<String, Object> res = new LinkedHashMap<String, Object>();
        res.put("success", Boolean.TRUE);
        res.put("scope", sc);

        if ("summary".equals(sc)) {
            List<Map<String, Object>> diags = getDiagrams();
            List<Map<String, Object>> elems = getElements();
            List<Map<String, Object>> shapes = getShapes();

            Map<String, Integer> byCat = new LinkedHashMap<String, Integer>();
            for (Map<String, Object> d : diags) {
                String cat = String.valueOf(d.get("category"));
                Integer cur = byCat.get(cat);
                byCat.put(cat, Integer.valueOf(cur == null ? 1 : cur.intValue() + 1));
            }
            res.put("diagram_types_count", Integer.valueOf(diags.size()));
            res.put("model_types_count", Integer.valueOf(elems.size()));
            res.put("shape_types_count", Integer.valueOf(shapes.size()));
            res.put("diagrams_by_category", byCat);
            return res;
        }

        if ("diagrams".equals(sc)) {
            List<Map<String, Object>> all = getDiagrams();
            List<Map<String, Object>> matched = filterList(all, q, maxItems);
            res.put("total", Integer.valueOf(all.size()));
            res.put("returned", Integer.valueOf(matched.size()));
            res.put("items", matched);
            return res;
        }

        if ("elements".equals(sc) || "models".equals(sc)) {
            List<Map<String, Object>> all = getElements();
            List<Map<String, Object>> matched = filterList(all, q, maxItems);
            res.put("total", Integer.valueOf(all.size()));
            res.put("returned", Integer.valueOf(matched.size()));
            res.put("items", matched);
            return res;
        }

        if ("shapes".equals(sc)) {
            List<Map<String, Object>> all = getShapes();
            List<Map<String, Object>> matched = filterList(all, q, maxItems);
            res.put("total", Integer.valueOf(all.size()));
            res.put("returned", Integer.valueOf(matched.size()));
            res.put("items", matched);
            return res;
        }

        if ("inspect_type".equals(sc) || "inspect".equals(sc)) {
            return inspectType(queryText);
        }

        res.put("success", Boolean.FALSE);
        res.put("error", "Unknown scope '" + sc + "'. Use: summary, diagrams, elements, shapes, inspect_type.");
        return res;
    }

    private static List<Map<String, Object>> getDiagrams() {
        if (cachedDiagrams == null) {
            synchronized (CatalogIntrospector.class) {
                if (cachedDiagrams == null) {
                    List<Map<String, Object>> list = new ArrayList<Map<String, Object>>();
                    Set<String> seen = new LinkedHashSet<String>();
                    for (Field f : IDiagramTypeConstants.class.getFields()) {
                        if (Modifier.isStatic(f.getModifiers()) && f.getType() == String.class
                                && f.getName().startsWith("DIAGRAM_TYPE_")) {
                            try {
                                String val = (String) f.get(null);
                                if (val != null && seen.add(val)) {
                                    Map<String, Object> item = new LinkedHashMap<String, Object>();
                                    item.put("type", val);
                                    item.put("constant", f.getName());
                                    item.put("category", classifyDiagram(val));
                                    list.add(item);
                                }
                            } catch (Throwable ignored) {}
                        }
                    }
                    Collections.sort(list, new Comparator<Map<String, Object>>() {
                        @Override
                        public int compare(Map<String, Object> a, Map<String, Object> b) {
                            return String.valueOf(a.get("type")).compareToIgnoreCase(String.valueOf(b.get("type")));
                        }
                    });
                    cachedDiagrams = list;
                }
            }
        }
        return cachedDiagrams;
    }

    private static List<Map<String, Object>> getElements() {
        if (cachedElements == null) {
            synchronized (CatalogIntrospector.class) {
                if (cachedElements == null) {
                    List<Map<String, Object>> list = new ArrayList<Map<String, Object>>();
                    Set<String> seen = new LinkedHashSet<String>();
                    for (Method m : IModelElementFactory.class.getMethods()) {
                        String name = m.getName();
                        if (name.startsWith("create") && name.length() > 6
                                && m.getParameterTypes().length == 0
                                && IModelElement.class.isAssignableFrom(m.getReturnType())) {
                            String typeName = name.substring(6);
                            if (seen.add(typeName)) {
                                Map<String, Object> item = new LinkedHashMap<String, Object>();
                                item.put("model_type", typeName);
                                item.put("factory_method", name);
                                item.put("interface", m.getReturnType().getSimpleName());
                                list.add(item);
                            }
                        }
                    }
                    Collections.sort(list, new Comparator<Map<String, Object>>() {
                        @Override
                        public int compare(Map<String, Object> a, Map<String, Object> b) {
                            return String.valueOf(a.get("model_type")).compareToIgnoreCase(String.valueOf(b.get("model_type")));
                        }
                    });
                    cachedElements = list;
                }
            }
        }
        return cachedElements;
    }

    private static List<Map<String, Object>> getShapes() {
        if (cachedShapes == null) {
            synchronized (CatalogIntrospector.class) {
                if (cachedShapes == null) {
                    List<Map<String, Object>> list = new ArrayList<Map<String, Object>>();
                    Set<String> seen = new LinkedHashSet<String>();
                    for (Field f : IShapeTypeConstants.class.getFields()) {
                        if (Modifier.isStatic(f.getModifiers()) && f.getType() == String.class
                                && f.getName().startsWith("SHAPE_TYPE_")) {
                            try {
                                String val = (String) f.get(null);
                                if (val != null && seen.add(val)) {
                                    Map<String, Object> item = new LinkedHashMap<String, Object>();
                                    item.put("shape_type", val);
                                    item.put("constant", f.getName());
                                    list.add(item);
                                }
                            } catch (Throwable ignored) {}
                        }
                    }
                    Collections.sort(list, new Comparator<Map<String, Object>>() {
                        @Override
                        public int compare(Map<String, Object> a, Map<String, Object> b) {
                            return String.valueOf(a.get("shape_type")).compareToIgnoreCase(String.valueOf(b.get("shape_type")));
                        }
                    });
                    cachedShapes = list;
                }
            }
        }
        return cachedShapes;
    }

    private static Map<String, Object> inspectType(String rawName) {
        Map<String, Object> res = new LinkedHashMap<String, Object>();
        if (rawName == null || rawName.trim().isEmpty()) {
            res.put("success", Boolean.FALSE);
            res.put("error", "Provide query=<TypeName> (e.g. DBTable, DBColumn, Class, State2, CombinedFragment, TimingFrame).");
            return res;
        }

        String norm = UniversalModelEngine.normalizeKey(rawName);
        Class<?> modelClass = null;
        String matchedType = null;

        for (Method m : IModelElementFactory.class.getMethods()) {
            String mn = m.getName();
            if (mn.startsWith("create") && mn.length() > 6 && m.getParameterTypes().length == 0
                    && IModelElement.class.isAssignableFrom(m.getReturnType())) {
                String t = mn.substring(6);
                if (UniversalModelEngine.normalizeKey(t).equals(norm)
                        || UniversalModelEngine.normalizeKey(m.getReturnType().getSimpleName()).equals(norm)) {
                    modelClass = m.getReturnType();
                    matchedType = t;
                    break;
                }
            }
        }
        if (modelClass == null) {
            // Try direct class lookup (e.g. IClass, IClassUIModel, IDBTableUIModel)
            String[] pkgs = new String[] {
                    "com.vp.plugin.model.",
                    "com.vp.plugin.diagram.shape.",
                    "com.vp.plugin.diagram.connector.",
                    "com.vp.plugin.diagram."
            };
            String trimmed = rawName.trim();
            for (String p : pkgs) {
                try {
                    modelClass = Class.forName(p + (trimmed.startsWith("I") ? trimmed : ("I" + trimmed)));
                    matchedType = trimmed;
                    break;
                } catch (ClassNotFoundException ignored) {}
            }
        }

        if (modelClass == null) {
            res.put("success", Boolean.FALSE);
            res.put("error", "Type '" + rawName + "' not found in Visual Paradigm OpenAPI.");
            return res;
        }

        res.put("success", Boolean.TRUE);
        res.put("scope", "inspect_type");
        res.put("type", matchedType);
        res.put("interface", modelClass.getName());
        res.put("vp_properties", extractSetters(modelClass));
        res.put("child_creators", extractChildCreators(modelClass));
        res.put("constants", extractConstants(modelClass));

        // Also inspect matching shape/connector UI interface if present
        Class<?> uiClass = findUiInterface(matchedType, modelClass.getSimpleName());
        if (uiClass != null && uiClass != modelClass) {
            res.put("ui_interface", uiClass.getName());
            res.put("ui_properties", extractSetters(uiClass));
            Map<String, Object> uiConsts = extractConstants(uiClass);
            if (!uiConsts.isEmpty()) {
                res.put("ui_constants", uiConsts);
            }
        }
        return res;
    }

    private static Class<?> findUiInterface(String typeName, String simpleIface) {
        String base = simpleIface.startsWith("I") ? simpleIface.substring(1) : typeName;
        String[] candidates = new String[] {
                "com.vp.plugin.diagram.shape.I" + typeName + "UIModel",
                "com.vp.plugin.diagram.shape.I" + base + "UIModel",
                "com.vp.plugin.diagram.connector.I" + typeName + "UIModel",
                "com.vp.plugin.diagram.connector.I" + base + "UIModel"
        };
        for (String c : candidates) {
            try { return Class.forName(c); } catch (ClassNotFoundException ignored) {}
        }
        return null;
    }

    private static Map<String, String> extractSetters(Class<?> cls) {
        Map<String, String> props = new LinkedHashMap<String, String>();
        List<Method> sorted = new ArrayList<Method>();
        for (Method m : cls.getMethods()) {
            if (m.getName().startsWith("set") && m.getName().length() > 3 && m.getParameterTypes().length == 1) {
                sorted.add(m);
            }
        }
        Collections.sort(sorted, new Comparator<Method>() {
            @Override
            public int compare(Method a, Method b) {
                return a.getName().compareTo(b.getName());
            }
        });
        for (Method m : sorted) {
            String raw = m.getName().substring(3);
            String prop = Character.toLowerCase(raw.charAt(0)) + raw.substring(1);
            String typeName = m.getParameterTypes()[0].getSimpleName();
            if (!props.containsKey(prop)) {
                props.put(prop, typeName);
            }
        }
        return props;
    }

    private static List<String> extractChildCreators(Class<?> cls) {
        Set<String> set = new LinkedHashSet<String>();
        for (Method m : cls.getMethods()) {
            if (m.getName().startsWith("create") && m.getName().length() > 6 && m.getParameterTypes().length == 0) {
                set.add(m.getName().substring(6));
            }
        }
        List<String> out = new ArrayList<String>(set);
        Collections.sort(out);
        return out;
    }

    private static Map<String, Object> extractConstants(Class<?> cls) {
        Map<String, Object> map = new LinkedHashMap<String, Object>();
        Field[] fields = cls.getDeclaredFields();
        int count = 0;
        for (Field f : fields) {
            if (count >= 40) break;
            if (Modifier.isStatic(f.getModifiers()) && Modifier.isFinal(f.getModifiers())) {
                String fn = f.getName();
                if (fn.startsWith("PROP_") || fn.startsWith("PROPERTY_")) continue;
                try {
                    Object v = f.get(null);
                    if (v instanceof Integer || v instanceof String) {
                        map.put(fn, v);
                        count++;
                    }
                } catch (Throwable ignored) {}
            }
        }
        return map;
    }

    private static List<Map<String, Object>> filterList(List<Map<String, Object>> source, String q, int limit) {
        List<Map<String, Object>> out = new ArrayList<Map<String, Object>>();
        for (Map<String, Object> item : source) {
            if (!q.isEmpty()) {
                boolean hit = false;
                for (Object v : item.values()) {
                    if (v != null && String.valueOf(v).toLowerCase(Locale.ROOT).contains(q)) {
                        hit = true;
                        break;
                    }
                }
                if (!hit) continue;
            }
            out.add(item);
            if (out.size() >= limit) break;
        }
        return out;
    }

    private static String classifyDiagram(String type) {
        String low = type.toLowerCase(Locale.ROOT);
        if (low.equals("classdiagram") || low.equals("objectdiagram") || low.equals("componentdiagram")
                || low.equals("compositestructurediagram") || low.equals("deploymentdiagram")
                || low.equals("packagediagram") || low.equals("profilediagram")
                || low.equals("usecasediagram") || low.equals("activitydiagram")
                || low.equals("statediagram") || low.equals("interactiondiagram")
                || low.equals("communicationdiagram") || low.equals("interactionoverviewdiagram")
                || low.equals("timingdiagram")) {
            return "UML";
        }
        if (low.equals("erdiagram") || low.equals("ormdiagram")) return "ERD";
        if (low.contains("dataflow") || low.equals("crccarddiagram") || low.contains("textual") || low.contains("soaml")) return "SystemDesign";
        if (low.contains("businessprocess") || low.contains("bpmn") || low.contains("epc") || low.contains("processmap")) return "BPMN";
        if (low.contains("archimate") || low.contains("togaf") || low.contains("organization") || low.contains("zachman")) return "Enterprise";
        if (low.contains("blockdefinition") || low.contains("internalblock") || low.contains("requirement") || low.contains("parametric")) return "SysML";
        if (low.startsWith("wf") || low.contains("wireframe") || low.contains("storyboard")) return "UX";
        if (low.contains("pert") || low.contains("gantt") || low.contains("wbs") || low.contains("roadmap") || low.contains("mindmap")) return "PM";
        return "Other";
    }
}
