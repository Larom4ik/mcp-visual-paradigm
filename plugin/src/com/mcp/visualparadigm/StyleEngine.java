package com.mcp.visualparadigm;

import com.vp.plugin.diagram.ICaptionUIModel;
import com.vp.plugin.diagram.IConnectorUIModel;
import com.vp.plugin.diagram.IDiagramElement;
import com.vp.plugin.diagram.IDiagramUIModel;
import com.vp.plugin.diagram.IShapeUIModel;
import com.vp.plugin.diagram.shape.IImageShapeUIModel;
import com.vp.plugin.diagram.format.IDiagramElementLineModel;
import com.vp.plugin.diagram.format.IElementFont;
import com.vp.plugin.diagram.format.IFillColor;
import com.vp.plugin.diagram.format.ILineModel;
import com.vp.plugin.diagram.format.IShapeUIModelFillColor;
import com.vp.plugin.diagram.format.LineStyle;
import com.vp.plugin.diagram.property.IDiagramElementProperty;
import com.vp.plugin.diagram.property.IDiagramProperty;

import java.awt.Color;
import java.awt.Image;
import java.io.File;
import javax.imageio.ImageIO;
import java.lang.reflect.Method;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * 1-to-1 Visual Paradigm styling engine built on official openapi.jar format interfaces.
 * Applies and reads fill colors, gradients, transparency, line strokes, fonts,
 * caption placement, presentation modes, connector routing styles, and compartment options.
 */
public final class StyleEngine {

    private static final Map<String, Color> NAMED_COLORS = new HashMap<String, Color>();
    static {
        NAMED_COLORS.put("white", Color.WHITE);
        NAMED_COLORS.put("black", Color.BLACK);
        NAMED_COLORS.put("red", new Color(0xE53E3E));
        NAMED_COLORS.put("green", new Color(0x38A169));
        NAMED_COLORS.put("blue", new Color(0x3182CE));
        NAMED_COLORS.put("yellow", new Color(0xECC94B));
        NAMED_COLORS.put("orange", new Color(0xED8936));
        NAMED_COLORS.put("purple", new Color(0x805AD5));
        NAMED_COLORS.put("violet", new Color(0x7C3AED));
        NAMED_COLORS.put("pink", new Color(0xD53F8C));
        NAMED_COLORS.put("cyan", new Color(0x00B5D8));
        NAMED_COLORS.put("teal", new Color(0x319795));
        NAMED_COLORS.put("indigo", new Color(0x4C51BF));
        NAMED_COLORS.put("gray", new Color(0x718096));
        NAMED_COLORS.put("grey", new Color(0x718096));
        NAMED_COLORS.put("lightgray", new Color(0xEDF2F7));
        NAMED_COLORS.put("lightgrey", new Color(0xEDF2F7));
        NAMED_COLORS.put("darkgray", new Color(0x2D3748));
        NAMED_COLORS.put("darkgrey", new Color(0x2D3748));
        NAMED_COLORS.put("transparent", new Color(0, 0, 0, 0));
        NAMED_COLORS.put("none", new Color(0, 0, 0, 0));
    }

    private StyleEngine() {}

    public static Color parseColor(Object raw) {
        if (raw == null) return null;
        if (raw instanceof Color) return (Color) raw;
        String s = String.valueOf(raw).trim();
        if (s.isEmpty()) return null;

        Color named = NAMED_COLORS.get(s.toLowerCase(Locale.ROOT));
        if (named != null) return named;

        if (s.startsWith("#")) {
            String hex = s.substring(1).trim();
            try {
                if (hex.length() == 3) {
                    int r = Integer.parseInt(hex.substring(0, 1) + hex.substring(0, 1), 16);
                    int g = Integer.parseInt(hex.substring(1, 2) + hex.substring(1, 2), 16);
                    int b = Integer.parseInt(hex.substring(2, 3) + hex.substring(2, 3), 16);
                    return new Color(r, g, b);
                } else if (hex.length() == 6) {
                    int rgb = Integer.parseInt(hex, 16);
                    return new Color((rgb >> 16) & 0xFF, (rgb >> 8) & 0xFF, rgb & 0xFF);
                } else if (hex.length() == 8) {
                    long rgba = Long.parseLong(hex, 16);
                    int r = (int) ((rgba >> 24) & 0xFF);
                    int g = (int) ((rgba >> 16) & 0xFF);
                    int b = (int) ((rgba >> 8) & 0xFF);
                    int a = (int) (rgba & 0xFF);
                    return new Color(r, g, b, a);
                }
            } catch (NumberFormatException ignored) {
                return null;
            }
        }

        String low = s.toLowerCase(Locale.ROOT);
        if ((low.startsWith("rgb(") || low.startsWith("rgba(")) && low.endsWith(")")) {
            String inner = s.substring(s.indexOf('(') + 1, s.length() - 1);
            String[] parts = inner.split(",");
            if (parts.length == 3 || parts.length == 4) {
                try {
                    int r = clamp(Integer.parseInt(parts[0].trim()), 0, 255);
                    int g = clamp(Integer.parseInt(parts[1].trim()), 0, 255);
                    int b = clamp(Integer.parseInt(parts[2].trim()), 0, 255);
                    if (parts.length == 4) {
                        double aRaw = Double.parseDouble(parts[3].trim());
                        int a = (aRaw <= 1.0 && parts[3].trim().contains("."))
                                ? clamp((int) Math.round(aRaw * 255.0), 0, 255)
                                : clamp((int) Math.round(aRaw), 0, 255);
                        return new Color(r, g, b, a);
                    }
                    return new Color(r, g, b);
                } catch (NumberFormatException ignored) {
                    return null;
                }
            }
        }
        return null;
    }

