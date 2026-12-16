package com.mcp.visualparadigm;

import com.vp.plugin.ApplicationManager;
import com.vp.plugin.DiagramManager;
import com.vp.plugin.diagram.IConnectorUIModel;
import com.vp.plugin.diagram.IDiagramElement;
import com.vp.plugin.diagram.IDiagramUIModel;
import com.vp.plugin.diagram.IShapeUIModel;
import com.vp.plugin.model.IModelElement;
import com.vp.plugin.model.IProject;
import com.vp.plugin.model.IRelationship;
import com.vp.plugin.model.IStereotype;
import com.vp.plugin.model.ITaggedValue;
import com.vp.plugin.model.ITaggedValueContainer;
import com.vp.plugin.model.factory.IModelElementFactory;
import com.vp.plugin.model.property.IModelProperty;

import java.awt.Color;
import java.awt.Image;
import java.awt.Point;
import java.io.File;
import javax.imageio.ImageIO;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Universal reflection-backed Visual Paradigm model engine.
 * Supports creating any of the 1,318 model types in IModelElementFactory,
 * applying stereotypes, tagged values, arbitrary vp_properties, raw_elements,
 * raw_connectors, and live in-place patching on open diagrams.
 */
public final class UniversalModelEngine {

    private static volatile Map<String, Method> factoryCache = null;

    private UniversalModelEngine() {}

    private static Map<String, Method> getFactoryCache() {
        if (factoryCache == null) {
            synchronized (UniversalModelEngine.class) {
                if (factoryCache == null) {
                    Map<String, Method> map = new HashMap<String, Method>();
                    Method[] methods = IModelElementFactory.class.getMethods();
                    for (Method m : methods) {
                        String name = m.getName();
                        if (name.startsWith("create") && name.length() > 6
                                && m.getParameterTypes().length == 0
                                && IModelElement.class.isAssignableFrom(m.getReturnType())) {
                            String rawType = name.substring(6);
                            map.put(normalizeKey(rawType), m);
                            map.put(rawType.toLowerCase(Locale.ROOT), m);
                        }
                    }
                    // Also index MODEL_TYPE_* constants -> matching create<Type>() method
                    Field[] fields = IModelElementFactory.class.getFields();
                    for (Field f : fields) {
                        if (Modifier.isStatic(f.getModifiers()) && f.getName().startsWith("MODEL_TYPE_") && f.getType() == String.class) {
                            try {
                                String val = (String) f.get(null);
                                if (val != null) {
                                    String normVal = normalizeKey(val);
                                    Method m = map.get(normVal);
                                    if (m != null) {
                                        map.put(normalizeKey(f.getName().substring("MODEL_TYPE_".length())), m);
                                    }
                                }
                            } catch (Throwable ignored) {}
                        }
                    }
                    factoryCache = map;
                }
            }
        }
        return factoryCache;
    }

    public static String normalizeKey(String raw) {
        if (raw == null) return "";
        StringBuilder sb = new StringBuilder(raw.length());
        for (int i = 0; i < raw.length(); i++) {
            char c = raw.charAt(i);
            if (Character.isLetterOrDigit(c)) {
                sb.append(Character.toLowerCase(c));
            }
        }
        return sb.toString();
    }

    public static IModelElement createModelElement(String vpModelType, List<String> warnings) {
        if (vpModelType == null || vpModelType.trim().isEmpty()) {
            addWarning(warnings, "Empty vp_model_type");
            return null;
        }
        String key = normalizeKey(vpModelType);
        Method m = getFactoryCache().get(key);
        if (m == null) {
            // Try common VP suffixes (e.g. State -> State2, Transition -> Transition2)
            m = getFactoryCache().get(key + "2");
        }
        if (m == null) {
            addWarning(warnings, "Unknown VP model type '" + vpModelType + "'. Use vp_catalog(scope='elements', query='...') to find exact names.");
            return null;
        }
        try {
            Object obj = m.invoke(IModelElementFactory.instance());
            if (obj instanceof IModelElement) {
                return (IModelElement) obj;
            }
        } catch (Throwable ex) {
            addWarning(warnings, "Failed to create '" + vpModelType + "': " + ex.getMessage());
        }
        return null;
    }

