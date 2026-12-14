package com.mcp.visualparadigm;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Lightweight zero-dependency JSON parser and serializer (Java 8 compatible).
 * Supports full UTF-8 / Unicode escapes so Cyrillic and international labels work cleanly.
 */
public final class SimpleJson {

    private SimpleJson() {}

    public static Object parse(String json) {
        if (json == null) {
            return null;
        }
        Parser parser = new Parser(json);
        Object val = parser.parseValue();
        parser.skipWhitespace();
        return val;
    }

    @SuppressWarnings("unchecked")
    public static Map<String, Object> parseObject(String json) {
        Object obj = parse(json);
        if (obj instanceof Map) {
            return (Map<String, Object>) obj;
        }
        return new LinkedHashMap<String, Object>();
    }

    public static String stringify(Object value) {
        StringBuilder sb = new StringBuilder();
        writeValue(sb, value);
        return sb.toString();
    }

    public static String escape(String s) {
        if (s == null) {
            return "";
        }
        StringBuilder sb = new StringBuilder(s.length() + 16);
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            switch (c) {
                case '"':  sb.append("\\\""); break;
                case '\\': sb.append("\\\\"); break;
                case '\b': sb.append("\\b"); break;
                case '\f': sb.append("\\f"); break;
                case '\n': sb.append("\\n"); break;
                case '\r': sb.append("\\r"); break;
                case '\t': sb.append("\\t"); break;
                default:
                    if (c < 0x20) {
                        sb.append(String.format("\\u%04x", (int) c));
                    } else {
                        sb.append(c);
                    }
            }
        }
        return sb.toString();
    }

    @SuppressWarnings("unchecked")
    private static void writeValue(StringBuilder sb, Object value) {
        if (value == null) {
            sb.append("null");
        } else if (value instanceof String) {
            sb.append('"').append(escape((String) value)).append('"');
        } else if (value instanceof Double) {
            Double d = (Double) value;
            sb.append((d.isNaN() || d.isInfinite()) ? "null" : d.toString());
        } else if (value instanceof Float) {
            Float f = (Float) value;
            sb.append((f.isNaN() || f.isInfinite()) ? "null" : f.toString());
        } else if (value instanceof Number || value instanceof Boolean) {
            sb.append(value.toString());
        } else if (value instanceof Map) {
            sb.append('{');
            boolean first = true;
            for (Map.Entry<String, Object> entry : ((Map<String, Object>) value).entrySet()) {
                if (!first) sb.append(',');
                first = false;
                sb.append('"').append(escape(String.valueOf(entry.getKey()))).append("\":");
                writeValue(sb, entry.getValue());
            }
            sb.append('}');
        } else if (value instanceof List) {
            sb.append('[');
            boolean first = true;
            for (Object item : (List<Object>) value) {
                if (!first) sb.append(',');
                first = false;
                writeValue(sb, item);
            }
            sb.append(']');
        } else {
            sb.append('"').append(escape(String.valueOf(value))).append('"');
        }
    }

    // Convenience typed accessors
    public static String str(Map<String, Object> map, String key, String def) {
        if (map == null) return def;
        Object v = map.get(key);
        return v == null ? def : String.valueOf(v);
    }

    public static boolean bool(Map<String, Object> map, String key, boolean def) {
        if (map == null) return def;
        Object v = map.get(key);
        if (v instanceof Boolean) return (Boolean) v;
        if (v instanceof String) return Boolean.parseBoolean((String) v);
        return def;
    }

    public static int num(Map<String, Object> map, String key, int def) {
        if (map == null) return def;
        Object v = map.get(key);
        if (v instanceof Number) return ((Number) v).intValue();
        if (v instanceof String) {
            try {
                return (int) Double.parseDouble(((String) v).trim());
            } catch (NumberFormatException ignored) {}
        }
        return def;
    }

    @SuppressWarnings("unchecked")
    public static List<Map<String, Object>> listOfMaps(Map<String, Object> map, String key) {
        List<Map<String, Object>> result = new ArrayList<Map<String, Object>>();
        if (map == null) return result;
        Object v = map.get(key);
        if (v instanceof List) {
            for (Object item : (List<Object>) v) {
                if (item instanceof Map) {
                    result.add((Map<String, Object>) item);
                }
            }
        }
        return result;
    }

    @SuppressWarnings("unchecked")
    public static List<String> listOfStrings(Map<String, Object> map, String key) {
        List<String> result = new ArrayList<String>();
        if (map == null) return result;
        Object v = map.get(key);
        if (v instanceof List) {
            for (Object item : (List<Object>) v) {
                if (item != null) {
                    result.add(String.valueOf(item));
                }
            }
        }
        return result;
    }

    @SuppressWarnings("unchecked")
    public static Map<String, Object> map(Map<String, Object> parent, String key) {
        if (parent == null) return null;
        Object v = parent.get(key);
        if (v instanceof Map) {
            return (Map<String, Object>) v;
        }
        return null;
    }

    private static final class Parser {
        private static final int MAX_DEPTH = 64;
        private final String src;
        private int pos;
        private int depth;

        Parser(String src) {
            this.src = src;
            this.pos = 0;
            this.depth = 0;
        }

        void skipWhitespace() {
            while (pos < src.length()) {
                char c = src.charAt(pos);
                if (c == ' ' || c == '\t' || c == '\r' || c == '\n') {
                    pos++;
                } else {
                    break;
                }
            }
        }

        Object parseValue() {
            skipWhitespace();
            if (pos >= src.length()) {
                throw new IllegalArgumentException("Unexpected end of JSON input at position " + pos);
            }
            char c = src.charAt(pos);
            if (c == '{') return parseObject();
            if (c == '[') return parseArray();
            if (c == '"') return parseString();
            if (c == 't' || c == 'f') return parseBoolean();
            if (c == 'n') return parseNull();
            if (c == '-' || (c >= '0' && c <= '9')) return parseNumber();
            throw new IllegalArgumentException("Unexpected character '" + c + "' at position " + pos);
        }

        Map<String, Object> parseObject() {
            if (++depth > MAX_DEPTH) {
                throw new IllegalArgumentException("JSON nesting exceeds maximum depth of " + MAX_DEPTH);
            }
            try {
                Map<String, Object> obj = new LinkedHashMap<String, Object>();
                pos++; // '{'
                skipWhitespace();
                if (pos < src.length() && src.charAt(pos) == '}') {
                    pos++;
                    return obj;
                }
                while (pos < src.length()) {
                    skipWhitespace();
                    String key = parseString();
                    skipWhitespace();
                    if (pos >= src.length() || src.charAt(pos) != ':') {
                        throw new IllegalArgumentException("Expected ':' at position " + pos);
                    }
                    pos++;
                    Object val = parseValue();
                    obj.put(key, val);
                    skipWhitespace();
                    if (pos < src.length() && src.charAt(pos) == ',') {
                        pos++;
                    } else if (pos < src.length() && src.charAt(pos) == '}') {
                        pos++;
                        return obj;
                    } else {
                        throw new IllegalArgumentException("Expected ',' or '}' at position " + pos);
                    }
                }
                throw new IllegalArgumentException("Unterminated JSON object");
            } finally {
                depth--;
            }
        }

        List<Object> parseArray() {
            if (++depth > MAX_DEPTH) {
                throw new IllegalArgumentException("JSON nesting exceeds maximum depth of " + MAX_DEPTH);
            }
            try {
                List<Object> arr = new ArrayList<Object>();
                pos++; // '['
                skipWhitespace();
                if (pos < src.length() && src.charAt(pos) == ']') {
                    pos++;
                    return arr;
                }
                while (pos < src.length()) {
                    Object val = parseValue();
                    arr.add(val);
                    skipWhitespace();
                    if (pos < src.length() && src.charAt(pos) == ',') {
                        pos++;
                    } else if (pos < src.length() && src.charAt(pos) == ']') {
                        pos++;
                        return arr;
                    } else {
                        throw new IllegalArgumentException("Expected ',' or ']' at position " + pos);
                    }
                }
                throw new IllegalArgumentException("Unterminated JSON array");
            } finally {
                depth--;
            }
        }

        String parseString() {
            if (pos >= src.length() || src.charAt(pos) != '"') {
                throw new IllegalArgumentException("Expected '\"' at position " + pos);
            }
            pos++;
            StringBuilder sb = new StringBuilder();
            while (pos < src.length()) {
                char c = src.charAt(pos++);
                if (c == '"') {
                    return sb.toString();
                }
                if (c == '\\') {
                    if (pos >= src.length()) {
                        throw new IllegalArgumentException("Unterminated escape sequence in string");
                    }
                    char esc = src.charAt(pos++);
                    switch (esc) {
                        case '"':  sb.append('"'); break;
                        case '\\': sb.append('\\'); break;
                        case '/':  sb.append('/'); break;
                        case 'b':  sb.append('\b'); break;
                        case 'f':  sb.append('\f'); break;
                        case 'n':  sb.append('\n'); break;
                        case 'r':  sb.append('\r'); break;
                        case 't':  sb.append('\t'); break;
                        case 'u':
                            if (pos + 4 > src.length()) {
                                throw new IllegalArgumentException("Truncated \\u escape at position " + pos);
                            }
                            String hex = src.substring(pos, pos + 4);
                            try {
                                sb.append((char) Integer.parseInt(hex, 16));
                            } catch (NumberFormatException ex) {
                                throw new IllegalArgumentException("Invalid \\u escape '\\u" + hex + "' at position " + pos);
                            }
                            pos += 4;
                            break;
                        default:
                            sb.append(esc);
                    }
                } else {
                    sb.append(c);
                }
            }
            throw new IllegalArgumentException("Unterminated string literal");
        }

        Boolean parseBoolean() {
            if (src.startsWith("true", pos)) {
                pos += 4;
                return Boolean.TRUE;
            }
            if (src.startsWith("false", pos)) {
                pos += 5;
                return Boolean.FALSE;
            }
            throw new IllegalArgumentException("Invalid boolean at position " + pos);
        }

        Object parseNull() {
            if (src.startsWith("null", pos)) {
                pos += 4;
                return null;
            }
            throw new IllegalArgumentException("Invalid null at position " + pos);
        }

        Number parseNumber() {
            int start = pos;
            if (src.charAt(pos) == '-') pos++;
            int intStart = pos;
            while (pos < src.length() && src.charAt(pos) >= '0' && src.charAt(pos) <= '9') pos++;
            if (pos == intStart) {
                throw new IllegalArgumentException("Invalid number at position " + start);
            }
            boolean isFloat = false;
            if (pos < src.length() && src.charAt(pos) == '.') {
                isFloat = true;
                pos++;
                int fracStart = pos;
                while (pos < src.length() && src.charAt(pos) >= '0' && src.charAt(pos) <= '9') pos++;
                if (pos == fracStart) {
                    throw new IllegalArgumentException("Invalid fractional number at position " + start);
                }
            }
            if (pos < src.length() && (src.charAt(pos) == 'e' || src.charAt(pos) == 'E')) {
                isFloat = true;
                pos++;
                if (pos < src.length() && (src.charAt(pos) == '+' || src.charAt(pos) == '-')) pos++;
                int expStart = pos;
                while (pos < src.length() && src.charAt(pos) >= '0' && src.charAt(pos) <= '9') pos++;
                if (pos == expStart) {
                    throw new IllegalArgumentException("Invalid exponent at position " + start);
                }
            }
            String numStr = src.substring(start, pos);
            try {
                if (isFloat) {
                    return Double.valueOf(numStr);
                }
                try {
                    return Long.valueOf(numStr);
                } catch (NumberFormatException e) {
                    return Double.valueOf(numStr);
                }
            } catch (NumberFormatException e) {
                throw new IllegalArgumentException("Invalid number '" + numStr + "' at position " + start);
            }
        }
    }
}