    public static String colorToHex(Color c) {
        if (c == null) return null;
        if (c.getAlpha() < 255) {
            return String.format("#%02X%02X%02X%02X", c.getRed(), c.getGreen(), c.getBlue(), c.getAlpha());
        }
        return String.format("#%02X%02X%02X", c.getRed(), c.getGreen(), c.getBlue());
    }

    public static void applyDiagramStyle(IDiagramUIModel diagram, Map<String, Object> style, List<String> warnings) {
        if (diagram == null || style == null || style.isEmpty()) return;

        Object bgRaw = style.containsKey("background") ? style.get("background") : style.get("fill");
        if (bgRaw != null) {
            Color bg = parseColor(bgRaw);
            if (bg != null) {
                try {
                    diagram.setModelPropertyAsColor(IDiagramUIModel.PROPERTY_DIAGRAM_BACKGROUND, bg);
                } catch (Throwable ex) {
                    addWarning(warnings, "diagram background: " + ex.getMessage());
                }
            }
        }

        if (style.containsKey("grid_visible")) {
            try {
                diagram.setModelPropertyAsBoolean(IDiagramUIModel.PROPERTY_GRID_VISIBLE, SimpleJson.bool(style, "grid_visible", false));
            } catch (Throwable ignored) {}
        }
        if (style.containsKey("align_to_grid")) {
            try {
                diagram.setModelPropertyAsBoolean(IDiagramUIModel.PROPERTY_ALIGN_TO_GRID, SimpleJson.bool(style, "align_to_grid", true));
            } catch (Throwable ignored) {}
        }
        if (style.containsKey("grid_color")) {
            Color gc = parseColor(style.get("grid_color"));
            if (gc != null) {
                try { diagram.setModelPropertyAsColor(IDiagramUIModel.PROPERTY_GRID_COLOR, gc); } catch (Throwable ignored) {}
            }
        }
        if (style.containsKey("show_stereotypes")) {
            try { diagram.setModelPropertyAsBoolean(IDiagramUIModel.PROPERTY_SHOW_STEREOTYPES, SimpleJson.bool(style, "show_stereotypes", true)); } catch (Throwable ignored) {}
        }
        if (style.containsKey("show_tagged_values")) {
            try { diagram.setModelPropertyAsBoolean(IDiagramUIModel.PROPERTY_SHOW_TAGGED_VALUES, SimpleJson.bool(style, "show_tagged_values", false)); } catch (Throwable ignored) {}
        }
        if (style.containsKey("show_constraints")) {
            try { diagram.setModelPropertyAsBoolean(IDiagramUIModel.PROPERTY_SHOW_CONSTRAINTS, SimpleJson.bool(style, "show_constraints", true)); } catch (Throwable ignored) {}
        }
        if (style.containsKey("connector_style")) {
            int cs = parseConnectorStyle(style.get("connector_style"), IConnectorUIModel.CS_RECTI_LINEAR);
            try { diagram.setConnectorStyle(cs); } catch (Throwable ignored) {}
        }

        Map<String, Object> diagProps = SimpleJson.map(style, "diagram_properties");
        if (diagProps != null) {
            for (Map.Entry<String, Object> e : diagProps.entrySet()) {
                applyDiagramProperty(diagram, e.getKey(), e.getValue(), warnings);
            }
        }
    }