    /**
     * Apply documentation, stereotypes, tagged values, and arbitrary vp_properties to any IModelElement.
     */
    @SuppressWarnings("unchecked")
    public static void applyMetadataAndProperties(IModelElement model, Map<String, Object> spec, List<String> warnings) {
        if (model == null || spec == null || spec.isEmpty()) return;

        // Documentation
        String doc = SimpleJson.str(spec, "description", SimpleJson.str(spec, "documentation", ""));
        if (!doc.isEmpty()) {
            try { model.setDocumentation(doc); } catch (Throwable ignored) {}
        }
        String htmlDoc = SimpleJson.str(spec, "html_documentation", "");
        if (!htmlDoc.isEmpty()) {
            try { model.setHTMLDocumentation(htmlDoc); } catch (Throwable ignored) {}
        }

        // Stereotypes
        Object stRaw = spec.get("stereotypes");
        if (stRaw == null && spec.containsKey("stereotype")) {
            stRaw = spec.get("stereotype");
        }
        if (stRaw instanceof List) {
            for (Object item : (List<Object>) stRaw) {
                addStereotypeSafe(model, item != null ? String.valueOf(item) : "");
            }
        } else if (stRaw instanceof String) {
            String s = ((String) stRaw).trim();
            if (!s.isEmpty()) {
                for (String part : s.split(",")) {
                    addStereotypeSafe(model, part);
                }
            }
        }

        // Tagged Values
        Map<String, Object> tvMap = SimpleJson.map(spec, "tagged_values");
        if (tvMap != null && !tvMap.isEmpty()) {
            applyTaggedValues(model, tvMap, warnings);
        }

        // Arbitrary VP model properties
        Map<String, Object> vpProps = SimpleJson.map(spec, "vp_properties");
        if (vpProps != null && !vpProps.isEmpty()) {
            for (Map.Entry<String, Object> e : vpProps.entrySet()) {
                applyModelProperty(model, e.getKey(), e.getValue(), warnings);
            }
        }
    }

    public static void addStereotypeSafe(IModelElement model, String stereotype) {
        if (model == null || stereotype == null) return;
        String clean = stereotype.trim();
        if (clean.startsWith("<<") && clean.endsWith(">>") && clean.length() > 4) {
            clean = clean.substring(2, clean.length() - 2).trim();
        }
        if (clean.isEmpty()) return;
        try {
            if (!model.hasStereotype(clean)) {
                model.addStereotype(clean);
            }
        } catch (Throwable ignored) {}
    }

    public static void applyTaggedValues(IModelElement model, Map<String, Object> values, List<String> warnings) {
        if (model == null || values == null || values.isEmpty()) return;
        try {
            ITaggedValueContainer container = model.getTaggedValues();
            if (container == null) {
                container = IModelElementFactory.instance().createTaggedValueContainer();
                model.setTaggedValues(container);
            }
            for (Map.Entry<String, Object> e : values.entrySet()) {
                String tagName = e.getKey();
                Object val = e.getValue();
                if (tagName == null || tagName.trim().isEmpty()) continue;
                tagName = tagName.trim();

                ITaggedValue tv = container.getTaggedValueByName(tagName);
                if (tv == null) {
                    tv = container.createTaggedValue();
                    tv.setName(tagName);
                }
                if (val instanceof Boolean) {
                    tv.setType(ITaggedValue.TYPE_BOOLEAN);
                    tv.setValue(((Boolean) val).booleanValue());
                } else if (val instanceof Integer || val instanceof Long) {
                    tv.setType(ITaggedValue.TYPE_INTEGER);
                    tv.setValue(((Number) val).intValue());
                } else if (val instanceof Number) {
                    tv.setType(ITaggedValue.TYPE_FLOATING_POINT_NUMBER);
                    tv.setValue(((Number) val).floatValue());
                } else {
                    tv.setType(ITaggedValue.TYPE_TEXT);
                    tv.setValue(val != null ? String.valueOf(val) : "");
                }
            }
        } catch (Throwable ex) {
            addWarning(warnings, "tagged_values on '" + safeName(model) + "': " + ex.getMessage());
        }
    }

    public static void applyModelProperty(IModelElement model, String propName, Object val, List<String> warnings) {
        if (model == null || propName == null || propName.trim().isEmpty()) return;
        String camel = StyleEngine.snakeToCamel(propName.trim());
        String setter = "set" + Character.toUpperCase(camel.charAt(0)) + camel.substring(1);

        if (invokeFlexibleSetter(model, setter, val)) {
            return;
        }
        try {
            IModelProperty mp = model.getModelPropertyByName(camel);
            if (mp == null && !camel.equals(propName)) {
                mp = model.getModelPropertyByName(propName);
            }
            if (mp != null) {
                if (val instanceof Boolean) {
                    mp.setValue(((Boolean) val).booleanValue());
                } else if (val instanceof Integer) {
                    mp.setValue(((Integer) val).intValue());
                } else if (val instanceof Long) {
                    mp.setValue(((Long) val).longValue());
                } else if (val instanceof Number) {
                    mp.setValue(((Number) val).doubleValue());
                } else {
                    mp.setValue(val != null ? String.valueOf(val) : null);
                }
                return;
            }
        } catch (Throwable ex) {
            addWarning(warnings, "vp_property '" + propName + "' on " + model.getModelType() + ": " + ex.getMessage());
            return;
        }
        addWarning(warnings, "Unsupported vp_property '" + propName + "' on " + model.getModelType());
    }

    /**
     * Invoke a single-argument setter on target via reflection with safe type coercion
     * (boolean, int, long, float, double, String, String[], Color, Enum, or static int constant).
     */
    @SuppressWarnings("unchecked")
    public static boolean invokeFlexibleSetter(Object target, String methodName, Object value) {
        if (target == null || methodName == null) return false;
        Method[] methods = target.getClass().getMethods();
        Method best = null;
        Object converted = null;

        for (Method m : methods) {
            if (!m.getName().equalsIgnoreCase(methodName)) continue;
            Class<?>[] pts = m.getParameterTypes();
            if (pts.length != 1) continue;
            Class<?> pt = pts[0];

            Object c = coerceValue(target.getClass(), pt, value);
            if (c != COERCE_FAILED) {
                best = m;
                converted = c;
                if (value != null && pt.isAssignableFrom(value.getClass())) {
                    break; // exact match
                }
            }
        }
        if (best != null) {
            try {
                best.invoke(target, converted);
                return true;
            } catch (Throwable ignored) {}
        }
        return false;
    }

    private static final Object COERCE_FAILED = new Object();

    @SuppressWarnings({"unchecked", "rawtypes"})
    private static Object coerceValue(Class<?> ownerClass, Class<?> targetType, Object val) {
        if (val == null) {
            return targetType.isPrimitive() ? COERCE_FAILED : null;
        }
        if (targetType.isAssignableFrom(val.getClass())) {
            return val;
        }
        if (targetType == boolean.class || targetType == Boolean.class) {
            if (val instanceof Boolean) return val;
            if (val instanceof Number) return Boolean.valueOf(((Number) val).intValue() != 0);
            String s = String.valueOf(val).trim().toLowerCase(Locale.ROOT);
            if ("true".equals(s) || "yes".equals(s) || "1".equals(s)) return Boolean.TRUE;
            if ("false".equals(s) || "no".equals(s) || "0".equals(s)) return Boolean.FALSE;
            return COERCE_FAILED;
        }
        if (targetType == int.class || targetType == Integer.class) {
            if (val instanceof Number) return Integer.valueOf(((Number) val).intValue());
            if (val instanceof Boolean) return Integer.valueOf(((Boolean) val).booleanValue() ? 1 : 0);
            String s = String.valueOf(val).trim();
            try { return Integer.valueOf(Integer.parseInt(s)); } catch (NumberFormatException ignored) {}
            Integer namedConst = resolveStaticIntConstant(ownerClass, s);
            return namedConst != null ? namedConst : COERCE_FAILED;
        }
        if (targetType == long.class || targetType == Long.class) {
            if (val instanceof Number) return Long.valueOf(((Number) val).longValue());
            try { return Long.valueOf(Long.parseLong(String.valueOf(val).trim())); } catch (NumberFormatException ignored) { return COERCE_FAILED; }
        }
        if (targetType == float.class || targetType == Float.class) {
            if (val instanceof Number) return Float.valueOf(((Number) val).floatValue());
            try { return Float.valueOf(Float.parseFloat(String.valueOf(val).trim())); } catch (NumberFormatException ignored) { return COERCE_FAILED; }
        }
        if (targetType == double.class || targetType == Double.class) {
            if (val instanceof Number) return Double.valueOf(((Number) val).doubleValue());
            try { return Double.valueOf(Double.parseDouble(String.valueOf(val).trim())); } catch (NumberFormatException ignored) { return COERCE_FAILED; }
        }
        if (targetType == String.class) {
            return String.valueOf(val);
        }
        if (targetType == String[].class && val instanceof List) {
            List<?> list = (List<?>) val;
            String[] arr = new String[list.size()];
            for (int i = 0; i < list.size(); i++) {
                arr[i] = list.get(i) != null ? String.valueOf(list.get(i)) : "";
            }
            return arr;
        }
        if (targetType == Color.class) {
            Color c = StyleEngine.parseColor(val);
            return c != null ? c : COERCE_FAILED;
        }
        if (targetType == Image.class && val instanceof String) {
            String path = ((String) val).trim();
            if (!path.isEmpty()) {
                try {
                    File imgFile = new File(path);
                    if (imgFile.isFile()) {
                        Image img = ImageIO.read(imgFile);
                        if (img != null) return img;
                    }
                } catch (Throwable ignored) {}
            }
            return COERCE_FAILED;
        }
        if (targetType == Point[].class && val instanceof List) {
            List<?> list = (List<?>) val;
            List<Point> pts = new ArrayList<Point>();
            for (Object item : list) {
                if (item instanceof List && ((List<?>) item).size() >= 2) {
                    Object xv = ((List<?>) item).get(0);
                    Object yv = ((List<?>) item).get(1);
                    if (xv instanceof Number && yv instanceof Number) {
                        pts.add(new Point(((Number) xv).intValue(), ((Number) yv).intValue()));
                    }
                } else if (item instanceof Map) {
                    Map<?, ?> pm = (Map<?, ?>) item;
                    Object xv = pm.get("x");
                    Object yv = pm.get("y");
                    if (xv instanceof Number && yv instanceof Number) {
                        pts.add(new Point(((Number) xv).intValue(), ((Number) yv).intValue()));
                    }
                }
            }
            if (!pts.isEmpty()) {
                return pts.toArray(new Point[pts.size()]);
            }
            return COERCE_FAILED;
        }
        if (targetType.isEnum()) {
            String s = String.valueOf(val).trim();
            Object[] constants = targetType.getEnumConstants();
            if (constants != null) {
                for (Object ec : constants) {
                    if (((Enum) ec).name().equalsIgnoreCase(s)) return ec;
                }
            }
            return COERCE_FAILED;
        }
        return COERCE_FAILED;
    }