    public static void applyElementStyle(IDiagramElement elem, Map<String, Object> style, List<String> warnings) {
        if (elem == null || style == null || style.isEmpty()) return;

        // 1. Shape fill, gradient, background, foreground, presentation, z-order
        if (elem instanceof IShapeUIModel) {
            IShapeUIModel shape = (IShapeUIModel) elem;
            applyFill(shape, style, warnings);

            if (style.containsKey("background")) {
                Color bg = parseColor(style.get("background"));
                if (bg != null) {
                    try { shape.setBackground(bg); } catch (Throwable ignored) {}
                }
            }
            if (style.containsKey("foreground")) {
                Color fg = parseColor(style.get("foreground"));
                if (fg != null) {
                    try { shape.setForeground(fg); } catch (Throwable ignored) {}
                }
            }
            if (style.containsKey("presentation")) {
                int opt = parsePresentationOption(style.get("presentation"));
                if (opt >= 0) {
                    try { shape.setPresentationOption(opt); } catch (Throwable ignored) {}
                }
            }
            if (style.containsKey("primitive_shape")) {
                int pt = parsePrimitiveShapeType(style.get("primitive_shape"));
                if (pt >= 0) {
                    try { shape.setPrimitiveShapeType(pt); } catch (Throwable ignored) {}
                }
            }
            if (style.containsKey("image_path")) {
                String p = SimpleJson.str(style, "image_path", "");
                if (!p.isEmpty()) {
                    try {
                        if (shape instanceof IImageShapeUIModel) {
                            IImageShapeUIModel imgShape = (IImageShapeUIModel) shape;
                            File f = new File(p);
                            if (f.isFile()) {
                                Image loaded = ImageIO.read(f);
                                if (loaded != null) {
                                    imgShape.setImage(loaded);
                                    imgShape.setImagePath(p);
                                    imgShape.setScaling(IImageShapeUIModel.FIT_TO_SHAPE);
                                }
                            }
                        } else {
                            shape.setDisplayImagePath(p);
                            if (!style.containsKey("presentation")) {
                                shape.setPresentationOption(IShapeUIModel.PRESENTATION_OPTION_IMAGE);
                            }
                        }
                    } catch (Throwable ex) {
                        addWarning(warnings, "image_path: " + ex.getMessage());
                    }
                }
            }
            if (style.containsKey("z_order")) {
                Object zv = style.get("z_order");
                String zs = String.valueOf(zv).trim().toLowerCase(Locale.ROOT);
                try {
                    if ("front".equals(zs) || "top".equals(zs)) {
                        shape.bringToFront();
                    } else if ("back".equals(zs) || "bottom".equals(zs)) {
                        shape.sendToBack();
                    } else if (zv instanceof Number) {
                        shape.setZOrder(((Number) zv).intValue());
                    }
                } catch (Throwable ignored) {}
            }
        }

        // 2. Line / border styling (works on both shapes and connectors)
        if (style.containsKey("line") || style.containsKey("border")) {
            Object lineRaw = style.containsKey("line") ? style.get("line") : style.get("border");
            applyLine(elem, lineRaw, warnings);
        }

        // 3. Font styling
        Map<String, Object> fontMap = SimpleJson.map(style, "font");
        if (fontMap != null && !fontMap.isEmpty()) {
            applyFont(elem, fontMap, warnings);
        }

        // 4. Caption placement and visibility
        if (style.containsKey("caption_side") || style.containsKey("caption_visible")) {
            try {
                ICaptionUIModel cap = elem.getCaptionUIModel();
                if (cap != null) {
                    if (style.containsKey("caption_side")) {
                        int side = parseCaptionSide(style.get("caption_side"));
                        if (side > 0) cap.setSide(side);
                    }
                    if (style.containsKey("caption_visible")) {
                        cap.setVisible(SimpleJson.bool(style, "caption_visible", true));
                    }
                }
            } catch (Throwable ignored) {}
        }

        if (style.containsKey("name_alignment")) {
            int align = parseNameAlignment(style.get("name_alignment"));
            if (align >= 0) {
                try { elem.setModelElementNameAlignment(align); } catch (Throwable ignored) {}
            }
        }

        // 5. Connector-specific formatting
        if (elem instanceof IConnectorUIModel) {
            IConnectorUIModel conn = (IConnectorUIModel) elem;
            if (style.containsKey("connector_style")) {
                int cs = parseConnectorStyle(style.get("connector_style"), IConnectorUIModel.CS_RECTI_LINEAR);
                try { conn.setConnectorStyle(cs); } catch (Throwable ignored) {}
            }
            if (style.containsKey("line_jumps")) {
                int lj = parseLineJumps(style.get("line_jumps"));
                if (lj >= 0) {
                    try { conn.setConnectorLineJumps(lj); } catch (Throwable ignored) {}
                }
            }
            if (style.containsKey("show_name")) {
                boolean sn = SimpleJson.bool(style, "show_name", true);
                try {
                    conn.setShowConnectorName(sn ? IDiagramUIModel.SHOW_CONNECTOR_NAME_YES : IDiagramUIModel.SHOW_CONNECTOR_NAME_NO);
                } catch (Throwable ignored) {}
            }
        }

        // 6. Compartments & display options (Class attributes/ops, ERD columns mode, stereotypes, etc.)
        Map<String, Object> compMap = SimpleJson.map(style, "compartments");
        if (compMap == null) compMap = SimpleJson.map(style, "display");
        if (compMap != null && !compMap.isEmpty()) {
            applyCompartmentOptions(elem, compMap, warnings);
        }

        // 7. Arbitrary UI properties on IDiagramElement
        Map<String, Object> uiProps = SimpleJson.map(style, "ui_properties");
        if (uiProps != null && !uiProps.isEmpty()) {
            for (Map.Entry<String, Object> e : uiProps.entrySet()) {
                applyUiProperty(elem, e.getKey(), e.getValue(), warnings);
            }
        }
    }