    private static Integer resolveStaticIntConstant(Class<?> cls, String constName) {
        if (cls == null || constName == null || constName.isEmpty()) return null;
        String targetNorm = normalizeKey(constName);
        for (Field f : cls.getFields()) {
            if (Modifier.isStatic(f.getModifiers()) && f.getType() == int.class) {
                String fn = f.getName();
                if (fn.equalsIgnoreCase(constName) || normalizeKey(fn).equals(targetNorm)
                        || normalizeKey(fn).endsWith(targetNorm)) {
                    try {
                        return Integer.valueOf(f.getInt(null));
                    } catch (Throwable ignored) {}
                }
            }
        }
        return null;
    }

    /**
     * Read stereotypes, tagged values, and documentation from any IModelElement for inspect_project().
     */
    public static void readModelMetadata(IModelElement model, Map<String, Object> out) {
        if (model == null || out == null) return;
        try {
            IStereotype[] sts = model.toStereotypeModelArray();
            if (sts != null && sts.length > 0) {
                List<String> names = new ArrayList<String>();
                for (IStereotype st : sts) {
                    if (st != null && st.getName() != null && !st.getName().trim().isEmpty()) {
                        names.add(st.getName().trim());
                    }
                }
                if (!names.isEmpty()) out.put("stereotypes", names);
            }
        } catch (Throwable ignored) {}

        try {
            ITaggedValueContainer tvc = model.getTaggedValues();
            if (tvc != null && tvc.taggedValueCount() > 0) {
                Map<String, Object> tvOut = new LinkedHashMap<String, Object>();
                ITaggedValue[] arr = tvc.toTaggedValueArray();
                if (arr != null) {
                    for (ITaggedValue tv : arr) {
                        if (tv == null || tv.getName() == null) continue;
                        Object v = tv.getValueAsString();
                        if (v == null) v = tv.getValue();
                        tvOut.put(tv.getName(), v != null ? String.valueOf(v) : "");
                    }
                }
                if (!tvOut.isEmpty()) out.put("tagged_values", tvOut);
            }
        } catch (Throwable ignored) {}

        try {
            String doc = model.getDocumentation();
            if (doc != null && !doc.trim().isEmpty()) {
                out.put("description", doc.trim());
            }
        } catch (Throwable ignored) {}
    }

    /**
     * Render universal raw_elements and raw_connectors of any VP type onto any diagram.
     */
    public static void renderRawElementsAndConnectors(
            DiagramManager dm,
            IDiagramUIModel diagram,
            Map<String, Object> spec,
            Map<String, IModelElement> modelById,
            Map<String, IShapeUIModel> shapeById,
            Map<String, String> parentById,
            int defaultConnStyle,
            List<String> warnings
    ) {
        List<Map<String, Object>> rawElems = SimpleJson.listOfMaps(spec, "raw_elements");
        int autoX = 80;
        int autoY = 80;
        for (Map<String, Object> item : rawElems) {
            String id = SimpleJson.str(item, "id", "");
            String modelType = SimpleJson.str(item, "vp_model_type", SimpleJson.str(item, "model_type", ""));
            String shapeType = SimpleJson.str(item, "vp_shape_type", SimpleJson.str(item, "shape_type", ""));
            String name = SimpleJson.str(item, "name", "");
            String parentId = SimpleJson.str(item, "parent_id", "");

            IModelElement model = null;
            IDiagramElement diagEl = null;

            if (!modelType.isEmpty()) {
                model = createModelElement(modelType, warnings);
                if (model == null) continue;
                if (!name.isEmpty()) {
                    try { model.setName(name); } catch (Throwable ignored) {}
                }
                applyMetadataAndProperties(model, item, warnings);

                // Optional child sub-elements (e.g. DBTrigger/DBIndex/Slot/Attribute under parent model)
                attachChildren(model, SimpleJson.listOfMaps(item, "children"), warnings);

                if (!parentId.isEmpty() && modelById.containsKey(parentId)) {
                    try { modelById.get(parentId).addChild(model); } catch (Throwable ignored) {}
                }

                boolean createShape = SimpleJson.bool(item, "create_shape", true);
                if (createShape) {
                    try {
                        diagEl = dm.createDiagramElement(diagram, model);
                    } catch (Throwable ex) {
                        addWarning(warnings, "createDiagramElement(" + modelType + "): " + ex.getMessage());
                    }
                }
            } else if (!shapeType.isEmpty()) {
                try {
                    diagEl = dm.createDiagramElement(diagram, shapeType);
                    if (diagEl != null && diagEl.getMetaModelElement() != null) {
                        model = diagEl.getMetaModelElement();
                        if (!name.isEmpty()) model.setName(name);
                        applyMetadataAndProperties(model, item, warnings);
                    }
                } catch (Throwable ex) {
                    addWarning(warnings, "createDiagramElement(shape=" + shapeType + "): " + ex.getMessage());
                }
            }

            String keyId = !id.isEmpty() ? id : name;
            if (model != null && !keyId.isEmpty()) {
                modelById.put(keyId, model);
            }

            if (diagEl instanceof IShapeUIModel) {
                IShapeUIModel shape = (IShapeUIModel) diagEl;
                int x = SimpleJson.num(item, "x", autoX);
                int y = SimpleJson.num(item, "y", autoY);
                int w = SimpleJson.num(item, "w", 160);
                int h = SimpleJson.num(item, "h", 80);
                autoX += 200;
                if (autoX > 900) { autoX = 80; autoY += 140; }

                shape.setBounds(x, y, Math.max(20, w), Math.max(20, h));
                try {
                    shape.setRequestResetCaption(true);
                    shape.setRequestResetCaptionSize(true);
                } catch (Throwable ignored) {}
                if (!item.containsKey("w") && !item.containsKey("h")) {
                    try { shape.fitSize(); } catch (Throwable ignored) {}
                }

                if (!parentId.isEmpty() && shapeById.containsKey(parentId)) {
                    try { shapeById.get(parentId).addChild(shape); } catch (Throwable ignored) {}
                    if (!keyId.isEmpty()) parentById.put(keyId, parentId);
                }

                Map<String, Object> style = SimpleJson.map(item, "style");
                if (style != null) {
                    StyleEngine.applyElementStyle(shape, style, warnings);
                }
                if (!keyId.isEmpty()) {
                    shapeById.put(keyId, shape);
                }
            }
        }

        // Raw connectors
        List<Map<String, Object>> rawConns = SimpleJson.listOfMaps(spec, "raw_connectors");
        for (Map<String, Object> c : rawConns) {
            String srcId = SimpleJson.str(c, "source_id", SimpleJson.str(c, "from", ""));
            String tgtId = SimpleJson.str(c, "target_id", SimpleJson.str(c, "to", ""));
            IShapeUIModel fromShape = shapeById.get(srcId);
            IShapeUIModel toShape = shapeById.get(tgtId);
            if (fromShape == null || toShape == null) {
                addWarning(warnings, "raw_connector skipped: missing shape for '" + srcId + "' -> '" + tgtId + "'");
                continue;
            }

            String modelType = SimpleJson.str(c, "vp_model_type", SimpleJson.str(c, "model_type", ""));
            String shapeType = SimpleJson.str(c, "vp_shape_type", SimpleJson.str(c, "shape_type", ""));
            String name = SimpleJson.str(c, "name", SimpleJson.str(c, "label", ""));

            IDiagramElement connEl = null;
            IModelElement relModel = null;

            if (!modelType.isEmpty()) {
                relModel = createModelElement(modelType, warnings);
                if (relModel != null) {
                    if (!name.isEmpty()) {
                        try { relModel.setName(name); } catch (Throwable ignored) {}
                    }
                    if (relModel instanceof IRelationship) {
                        IModelElement fromM = fromShape.getMetaModelElement();
                        IModelElement toM = toShape.getMetaModelElement();
                        if (fromM != null) ((IRelationship) relModel).setFrom(fromM);
                        if (toM != null) ((IRelationship) relModel).setTo(toM);
                    }
                    applyMetadataAndProperties(relModel, c, warnings);
                    try {
                        connEl = dm.createConnector(diagram, relModel, fromShape, toShape, null);
                    } catch (Throwable ex) {
                        addWarning(warnings, "createConnector(" + modelType + "): " + ex.getMessage());
                    }
                }
            } else if (!shapeType.isEmpty()) {
                try {
                    connEl = dm.createConnector(diagram, shapeType, fromShape, toShape, null);
                    if (connEl != null && connEl.getMetaModelElement() != null) {
                        relModel = connEl.getMetaModelElement();
                        if (!name.isEmpty()) relModel.setName(name);
                        applyMetadataAndProperties(relModel, c, warnings);
                    }
                } catch (Throwable ex) {
                    addWarning(warnings, "createConnector(shape=" + shapeType + "): " + ex.getMessage());
                }
            }

            if (connEl instanceof IConnectorUIModel) {
                IConnectorUIModel conn = (IConnectorUIModel) connEl;
                try {
                    conn.setConnectorStyle(defaultConnStyle);
                    conn.setConnectorLineJumps(IConnectorUIModel.CLJ_ARC);
                    if (!name.isEmpty()) {
                        conn.setShowConnectorName(IDiagramUIModel.SHOW_CONNECTOR_NAME_YES);
                    }
                    conn.setRequestResetCaption(true);
                    conn.setRequestResetCaptionSize(true);
                } catch (Throwable ignored) {}
                Map<String, Object> style = SimpleJson.map(c, "style");
                if (style != null) {
                    StyleEngine.applyElementStyle(conn, style, warnings);
                }
            }
        }
    }