    @SuppressWarnings("unchecked")
    private static void applyFill(IShapeUIModel shape, Map<String, Object> style, List<String> warnings) {
        Object fillRaw = style.get("fill");
        Map<String, Object> gradMap = SimpleJson.map(style, "fill_gradient");
        if (fillRaw == null && gradMap == null) return;

        try {
            IShapeUIModelFillColor fc = shape.getFillColor();
            if (fc == null) {
                if (fillRaw instanceof String) {
                    Color c = parseColor(fillRaw);
                    if (c != null) shape.setBackground(c);
                }
                return;
            }

            if (gradMap != null) {
                Color c1 = parseColor(gradMap.containsKey("color1") ? gradMap.get("color1") : gradMap.get("from"));
                Color c2 = parseColor(gradMap.containsKey("color2") ? gradMap.get("color2") : gradMap.get("to"));
                int gStyle = parseGradientStyle(gradMap.get("style"));
                int transp = clamp(SimpleJson.num(gradMap, "transparency", 0), 0, 100);
                fc.setType(IFillColor.TYPE_GRADIENT);
                if (c1 != null) fc.setColor1(c1);
                if (c2 != null) fc.setColor2(c2);
                fc.setGradientStyle(gStyle);
                fc.setTransparency(transp);
                fc.applySetting();
                return;
            }

            if (fillRaw instanceof Map) {
                Map<String, Object> fm = (Map<String, Object>) fillRaw;
                String fType = SimpleJson.str(fm, "type", fm.containsKey("color2") ? "gradient" : "solid").toLowerCase(Locale.ROOT);
                Color c1 = parseColor(fm.containsKey("color1") ? fm.get("color1") : fm.get("color"));
                Color c2 = parseColor(fm.get("color2"));
                int transp = clamp(SimpleJson.num(fm, "transparency", 0), 0, 100);
                if ("gradient".equals(fType) || c2 != null) {
                    fc.setType(IFillColor.TYPE_GRADIENT);
                    if (c1 != null) fc.setColor1(c1);
                    if (c2 != null) fc.setColor2(c2);
                    if (fm.containsKey("gradient_style") || fm.containsKey("style")) {
                        fc.setGradientStyle(parseGradientStyle(fm.containsKey("gradient_style") ? fm.get("gradient_style") : fm.get("style")));
                    }
                } else {
                    fc.setType(IFillColor.TYPE_SOLID);
                    if (c1 != null) {
                        fc.setColor1(c1);
                        shape.setBackground(c1);
                    }
                }
                if ("transparent".equals(fType) || "none".equals(fType)) {
                    transp = IFillColor.TRANSPARENT;
                }
                fc.setTransparency(transp);
                fc.applySetting();
            } else {
                String s = String.valueOf(fillRaw).trim().toLowerCase(Locale.ROOT);
                if ("transparent".equals(s) || "none".equals(s)) {
                    fc.setTransparency(IFillColor.TRANSPARENT);
                    fc.applySetting();
                } else {
                    Color c = parseColor(fillRaw);
                    if (c != null) {
                        fc.setType(IFillColor.TYPE_SOLID);
                        fc.setColor1(c);
                        int transp = (c.getAlpha() < 255) ? clamp((int) Math.round((1.0 - c.getAlpha() / 255.0) * 100.0), 0, 100) : IFillColor.OPAQUE;
                        fc.setTransparency(transp);
                        fc.applySetting();
                        shape.setBackground(c);
                    }
                }
            }
        } catch (Throwable ex) {
            addWarning(warnings, "fill style: " + ex.getMessage());
        }
    }

    @SuppressWarnings("unchecked")
    private static void applyLine(IDiagramElement elem, Object lineRaw, List<String> warnings) {
        if (lineRaw == null) return;
        try {
            IDiagramElementLineModel lm = elem.getLineModel();
            if (lm == null) return;
            if (lineRaw instanceof Map) {
                Map<String, Object> m = (Map<String, Object>) lineRaw;
                if (m.containsKey("color")) {
                    Color c = parseColor(m.get("color"));
                    if (c != null) {
                        lm.setColor(c, true);
                        try { elem.setForeground(c); } catch (Throwable ignored) {}
                    }
                }
                if (m.containsKey("weight") || m.containsKey("width")) {
                    Object wObj = m.containsKey("weight") ? m.get("weight") : m.get("width");
                    float w = toFloat(wObj, 1.0f);
                    if (w >= 0.0f) lm.setWeight(w, true);
                }
                if (m.containsKey("transparency")) {
                    lm.setTransparency(clamp(SimpleJson.num(m, "transparency", 0), 0, 100), true);
                }
                if (m.containsKey("cap")) {
                    int cap = parseLineCap(m.get("cap"));
                    if (cap >= 0) lm.setCap(cap, true);
                }
                if (m.containsKey("dash") || m.containsKey("style")) {
                    Object ds = m.containsKey("dash") ? m.get("dash") : m.get("style");
                    LineStyle ls = parseLineStyle(ds);
                    if (ls != null) lm.setLineStyle(ls, true);
                }
                lm.applySetting();
            } else {
                Color c = parseColor(lineRaw);
                if (c != null) {
                    lm.setColor(c, true);
                    try { elem.setForeground(c); } catch (Throwable ignored) {}
                    lm.applySetting();
                }
            }
        } catch (Throwable ex) {
            addWarning(warnings, "line style: " + ex.getMessage());
        }
    }