    private static void attachChildren(IModelElement parent, List<Map<String, Object>> children, List<String> warnings) {
        if (parent == null || children == null || children.isEmpty()) return;
        for (Map<String, Object> ch : children) {
            String cType = SimpleJson.str(ch, "vp_model_type", SimpleJson.str(ch, "model_type", ""));
            String cName = SimpleJson.str(ch, "name", "");
            if (cType.isEmpty()) continue;

            IModelElement child = null;
            // First try parent.create<Type>() if it exists (e.g. IDBTable.createDBColumn / createDBIndex)
            String norm = normalizeKey(cType);
            for (Method m : parent.getClass().getMethods()) {
                if (m.getParameterTypes().length == 0 && m.getName().startsWith("create")
                        && IModelElement.class.isAssignableFrom(m.getReturnType())
                        && normalizeKey(m.getName().substring(6)).equals(norm)) {
                    try {
                        child = (IModelElement) m.invoke(parent);
                        break;
                    } catch (Throwable ignored) {}
                }
            }
            if (child == null) {
                child = createModelElement(cType, warnings);
                if (child != null) {
                    try { parent.addChild(child); } catch (Throwable ignored) {}
                }
            }
            if (child != null) {
                if (!cName.isEmpty()) {
                    try { child.setName(cName); } catch (Throwable ignored) {}
                }
                applyMetadataAndProperties(child, ch, warnings);
                attachChildren(child, SimpleJson.listOfMaps(ch, "children"), warnings);
            }
        }
    }