    private static void applyFont(IDiagramElement elem, Map<String, Object> fm, List<String> warnings) {
        try {
            IElementFont ef = elem.getElementFont();
            if (ef == null) return;
            String name = fm.containsKey("name") ? SimpleJson.str(fm, "name", "") : ef.getName();
            if (name == null || name.isEmpty()) name = "Dialog";
            boolean bold = fm.containsKey("bold") ? SimpleJson.bool(fm, "bold", false) : ef.isBold();
            boolean italic = fm.containsKey("italic") ? SimpleJson.bool(fm, "italic", false) : ef.isItalic();
            int size = fm.containsKey("size") ? SimpleJson.num(fm, "size", 11) : ef.getSize();
            if (size <= 0) size = 11;
            Color color = fm.containsKey("color") ? parseColor(fm.get("color")) : ef.getColor();
            if (color == null) color = Color.BLACK;
            ef.setValues(name, bold, italic, size, color);
        } catch (Throwable ex) {
            addWarning(warnings, "font style: " + ex.getMessage());
        }
    }

    private static void applyCompartmentOptions(IDiagramElement elem, Map<String, Object> opts, List<String> warnings) {
        for (Map.Entry<String, Object> e : opts.entrySet()) {
            String key = e.getKey();
            Object val = e.getValue();
            if (key == null) continue;
            String norm = key.trim().toLowerCase(Locale.ROOT);

            // Friendly aliases mapped to VP IClassUIModel / IDBTableUIModel setters
            if ("show_columns_mode".equals(norm)) {
                applyUiProperty(elem, "showColumnsMode", parseColumnsMode(val), warnings);
            } else if ("show_attributes".equals(norm)) {
                int mode = toShowOptionInt(val);
                if (!tryInvokeAnySetter(elem, "setShowAttributes", mode) && !tryInvokeAnySetter(elem, "setShowAttributeOption", mode)) {
                    applyUiProperty(elem, "showAttributes", val, warnings);
                }
            } else if ("show_operations".equals(norm) || "show_methods".equals(norm)) {
                int mode = toShowOptionInt(val);
                if (!tryInvokeAnySetter(elem, "setShowOperations", mode) && !tryInvokeAnySetter(elem, "setShowOperationOption", mode)) {
                    applyUiProperty(elem, "showOperations", val, warnings);
                }
            } else if ("interface_ball".equals(norm)) {
                tryInvokeAnySetter(elem, "setInterfaceBall", toBool(val, false));
            } else if ("show_initial_value".equals(norm)) {
                tryInvokeAnySetter(elem, "setShowInitialAttributeValue", toBool(val, true));
            } else if ("show_operation_signature".equals(norm)) {
                tryInvokeAnySetter(elem, "setShowOperationSignature", toBool(val, true));
            } else if ("show_member_stereotypes".equals(norm)) {
                tryInvokeAnySetter(elem, "setShowClassMemberStereotype", toBool(val, true));
            } else if ("show_member_constraints".equals(norm)) {
                tryInvokeAnySetter(elem, "setShowClassMemberConstraints", toBool(val, true));
            } else if ("show_member_multiplicity".equals(norm)) {
                tryInvokeAnySetter(elem, "setShowClassMemberMultiplicity", toBool(val, true));
            } else if ("show_empty_compartments".equals(norm)) {
                tryInvokeAnySetter(elem, "setShowEmptyCompartments", toShowOptionInt(val));
            } else {
                applyUiProperty(elem, snakeToCamel(key), val, warnings);
            }
        }
    }

    public static void applyUiProperty(IDiagramElement elem, String propName, Object val, List<String> warnings) {
        if (elem == null || propName == null || propName.trim().isEmpty()) return;
        String camel = snakeToCamel(propName.trim());
        String setter = "set" + Character.toUpperCase(camel.charAt(0)) + camel.substring(1);

        if (UniversalModelEngine.invokeFlexibleSetter(elem, setter, val)) {
            return;
        }
        try {
            IDiagramElementProperty prop = elem.getDiagramElementPropertyByName(camel);
            if (prop == null && !camel.equals(propName)) {
                prop = elem.getDiagramElementPropertyByName(propName);
            }
            if (prop != null) {
                setDiagramElementPropertyValue(prop, val);
                return;
            }
        } catch (Throwable ex) {
            addWarning(warnings, "ui_property '" + propName + "': " + ex.getMessage());
            return;
        }
        addWarning(warnings, "Unsupported UI property '" + propName + "' on " + elem.getShapeType());
    }

    private static void applyDiagramProperty(IDiagramUIModel diag, String propName, Object val, List<String> warnings) {
        if (diag == null || propName == null || propName.trim().isEmpty()) return;
        String camel = snakeToCamel(propName.trim());
        String setter = "set" + Character.toUpperCase(camel.charAt(0)) + camel.substring(1);
        if (UniversalModelEngine.invokeFlexibleSetter(diag, setter, val)) {
            return;
        }
        try {
            IDiagramProperty prop = diag.getDiagramPropertyByName(camel);
            if (prop == null && !camel.equals(propName)) {
                prop = diag.getDiagramPropertyByName(propName);
            }
            if (prop != null) {
                if (val instanceof Boolean) {
                    diag.setModelPropertyAsBoolean(prop.getName(), ((Boolean) val).booleanValue());
                } else if (val instanceof Number) {
                    diag.setModelPropertyAsInt(prop.getName(), ((Number) val).intValue());
                } else {
                    Color c = parseColor(val);
                    if (c != null && prop.getName().toLowerCase(Locale.ROOT).contains("color")) {
                        diag.setModelPropertyAsColor(prop.getName(), c);
                    } else {
                        diag.setModelPropertyAsString(prop.getName(), String.valueOf(val));
                    }
                }
                return;
            }
        } catch (Throwable ex) {
            addWarning(warnings, "diagram_property '" + propName + "': " + ex.getMessage());
            return;
        }
        addWarning(warnings, "Unsupported diagram property '" + propName + "'");
    }

    private static void setDiagramElementPropertyValue(IDiagramElementProperty prop, Object val) {
        if (val instanceof Boolean) {
            prop.setValue(((Boolean) val).booleanValue());
        } else if (val instanceof Integer || val instanceof Long) {
            prop.setValue(((Number) val).intValue());
        } else if (val instanceof Number) {
            prop.setValue(((Number) val).doubleValue());
        } else {
            Color c = parseColor(val);
            if (c != null && prop.getName() != null && prop.getName().toLowerCase(Locale.ROOT).contains("color")) {
                prop.setValue(c);
            } else {
                prop.setValue(val);
            }
        }
    }

    /**
     * Read current visual formatting of a shape or connector for inspect_project(detailed=true).
     */
    public static Map<String, Object> readElementStyle(IDiagramElement elem) {
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        if (elem == null) return out;

        if (elem instanceof IShapeUIModel) {
            IShapeUIModel sh = (IShapeUIModel) elem;
            try {
                IShapeUIModelFillColor fc = sh.getFillColor();
                if (fc != null) {
                    String c1 = colorToHex(fc.getColor1());
                    if (fc.getType() == IFillColor.TYPE_GRADIENT) {
                        Map<String, Object> gm = new LinkedHashMap<String, Object>();
                        if (c1 != null) gm.put("color1", c1);
                        String c2 = colorToHex(fc.getColor2());
                        if (c2 != null) gm.put("color2", c2);
                        gm.put("gradient_style", Integer.valueOf(fc.getGradientStyle()));
                        if (fc.getTransparency() > 0) gm.put("transparency", Integer.valueOf(fc.getTransparency()));
                        out.put("fill_gradient", gm);
                    } else if (c1 != null) {
                        out.put("fill", c1);
                        if (fc.getTransparency() > 0) {
                            out.put("fill_transparency", Integer.valueOf(fc.getTransparency()));
                        }
                    }
                } else {
                    String bg = colorToHex(sh.getBackground());
                    if (bg != null) out.put("fill", bg);
                }
            } catch (Throwable ignored) {}
        }

        try {
            IDiagramElementLineModel lm = elem.getLineModel();
            if (lm != null) {
                Map<String, Object> lMap = new LinkedHashMap<String, Object>();
                String lc = colorToHex(lm.getColor());
                if (lc != null) lMap.put("color", lc);
                if (lm.getWeight() > 0) lMap.put("weight", Float.valueOf(lm.getWeight()));
                if (lm.getLineStyle() != null) lMap.put("style", lm.getLineStyle().name());
                if (!lMap.isEmpty()) out.put("line", lMap);
            }
        } catch (Throwable ignored) {}

        try {
            IElementFont ef = elem.getElementFont();
            if (ef != null) {
                Map<String, Object> fMap = new LinkedHashMap<String, Object>();
                if (ef.getName() != null && !ef.getName().isEmpty()) fMap.put("name", ef.getName());
                if (ef.getSize() > 0) fMap.put("size", Integer.valueOf(ef.getSize()));
                if (ef.isBold()) fMap.put("bold", Boolean.TRUE);
                if (ef.isItalic()) fMap.put("italic", Boolean.TRUE);
                String fc = colorToHex(ef.getColor());
                if (fc != null) fMap.put("color", fc);
                if (!fMap.isEmpty()) out.put("font", fMap);
            }
        } catch (Throwable ignored) {}

        if (elem instanceof IConnectorUIModel) {
            try {
                out.put("connector_style", connectorStyleName(((IConnectorUIModel) elem).getConnectorStyle()));
            } catch (Throwable ignored) {}
        }
        return out;
    }

    // ---- Parsers & Helpers ----

    public static int parseGradientStyle(Object raw) {
        if (raw == null) return 1; // vertical default
        if (raw instanceof Number) return ((Number) raw).intValue();
        String s = String.valueOf(raw).trim().toLowerCase(Locale.ROOT);
        if ("horizontal".equals(s) || "left_to_right".equals(s)) return 0;
        if ("vertical".equals(s) || "top_to_bottom".equals(s)) return 1;
        if ("diagonal".equals(s) || "diagonal_down".equals(s)) return 2;
        if ("diagonal_up".equals(s)) return 3;
        if ("center".equals(s) || "radial".equals(s)) return 4;
        try { return Integer.parseInt(s); } catch (NumberFormatException ignored) { return 1; }
    }

    public static LineStyle parseLineStyle(Object raw) {
        if (raw == null) return null;
        String s = String.valueOf(raw).trim();
        if (s.isEmpty()) return null;
        String low = s.toLowerCase(Locale.ROOT);
        if ("none".equals(low) || "hidden".equals(low)) return LineStyle.None;
        if ("solid".equals(low)) return LineStyle.Style1;
        if ("dashed".equals(low) || "dash".equals(low)) return LineStyle.Style2;
        if ("dotted".equals(low) || "dot".equals(low)) return LineStyle.Style3;
        if ("dashdot".equals(low) || "dash_dot".equals(low)) return LineStyle.Style4;
        if ("long_dash".equals(low) || "longdash".equals(low)) return LineStyle.Style5;
        for (LineStyle ls : LineStyle.values()) {
            if (ls.name().equalsIgnoreCase(s)) return ls;
        }
        return null;
    }