    /**
     * Live in-place patch on an open Visual Paradigm diagram (POST /patch) without redrawing.
     * Supports operations: set_style, set_diagram_style, set_property, add_stereotype,
     * remove_stereotype, set_tagged_value, add_element, add_connector, delete_element.
     */
    public static Map<String, Object> applyLivePatch(Map<String, Object> payload) {
        Map<String, Object> response = new LinkedHashMap<String, Object>();
        ApplicationManager app = ApplicationManager.instance();
        if (app == null || app.getDiagramManager() == null) {
            response.put("success", Boolean.FALSE);
            response.put("error", "Visual Paradigm DiagramManager is unavailable.");
            return response;
        }
        DiagramManager dm = app.getDiagramManager();
        String diagName = SimpleJson.str(payload, "diagram", "");
        IDiagramUIModel diagram = findTargetDiagram(app, diagName);
        if (diagram == null) {
            response.put("success", Boolean.FALSE);
            response.put("error", "No matching or active diagram found in Visual Paradigm.");
            return response;
        }

        List<Map<String, Object>> ops = SimpleJson.listOfMaps(payload, "operations");
        List<String> applied = new ArrayList<String>();
        List<String> warnings = new ArrayList<String>();

        for (Map<String, Object> op : ops) {
            String action = SimpleJson.str(op, "op", "").trim().toLowerCase(Locale.ROOT);
            if ("set_diagram_style".equals(action)) {
                Map<String, Object> st = SimpleJson.map(op, "style");
                if (st != null) {
                    StyleEngine.applyDiagramStyle(diagram, st, warnings);
                    applied.add("set_diagram_style(" + diagram.getName() + ")");
                }
            } else if ("set_style".equals(action)) {
                String targetName = SimpleJson.str(op, "target", SimpleJson.str(op, "name", ""));
                Map<String, Object> st = SimpleJson.map(op, "style");
                if ("*".equals(targetName) || "diagram".equalsIgnoreCase(targetName)) {
                    if (st != null) {
                        StyleEngine.applyDiagramStyle(diagram, st, warnings);
                        applied.add("set_style(diagram)");
                    }
                } else {
                    IDiagramElement el = findElementByName(diagram, targetName);
                    if (el == null) {
                        addWarning(warnings, "Element not found on diagram: " + targetName);
                    } else if (st != null) {
                        StyleEngine.applyElementStyle(el, st, warnings);
                        applied.add("set_style(" + targetName + ")");
                    }
                }
            } else if ("set_property".equals(action)) {
                String targetName = SimpleJson.str(op, "target", SimpleJson.str(op, "name", ""));
                IDiagramElement el = findElementByName(diagram, targetName);
                if (el == null) {
                    addWarning(warnings, "Element not found: " + targetName);
                } else {
                    Map<String, Object> vpProps = SimpleJson.map(op, "vp_properties");
                    if (vpProps != null && el.getMetaModelElement() != null) {
                        for (Map.Entry<String, Object> e : vpProps.entrySet()) {
                            applyModelProperty(el.getMetaModelElement(), e.getKey(), e.getValue(), warnings);
                        }
                    }
                    Map<String, Object> uiProps = SimpleJson.map(op, "ui_properties");
                    if (uiProps != null) {
                        for (Map.Entry<String, Object> e : uiProps.entrySet()) {
                            StyleEngine.applyUiProperty(el, e.getKey(), e.getValue(), warnings);
                        }
                    }
                    String singleProp = SimpleJson.str(op, "property", "");
                    if (!singleProp.isEmpty() && op.containsKey("value") && el.getMetaModelElement() != null) {
                        applyModelProperty(el.getMetaModelElement(), singleProp, op.get("value"), warnings);
                    }
                    applied.add("set_property(" + targetName + ")");
                }
            } else if ("add_stereotype".equals(action)) {
                String targetName = SimpleJson.str(op, "target", SimpleJson.str(op, "name", ""));
                String stName = SimpleJson.str(op, "stereotype", "");
                IDiagramElement el = findElementByName(diagram, targetName);
                if (el != null && el.getMetaModelElement() != null && !stName.isEmpty()) {
                    addStereotypeSafe(el.getMetaModelElement(), stName);
                    applied.add("add_stereotype(" + targetName + ", " + stName + ")");
                } else {
                    addWarning(warnings, "add_stereotype failed for: " + targetName);
                }
            } else if ("remove_stereotype".equals(action)) {
                String targetName = SimpleJson.str(op, "target", SimpleJson.str(op, "name", ""));
                String stName = SimpleJson.str(op, "stereotype", "");
                IDiagramElement el = findElementByName(diagram, targetName);
                if (el != null && el.getMetaModelElement() != null && !stName.isEmpty()) {
                    try {
                        el.getMetaModelElement().removeStereotype(stName);
                        applied.add("remove_stereotype(" + targetName + ", " + stName + ")");
                    } catch (Throwable ex) {
                        addWarning(warnings, "remove_stereotype: " + ex.getMessage());
                    }
                }
            } else if ("set_tagged_value".equals(action)) {
                String targetName = SimpleJson.str(op, "target", SimpleJson.str(op, "name", ""));
                IDiagramElement el = findElementByName(diagram, targetName);
                if (el != null && el.getMetaModelElement() != null) {
                    Map<String, Object> tvMap = SimpleJson.map(op, "tagged_values");
                    if (tvMap == null) {
                        String k = SimpleJson.str(op, "key", "");
                        if (!k.isEmpty()) {
                            tvMap = new LinkedHashMap<String, Object>();
                            tvMap.put(k, op.get("value"));
                        }
                    }
                    if (tvMap != null) {
                        applyTaggedValues(el.getMetaModelElement(), tvMap, warnings);
                        applied.add("set_tagged_value(" + targetName + ")");
                    }
                } else {
                    addWarning(warnings, "Element not found for set_tagged_value: " + targetName);
                }
            } else if ("add_element".equals(action)) {
                Map<String, Object> fakeSpec = new LinkedHashMap<String, Object>();
                List<Map<String, Object>> single = new ArrayList<Map<String, Object>>();
                single.add(op);
                fakeSpec.put("raw_elements", single);
                Map<String, IModelElement> mById = indexDiagramModels(diagram);
                Map<String, IShapeUIModel> sById = indexDiagramShapes(diagram);
                Map<String, String> pById = new LinkedHashMap<String, String>();
                renderRawElementsAndConnectors(dm, diagram, fakeSpec, mById, sById, pById, IConnectorUIModel.CS_RECTI_LINEAR, warnings);
                applied.add("add_element(" + SimpleJson.str(op, "name", SimpleJson.str(op, "vp_model_type", "element")) + ")");
            } else if ("add_connector".equals(action)) {
                Map<String, Object> fakeSpec = new LinkedHashMap<String, Object>();
                List<Map<String, Object>> single = new ArrayList<Map<String, Object>>();
                single.add(op);
                fakeSpec.put("raw_connectors", single);
                Map<String, IModelElement> mById = indexDiagramModels(diagram);
                Map<String, IShapeUIModel> sById = indexDiagramShapes(diagram);
                Map<String, String> pById = new LinkedHashMap<String, String>();
                renderRawElementsAndConnectors(dm, diagram, fakeSpec, mById, sById, pById, IConnectorUIModel.CS_RECTI_LINEAR, warnings);
                applied.add("add_connector(" + SimpleJson.str(op, "from", SimpleJson.str(op, "source_id", "")) + "->" + SimpleJson.str(op, "to", SimpleJson.str(op, "target_id", "")) + ")");
            } else if ("delete_element".equals(action)) {
                String targetName = SimpleJson.str(op, "target", SimpleJson.str(op, "name", ""));
                IDiagramElement el = findElementByName(diagram, targetName);
                if (el != null) {
                    boolean modelToo = SimpleJson.bool(op, "delete_model", true);
                    try {
                        if (modelToo) el.deleteModel(); else el.deleteViewOnly();
                        applied.add("delete_element(" + targetName + ")");
                    } catch (Throwable ex) {
                        addWarning(warnings, "delete_element: " + ex.getMessage());
                    }
                } else {
                    addWarning(warnings, "Element not found for delete: " + targetName);
                }
            } else {
                addWarning(warnings, "Unknown live patch op: " + action);
            }
        }

        try { dm.openDiagram(diagram); } catch (Throwable ignored) {}

        response.put("success", Boolean.TRUE);
        response.put("diagram", diagram.getName());
        response.put("applied", applied);
        if (!warnings.isEmpty()) response.put("warnings", warnings);
        return response;
    }