    public static int parseLineCap(Object raw) {
        if (raw == null) return -1;
        if (raw instanceof Number) return ((Number) raw).intValue();
        String low = String.valueOf(raw).trim().toLowerCase(Locale.ROOT);
        if ("none".equals(low) || "flat".equals(low)) return ILineModel.CAP_NONE;
        if ("round".equals(low)) return ILineModel.CAP_ROUND;
        if ("square".equals(low)) return ILineModel.CAP_SQUARE;
        return -1;
    }

    public static int parseCaptionSide(Object raw) {
        if (raw == null) return -1;
        if (raw instanceof Number) return ((Number) raw).intValue();
        String low = String.valueOf(raw).trim().toLowerCase(Locale.ROOT);
        if ("none".equals(low)) return ICaptionUIModel.SIDE_NONE;
        if ("north".equals(low) || "top".equals(low)) return ICaptionUIModel.SIDE_NORTH;
        if ("east".equals(low) || "right".equals(low)) return ICaptionUIModel.SIDE_EAST;
        if ("south".equals(low) || "bottom".equals(low)) return ICaptionUIModel.SIDE_SOUTH;
        if ("west".equals(low) || "left".equals(low)) return ICaptionUIModel.SIDE_WEST;
        if ("center".equals(low) || "inside".equals(low)) return ICaptionUIModel.SIDE_CENTER;
        return -1;
    }

    public static int parseNameAlignment(Object raw) {
        if (raw == null) return -1;
        if (raw instanceof Number) return ((Number) raw).intValue();
        String low = String.valueOf(raw).trim().toLowerCase(Locale.ROOT);
        if ("top_left".equals(low)) return IDiagramElement.MODEL_ELEMENT_NAME_ALIGNMENT_ALIGN_TOP_LEFT;
        if ("top_middle".equals(low) || "top".equals(low)) return IDiagramElement.MODEL_ELEMENT_NAME_ALIGNMENT_ALIGN_TOP_MIDDLE;
        if ("top_right".equals(low)) return IDiagramElement.MODEL_ELEMENT_NAME_ALIGNMENT_ALIGN_TOP_RIGHT;
        if ("middle_left".equals(low) || "left".equals(low)) return IDiagramElement.MODEL_ELEMENT_NAME_ALIGNMENT_ALIGN_MIDDLE_LEFT;
        if ("middle".equals(low) || "center".equals(low)) return IDiagramElement.MODEL_ELEMENT_NAME_ALIGNMENT_ALIGN_MIDDLE;
        if ("middle_right".equals(low) || "right".equals(low)) return IDiagramElement.MODEL_ELEMENT_NAME_ALIGNMENT_ALIGN_MIDDLE_RIGHT;
        if ("bottom_left".equals(low)) return IDiagramElement.MODEL_ELEMENT_NAME_ALIGNMENT_ALIGN_BOTTOM_LEFT;
        if ("bottom_middle".equals(low) || "bottom".equals(low)) return IDiagramElement.MODEL_ELEMENT_NAME_ALIGNMENT_ALIGN_BOTTOM_MIDDLE;
        if ("bottom_right".equals(low)) return IDiagramElement.MODEL_ELEMENT_NAME_ALIGNMENT_ALIGN_BOTTOM_RIGHT;
        if ("follow_diagram".equals(low)) return IDiagramElement.MODEL_ELEMENT_NAME_ALIGNMENT_FOLLOW_DIAGRAM;
        return -1;
    }

    public static int parsePresentationOption(Object raw) {
        if (raw == null) return -1;
        if (raw instanceof Number) return ((Number) raw).intValue();
        String low = String.valueOf(raw).trim().toLowerCase(Locale.ROOT);
        if ("standard".equals(low)) return IShapeUIModel.PRESENTATION_OPTION_STANDARD;
        if ("stereotype_icon".equals(low) || "icon".equals(low)) return IShapeUIModel.PRESENTATION_OPTION_STEREOTYPE_ICON;
        if ("image".equals(low)) return IShapeUIModel.PRESENTATION_OPTION_IMAGE;
        if ("primitive".equals(low)) return IShapeUIModel.PRESENTATION_OPTION_PRIMITIVE;
        if ("follow_diagram".equals(low) || "default".equals(low)) return IShapeUIModel.PRESENTATION_OPTION_FOLLOW_DIAGRAM;
        return -1;
    }

    public static int parsePrimitiveShapeType(Object raw) {
        if (raw == null) return -1;
        if (raw instanceof Number) return ((Number) raw).intValue();
        String low = String.valueOf(raw).trim().toLowerCase(Locale.ROOT);
        if ("rectangle".equals(low) || "rect".equals(low)) return IShapeUIModel.PRIMITIVE_SHAPE_TYPE_RECTANGLE;
        if ("rounded_rectangle".equals(low) || "rounded".equals(low)) return IShapeUIModel.PRIMITIVE_SHAPE_TYPE_ROUNDED_RECTANGLE;
        if ("oval".equals(low) || "ellipse".equals(low)) return IShapeUIModel.PRIMITIVE_SHAPE_TYPE_OVAL;
        if ("unspecified".equals(low)) return IShapeUIModel.PRIMITIVE_SHAPE_TYPE_UNSPECIFIED;
        return -1;
    }