    private static IDiagramUIModel findTargetDiagram(ApplicationManager app, String name) {
        if (name != null && !name.trim().isEmpty() && app.getProjectManager() != null && app.getProjectManager().getProject() != null) {
            IProject proj = app.getProjectManager().getProject();
            IDiagramUIModel[] all = proj.toDiagramArray();
            if (all != null) {
                for (IDiagramUIModel d : all) {
                    if (name.trim().equalsIgnoreCase(d.getName())) return d;
                }
            }
        }
        if (app.getDiagramManager() != null) {
            IDiagramUIModel active = app.getDiagramManager().getActiveDiagram();
            if (active != null) return active;
            IDiagramUIModel[] opened = app.getDiagramManager().getOpenedDiagrams();
            if (opened != null && opened.length > 0) return opened[0];
        }
        return null;
    }

    private static IDiagramElement findElementByName(IDiagramUIModel diagram, String name) {
        if (diagram == null || name == null || name.trim().isEmpty()) return null;
        String target = name.trim();
        IDiagramElement[] elems = diagram.toDiagramElementArray();
        if (elems == null) return null;
        for (IDiagramElement el : elems) {
            IModelElement me = el.getMetaModelElement();
            if (me != null && me.getName() != null && target.equalsIgnoreCase(me.getName().trim())) {
                return el;
            }
            if (el.getId() != null && target.equals(el.getId())) {
                return el;
            }
        }
        return null;
    }

    private static Map<String, IModelElement> indexDiagramModels(IDiagramUIModel diagram) {
        Map<String, IModelElement> map = new LinkedHashMap<String, IModelElement>();
        IDiagramElement[] elems = diagram.toDiagramElementArray();
        if (elems != null) {
            for (IDiagramElement el : elems) {
                IModelElement me = el.getMetaModelElement();
                if (me != null && me.getName() != null && !me.getName().trim().isEmpty()) {
                    map.put(me.getName().trim(), me);
                }
            }
        }
        return map;
    }

    private static Map<String, IShapeUIModel> indexDiagramShapes(IDiagramUIModel diagram) {
        Map<String, IShapeUIModel> map = new LinkedHashMap<String, IShapeUIModel>();
        IDiagramElement[] elems = diagram.toDiagramElementArray();
        if (elems != null) {
            for (IDiagramElement el : elems) {
                if (el instanceof IShapeUIModel) {
                    IModelElement me = el.getMetaModelElement();
                    if (me != null && me.getName() != null && !me.getName().trim().isEmpty()) {
                        map.put(me.getName().trim(), (IShapeUIModel) el);
                    }
                }
            }
        }
        return map;
    }

    private static String safeName(IModelElement m) {
        return (m != null && m.getName() != null) ? m.getName() : (m != null ? m.getModelType() : "null");
    }

    private static void addWarning(List<String> warnings, String msg) {
        if (warnings != null && msg != null && !msg.isEmpty() && warnings.size() < 40) {
            warnings.add(msg);
        }
    }
}