    public static int parseConnectorStyle(Object raw, int fallback) {
        if (raw == null) return fallback;
        if (raw instanceof Number) return ((Number) raw).intValue();
        String low = String.valueOf(raw).trim().toLowerCase(Locale.ROOT);
        if ("rectilinear".equals(low) || "orthogonal".equals(low)) return IConnectorUIModel.CS_RECTI_LINEAR;
        if ("oblique".equals(low) || "straight".equals(low)) return IConnectorUIModel.CS_OBLIQUE;
        if ("curve".equals(low) || "curved".equals(low)) return IConnectorUIModel.CS_CURVE;
        if ("round_oblique".equals(low)) return IConnectorUIModel.CS_ROUND_OBLIQUE;
        if ("round_rectilinear".equals(low) || "rounded".equals(low)) return IConnectorUIModel.CS_ROUND_RECTILINEAR;
        if ("default".equals(low) || "follow_diagram".equals(low)) return IConnectorUIModel.CS_USE_DEFAULT;
        return fallback;
    }

    public static String connectorStyleName(int cs) {
        if (cs == IConnectorUIModel.CS_RECTI_LINEAR) return "rectilinear";
        if (cs == IConnectorUIModel.CS_OBLIQUE) return "oblique";
        if (cs == IConnectorUIModel.CS_CURVE) return "curve";
        if (cs == IConnectorUIModel.CS_ROUND_OBLIQUE) return "round_oblique";
        if (cs == IConnectorUIModel.CS_ROUND_RECTILINEAR) return "round_rectilinear";
        return "default";
    }

    public static int parseLineJumps(Object raw) {
        if (raw == null) return -1;
        if (raw instanceof Number) return ((Number) raw).intValue();
        String low = String.valueOf(raw).trim().toLowerCase(Locale.ROOT);
        if ("off".equals(low) || "none".equals(low)) return IConnectorUIModel.CLJ_OFF;
        if ("arc".equals(low)) return IConnectorUIModel.CLJ_ARC;
        if ("gap".equals(low)) return IConnectorUIModel.CLJ_GAP;
        if ("square".equals(low)) return IConnectorUIModel.CLJ_SQUARE;
        if ("default".equals(low)) return IConnectorUIModel.CLJ_USE_DEFAULT;
        return -1;
    }

    private static int parseColumnsMode(Object val) {
        if (val instanceof Number) return ((Number) val).intValue();
        String low = String.valueOf(val).trim().toLowerCase(Locale.ROOT);
        if ("follow_diagram".equals(low) || "default".equals(low)) return 0;
        if ("all".equals(low) || "show_all".equals(low)) return 1;
        if ("none".equals(low) || "hide_all".equals(low)) return 2;
        if ("customized".equals(low)) return 3;
        if ("pk_only".equals(low) || "primary_keys_only".equals(low)) return 4;
        if ("pk_fk_only".equals(low) || "keys_only".equals(low)) return 5;
        return 1;
    }

    private static int toShowOptionInt(Object val) {
        if (val instanceof Boolean) return ((Boolean) val).booleanValue() ? 1 : 2;
        if (val instanceof Number) return ((Number) val).intValue();
        String low = String.valueOf(val).trim().toLowerCase(Locale.ROOT);
        if ("true".equals(low) || "yes".equals(low) || "all".equals(low) || "show".equals(low)) return 1;
        if ("false".equals(low) || "no".equals(low) || "none".equals(low) || "hide".equals(low)) return 2;
        return 0;
    }

    private static boolean toBool(Object val, boolean def) {
        if (val instanceof Boolean) return ((Boolean) val).booleanValue();
        if (val == null) return def;
        return "true".equalsIgnoreCase(String.valueOf(val).trim());
    }

    private static float toFloat(Object val, float def) {
        if (val instanceof Number) return ((Number) val).floatValue();
        if (val == null) return def;
        try { return Float.parseFloat(String.valueOf(val).trim()); } catch (NumberFormatException e) { return def; }
    }

    private static boolean tryInvokeAnySetter(Object target, String methodName, Object arg) {
        return UniversalModelEngine.invokeFlexibleSetter(target, methodName, arg);
    }

    public static String snakeToCamel(String name) {
        if (name == null || !name.contains("_")) return name;
        StringBuilder sb = new StringBuilder();
        boolean up = false;
        for (int i = 0; i < name.length(); i++) {
            char c = name.charAt(i);
            if (c == '_') {
                up = true;
            } else {
                sb.append(up ? Character.toUpperCase(c) : c);
                up = false;
            }
        }
        return sb.toString();
    }

    private static int clamp(int v, int lo, int hi) {
        return Math.max(lo, Math.min(hi, v));
    }

    private static void addWarning(List<String> warnings, String msg) {
        if (warnings != null && msg != null && !msg.isEmpty() && warnings.size() < 40) {
            warnings.add(msg);
        }
    }
}
